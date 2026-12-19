"""Isolated FastAPI router for privacy metadata inspection, scrubbing, and file streaming."""

from __future__ import annotations

import asyncio
from pathlib import Path
import shutil
import threading
import time
from typing import Dict
import uuid

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from slowapi import Limiter
from slowapi.util import get_remote_address

from scrubber_service import (
    ALLOWED_UPLOAD_EXTS,
    MAX_SCRUB_BYTES,
    SCRUBBER_DIR,
    ScrubberError,
    get_scrubber_runtime_status,
    inspect_uploaded_media,
    sanitize_stem,
    scrub_media_file,
    validate_target_format,
)

SCRUB_TTL_SECONDS = 1800
SCRUB_LOCK = threading.Lock()
SCRUB_SESSIONS: Dict[str, dict] = {}

limiter = Limiter(key_func=get_remote_address)
router = APIRouter(prefix="/api/scrubber", tags=["scrubber"])


def _set_session(job_id: str, **updates) -> None:
    with SCRUB_LOCK:
        if job_id in SCRUB_SESSIONS:
            SCRUB_SESSIONS[job_id].update(updates)


def _cleanup_session(job_id: str) -> None:
    with SCRUB_LOCK:
        SCRUB_SESSIONS.pop(job_id, None)
    shutil.rmtree(SCRUBBER_DIR / job_id, ignore_errors=True)


async def reap_expired_scrubber_jobs() -> None:
    while True:
        await asyncio.sleep(300)
        now = time.time()
        with SCRUB_LOCK:
            expired_ids = [
                jid
                for jid, data in SCRUB_SESSIONS.items()
                if now - data["created_at"] > SCRUB_TTL_SECONDS
                and data["stage"] in ("inspected", "ready", "error")
            ]
        for jid in expired_ids:
            _cleanup_session(jid)


class ScrubStartRequest(BaseModel):
    format_id: str = "scrub_original"


def _run_scrub_job(job_id: str, format_id: str) -> None:
    with SCRUB_LOCK:
        session = SCRUB_SESSIONS.get(job_id)
        if not session:
            return
        input_path = Path(session["input_path"])
        original_name = session["filename"]
        media_kind = session["media_kind"]
        source_ext = session["source_ext"]
        job_dir = SCRUBBER_DIR / job_id

    def _update(stage: str, progress: float) -> None:
        _set_session(job_id, stage=stage, progress=progress)

    try:
        out_path, out_name, remaining_tags = scrub_media_file(
            input_path=input_path,
            original_name=original_name,
            media_kind=media_kind,
            source_ext=source_ext,
            format_id=format_id,
            job_dir=job_dir,
            on_progress=_update,
        )
        _set_session(
            job_id,
            stage="ready",
            progress=100.0,
            output_path=str(out_path),
            output_filename=out_name,
            remaining_metadata_count=remaining_tags,
        )
    except Exception as exc:
        _set_session(job_id, stage="error", error=str(exc))
    finally:
        with SCRUB_LOCK:
            was_discarded = bool(SCRUB_SESSIONS.get(job_id, {}).get("discarded"))
        if was_discarded:
            _cleanup_session(job_id)


@router.get("/health")
def scrubber_health():
    return {"status": "ok", "runtime": get_scrubber_runtime_status()}


@router.post("/inspect")
@limiter.limit("15/minute")
async def inspect_upload(request: Request, file: UploadFile = File(...)):
    original_name = Path(file.filename or "upload").name
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file extension. Upload JPG, PNG, WEBP, GIF, BMP, TIFF, MP4, MOV, WEBM, or MKV.",
        )

    job_id = uuid.uuid4().hex
    job_dir = SCRUBBER_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    input_path = job_dir / f"{sanitize_stem(original_name)}_input{ext}"

    total_written = 0
    try:
        with input_path.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total_written += len(chunk)
                if total_written > MAX_SCRUB_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Uploaded file exceeds {MAX_SCRUB_BYTES // (1024 * 1024)} MB limit.",
                    )
                out.write(chunk)

        if total_written == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        info = inspect_uploaded_media(input_path, original_name)
    except HTTPException:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise
    except ScrubberError as exc:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
    except Exception as exc:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise HTTPException(status_code=422, detail=f"Inspection failed: {exc}")

    with SCRUB_LOCK:
        SCRUB_SESSIONS[job_id] = {
            "job_id": job_id,
            "stage": "inspected",
            "progress": 0.0,
            "input_path": str(input_path),
            "filename": info["filename"],
            "media_kind": info["media_kind"],
            "source_ext": info["source_ext"],
            "metadata_count": info["metadata_count"],
            "remaining_metadata_count": None,
            "output_path": None,
            "output_filename": None,
            "error": None,
            "discarded": False,
            "created_at": time.time(),
        }

    return {"job_id": job_id, **info}


