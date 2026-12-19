"""FastAPI server for media info, thumbnail proxy, async download jobs, and direct file streaming."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import os
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Dict, Literal

from dotenv import load_dotenv
import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

load_dotenv(Path(__file__).resolve().parent / ".env")

from extractor import (  # noqa: E402
    DOWNLOAD_DIR,
    MediaExtractionError,
    download_media,
    fetch_media_info,
    get_runtime_status,
)
from image_router import reap_expired_image_jobs, router as image_router  # noqa: E402
from scrubber_router import reap_expired_scrubber_jobs, router as scrubber_router  # noqa: E402
from security import parse_quality, validate_public_url  # noqa: E402

JOB_TTL_SECONDS = 1800
JOBS_LOCK = threading.Lock()
JOBS: Dict[str, dict] = {}


def _set_job(job_id: str, **updates) -> None:
    with JOBS_LOCK:
        if job_id in JOBS:
            JOBS[job_id].update(updates)


def _cleanup_job(job_id: str) -> None:
    with JOBS_LOCK:
        JOBS.pop(job_id, None)
    shutil.rmtree(DOWNLOAD_DIR / job_id, ignore_errors=True)


async def _reap_expired_jobs() -> None:
    while True:
        await asyncio.sleep(300)
        now = time.time()
        with JOBS_LOCK:
            expired_ids = [
                jid
                for jid, data in JOBS.items()
                if now - data["created_at"] > JOB_TTL_SECONDS
                and data["stage"] in ("ready", "error")
            ]
        for jid in expired_ids:
            _cleanup_job(jid)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(_reap_expired_jobs())
    image_task = asyncio.create_task(reap_expired_image_jobs())
    scrubber_task = asyncio.create_task(reap_expired_scrubber_jobs())
    try:
        yield
    finally:
        task.cancel()
        image_task.cancel()
        scrubber_task.cancel()


limiter = Limiter(key_func=get_remote_address)
app = FastAPI(title="Media Downloader API", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)
app.include_router(image_router)
app.include_router(scrubber_router)


class InfoRequest(BaseModel):
    url: str


class JobRequest(BaseModel):
    url: str
    mode: Literal["video", "audio"] = "video"
    quality: str = "video_1080"


def _run_download_job(job_id: str, url: str, mode: str, quality: str) -> None:
    def _update(stage: str, progress: float) -> None:
        _set_job(job_id, stage=stage, progress=progress)

    try:
        _update("downloading", 0.0)
        file_path, filename = download_media(
            url, mode, quality, job_id=job_id, on_progress=_update
        )
        _set_job(
            job_id,
            stage="ready",
            progress=100.0,
            file_path=str(file_path),
            filename=filename,
        )
    except Exception as exc:
        _set_job(job_id, stage="error", error=str(exc))
    finally:
        with JOBS_LOCK:
            was_discarded = bool(JOBS.get(job_id, {}).get("discarded"))
        if was_discarded:
            _cleanup_job(job_id)


@app.get("/health")
def health_check():
    return {"status": "ok", "runtime": get_runtime_status()}


@app.post("/api/info")
@limiter.limit("20/minute")
def get_info(request: Request, payload: InfoRequest):
    try:
        return fetch_media_info(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except MediaExtractionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Extraction failed: {exc}")


@app.get("/api/thumbnail")
@limiter.limit("60/minute")
async def proxy_thumbnail(request: Request, url: str = Query(..., max_length=2048)):
    try:
        clean_url = validate_public_url(url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
        resp = await client.get(clean_url, headers={"User-Agent": "Mozilla/5.0"})

    if resp.status_code != 200:
        raise HTTPException(status_code=404, detail="Thumbnail unavailable.")
    content_type = resp.headers.get("content-type", "")
    if not content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="URL did not return an image.")
    if len(resp.content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Thumbnail too large.")

    return Response(
        content=resp.content,
        media_type=content_type,
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.post("/api/jobs")
@limiter.limit("10/minute")
def create_download_job(
    request: Request, payload: JobRequest, background_tasks: BackgroundTasks
):
    try:
        clean_url = validate_public_url(payload.url)
        parse_quality(payload.mode, payload.quality)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    job_id = uuid.uuid4().hex
    with JOBS_LOCK:
        JOBS[job_id] = {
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
        _run_download_job, job_id, clean_url, payload.mode, payload.quality
    )
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}")
def get_job_status(job_id: str):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found or expired.")
        return {
            "job_id": job["job_id"],
            "stage": job["stage"],
            "progress": job["progress"],
            "filename": job["filename"],
            "error": job["error"],
        }


@app.get("/api/jobs/{job_id}/file")
def stream_job_file(job_id: str, background_tasks: BackgroundTasks):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found or expired.")
        if job["stage"] != "ready" or not job["file_path"]:
            raise HTTPException(status_code=409, detail="File is not ready yet.")
        file_path = Path(job["file_path"])
        filename = job["filename"]

    if not file_path.exists():
        _cleanup_job(job_id)
        raise HTTPException(status_code=404, detail="Processed file is missing.")

    background_tasks.add_task(_cleanup_job, job_id)
    return FileResponse(
        path=file_path,
        filename=filename,
        media_type="application/octet-stream",
    )


@app.post("/api/jobs/{job_id}/discard")
def discard_download_job(job_id: str):
    cleanup_now = False
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return {"status": "already_cleaned"}
        job["discarded"] = True
        if job["stage"] in ("ready", "error"):
            cleanup_now = True

    if cleanup_now:
        _cleanup_job(job_id)
    return {"status": "discarded"}
