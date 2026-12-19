"""Isolated FastAPI router for image extraction, preview proxy, async jobs, and cleanup."""

from __future__ import annotations

import asyncio
from pathlib import Path
import shutil
import threading
import time
from typing import Dict, Literal
import uuid

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel
from slowapi import Limiter
from slowapi.util import get_remote_address

from image_extractor import (
    EXT_BY_MIME,
    IMAGE_DOWNLOAD_DIR,
    ImageExtractionError,
    _safe_http_request,
    download_images,
    fetch_image_info,
    get_image_runtime_status,
    parse_image_format,
)
from security import validate_public_url

IMAGE_JOB_TTL_SECONDS = 1800
IMAGE_JOBS_LOCK = threading.Lock()
IMAGE_JOBS: Dict[str, dict] = {}

limiter = Limiter(key_func=get_remote_address)
router = APIRouter(prefix="/api/image", tags=["image"])


def _set_image_job(job_id: str, **updates) -> None:
    with IMAGE_JOBS_LOCK:
        if job_id in IMAGE_JOBS:
            IMAGE_JOBS[job_id].update(updates)


def _cleanup_image_job(job_id: str) -> None:
    with IMAGE_JOBS_LOCK:
        IMAGE_JOBS.pop(job_id, None)
    shutil.rmtree(IMAGE_DOWNLOAD_DIR / job_id, ignore_errors=True)


async def reap_expired_image_jobs() -> None:
    while True:
        await asyncio.sleep(300)
        now = time.time()
        with IMAGE_JOBS_LOCK:
            expired_ids = [
                jid
                for jid, data in IMAGE_JOBS.items()
                if now - data["created_at"] > IMAGE_JOB_TTL_SECONDS
                and data["stage"] in ("ready", "error")
            ]
        for jid in expired_ids:
            _cleanup_image_job(jid)


class ImageInfoRequest(BaseModel):
    url: str


class ImageJobRequest(BaseModel):
    url: str
    format_id: str = "image_original"
    scope: Literal["single", "all"] = "single"
    image_index: int = 0


def _run_image_job(
    job_id: str,
    url: str,
    format_id: str,
    scope: Literal["single", "all"],
    image_index: int,
) -> None:
    def _update(stage: str, progress: float) -> None:
        _set_image_job(job_id, stage=stage, progress=progress)

    try:
        _update("downloading", 0.0)
        file_path, filename = download_images(
            url,
            format_id,
            scope=scope,
            image_index=image_index,
            job_id=job_id,
            on_progress=_update,
        )
        _set_image_job(
            job_id,
            stage="ready",
            progress=100.0,
            file_path=str(file_path),
            filename=filename,
        )
    except Exception as exc:
        _set_image_job(job_id, stage="error", error=str(exc))
    finally:
        with IMAGE_JOBS_LOCK:
            was_discarded = bool(IMAGE_JOBS.get(job_id, {}).get("discarded"))
        if was_discarded:
            _cleanup_image_job(job_id)


@router.get("/health")
def image_health():
    return {"status": "ok", "runtime": get_image_runtime_status()}


@router.post("/info")
@limiter.limit("20/minute")
def get_image_info(request: Request, payload: ImageInfoRequest):
    try:
        return fetch_image_info(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except ImageExtractionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Image extraction failed: {exc}")


@router.get("/preview")
@limiter.limit("60/minute")
def proxy_image_preview(request: Request, url: str = Query(..., max_length=2048)):
    try:
        resp = _safe_http_request(url, timeout=10.0, max_bytes=10 * 1024 * 1024)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except ImageExtractionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))

    if resp.status_code != 200:
        raise HTTPException(status_code=404, detail="Preview image unavailable.")

    ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
    if ctype not in EXT_BY_MIME and not ctype.startswith("image/"):
        raise HTTPException(status_code=400, detail="URL did not return an image.")

    return Response(
        content=resp.content,
        media_type=ctype,
        headers={"Cache-Control": "public, max-age=3600"},
    )


@router.post("/jobs")
@limiter.limit("15/minute")
def create_image_job(
    request: Request, payload: ImageJobRequest, background_tasks: BackgroundTasks
):
    try:
        clean_url = validate_public_url(payload.url)
        parse_image_format(payload.format_id)
        if payload.image_index < 0:
            raise ValueError("Image index must be zero or greater.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    job_id = uuid.uuid4().hex
    with IMAGE_JOBS_LOCK:
        IMAGE_JOBS[job_id] = {
            "job_id": job_id,
            "stage": "queued",
            "progress": 0.0,
            "filename": None,
            "file_path": None,
            "error": None,
            "discarded": False,
            "created_at": time.time(),
        }

    background_tasks.add_task(
        _run_image_job,
        job_id,
        clean_url,
        payload.format_id,
        payload.scope,
        payload.image_index,
    )
    return {"job_id": job_id}


@router.get("/jobs/{job_id}")
def get_image_job_status(job_id: str):
    with IMAGE_JOBS_LOCK:
        job = IMAGE_JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Image job not found or expired.")
        return {
            "job_id": job["job_id"],
            "stage": job["stage"],
            "progress": job["progress"],
            "filename": job["filename"],
            "error": job["error"],
        }


@router.get("/jobs/{job_id}/file")
def stream_image_job_file(job_id: str, background_tasks: BackgroundTasks):
    with IMAGE_JOBS_LOCK:
        job = IMAGE_JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Image job not found or expired.")
        if job["stage"] != "ready" or not job["file_path"]:
            raise HTTPException(status_code=409, detail="Image file is not ready yet.")
        file_path = Path(job["file_path"])
        filename = job["filename"]

    if not file_path.exists():
        _cleanup_image_job(job_id)
        raise HTTPException(status_code=404, detail="Processed image file is missing.")

    background_tasks.add_task(_cleanup_image_job, job_id)
    return FileResponse(
        path=file_path,
        filename=filename,
        media_type="application/octet-stream",
    )


@router.post("/jobs/{job_id}/discard")
def discard_image_job(job_id: str):
    cleanup_now = False
    with IMAGE_JOBS_LOCK:
        job = IMAGE_JOBS.get(job_id)
        if not job:
            return {"status": "already_cleaned"}
        job["discarded"] = True
        if job["stage"] in ("ready", "error"):
            cleanup_now = True

    if cleanup_now:
        _cleanup_image_job(job_id)
    return {"status": "discarded"}