@router.get("/preview/{job_id}")
def preview_uploaded_image(job_id: str):
    with SCRUB_LOCK:
        session = SCRUB_SESSIONS.get(job_id)
        if not session:
            raise HTTPException(status_code=404, detail="Upload session not found or expired.")
        if session["media_kind"] not in ("image", "gif"):
            raise HTTPException(status_code=400, detail="Preview is only available for images and GIFs.")
        input_path = Path(session["input_path"])

    if not input_path.exists():
        raise HTTPException(status_code=404, detail="Uploaded file is missing.")
    return FileResponse(path=input_path)


@router.post("/jobs/{job_id}")
@limiter.limit("15/minute")
def start_scrub_job(
    request: Request,
    job_id: str,
    payload: ScrubStartRequest,
    background_tasks: BackgroundTasks,
):
    with SCRUB_LOCK:
        session = SCRUB_SESSIONS.get(job_id)
        if not session:
            raise HTTPException(status_code=404, detail="Upload session not found or expired.")
        if session["stage"] in ("scrubbing", "verifying"):
            raise HTTPException(status_code=409, detail="File is already being processed.")
        media_kind = session["media_kind"]
        source_ext = session["source_ext"]

    try:
        validate_target_format(media_kind, payload.format_id, source_ext)
    except ScrubberError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))

    _set_session(job_id, stage="scrubbing", progress=10.0, error=None)
    background_tasks.add_task(_run_scrub_job, job_id, payload.format_id)
    return {"job_id": job_id}


@router.get("/jobs/{job_id}")
def get_scrub_job_status(job_id: str):
    with SCRUB_LOCK:
        session = SCRUB_SESSIONS.get(job_id)
        if not session:
            raise HTTPException(status_code=404, detail="Upload session not found or expired.")
        return {
            "job_id": session["job_id"],
            "stage": session["stage"],
            "progress": session["progress"],
            "filename": session["output_filename"],
            "remaining_metadata_count": session["remaining_metadata_count"],
            "error": session["error"],
        }


@router.get("/jobs/{job_id}/file")
def stream_scrubbed_file(job_id: str, background_tasks: BackgroundTasks):
    with SCRUB_LOCK:
        session = SCRUB_SESSIONS.get(job_id)
        if not session:
            raise HTTPException(status_code=404, detail="Upload session not found or expired.")
        if session["stage"] != "ready" or not session["output_path"]:
            raise HTTPException(status_code=409, detail="Cleaned file is not ready yet.")
        output_path = Path(session["output_path"])
        filename = session["output_filename"]

    if not output_path.exists():
        _cleanup_session(job_id)
        raise HTTPException(status_code=404, detail="Cleaned file is missing.")

    background_tasks.add_task(_cleanup_session, job_id)
    return FileResponse(
        path=output_path,
        filename=filename,
        media_type="application/octet-stream",
    )


@router.post("/jobs/{job_id}/discard")
def discard_scrub_job(job_id: str):
    cleanup_now = False
    with SCRUB_LOCK:
        session = SCRUB_SESSIONS.get(job_id)
        if not session:
            return {"status": "already_cleaned"}
        session["discarded"] = True
        if session["stage"] in ("inspected", "ready", "error"):
            cleanup_now = True

    if cleanup_now:
        _cleanup_session(job_id)
    return {"status": "discarded"}
