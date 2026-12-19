"""Tests for the isolated Privacy Metadata Scrubber & Format Converter endpoints."""

from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import sys

from fastapi.testclient import TestClient
from PIL import Image
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402
import scrubber_router  # noqa: E402
import scrubber_service  # noqa: E402


def _make_jpg_with_exif() -> bytes:
    img = Image.new("RGB", (48, 32), (40, 90, 180))
    exif = Image.Exif()
    exif[271] = "TestCameraBrand"  # Make
    exif[272] = "TestModelX"       # Model
    exif[305] = "TestSoftware"     # Software
    buf = BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def _make_animated_gif() -> bytes:
    f1 = Image.new("RGBA", (24, 24), (255, 0, 0, 255))
    f2 = Image.new("RGBA", (24, 24), (0, 255, 0, 255))
    buf = BytesIO()
    f1.save(
        buf,
        format="GIF",
        save_all=True,
        append_images=[f2],
        duration=[100, 100],
        loop=0,
        comment=b"Private comment tag",
    )
    return buf.getvalue()


def test_scrubber_health():
    with TestClient(main.app) as client:
        resp = client.get("/api/scrubber/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["runtime"]["pillow_available"] is True


def test_scrubber_rejects_bad_extension():
    with TestClient(main.app) as client:
        resp = client.post(
            "/api/scrubber/inspect",
            files={"file": ("script.exe", b"MZ-not-media", "application/octet-stream")},
        )
    assert resp.status_code == 400
    assert "Unsupported file extension" in resp.json()["detail"]


def test_scrubber_strips_exif_from_jpg_and_converts_to_png(monkeypatch, tmp_path):
    monkeypatch.setattr(scrubber_service, "SCRUBBER_DIR", tmp_path)
    monkeypatch.setattr(scrubber_router, "SCRUBBER_DIR", tmp_path)

    payload = _make_jpg_with_exif()
    with TestClient(main.app) as client:
        inspect_resp = client.post(
            "/api/scrubber/inspect",
            files={"file": ("vacation_photo.jpg", payload, "image/jpeg")},
        )
        assert inspect_resp.status_code == 200
        info = inspect_resp.json()
        job_id = info["job_id"]
        assert info["media_kind"] == "image"
        assert info["metadata_count"] >= 3
        keys = {t["key"] for t in info["metadata_tags"]}
        assert "Make" in keys

        start_resp = client.post(
            f"/api/scrubber/jobs/{job_id}",
            json={"format_id": "scrub_png"},
        )
        assert start_resp.status_code == 200

        status_resp = client.get(f"/api/scrubber/jobs/{job_id}")
        assert status_resp.status_code == 200
        status_body = status_resp.json()
        assert status_body["stage"] == "ready"
        assert status_body["filename"].endswith(".png")
        assert status_body["remaining_metadata_count"] == 0

        file_resp = client.get(f"/api/scrubber/jobs/{job_id}/file")
        assert file_resp.status_code == 200
        with Image.open(BytesIO(file_resp.content)) as out_img:
            assert out_img.format == "PNG"
            assert out_img.size == (48, 32)
            assert len(out_img.getexif()) == 0

        assert not (tmp_path / job_id).exists()


def test_scrubber_cleans_animated_gif_and_preserves_frames(monkeypatch, tmp_path):
    monkeypatch.setattr(scrubber_service, "SCRUBBER_DIR", tmp_path)
    monkeypatch.setattr(scrubber_router, "SCRUBBER_DIR", tmp_path)

    gif_bytes = _make_animated_gif()
    with TestClient(main.app) as client:
        inspect_resp = client.post(
            "/api/scrubber/inspect",
            files={"file": ("clip.gif", gif_bytes, "image/gif")},
        )
        assert inspect_resp.status_code == 200
        info = inspect_resp.json()
        job_id = info["job_id"]
        assert info["media_kind"] == "gif"

        start_resp = client.post(
            f"/api/scrubber/jobs/{job_id}",
            json={"format_id": "scrub_original"},
        )
        assert start_resp.status_code == 200

        file_resp = client.get(f"/api/scrubber/jobs/{job_id}/file")
        assert file_resp.status_code == 200
        with Image.open(BytesIO(file_resp.content)) as out_gif:
            assert out_gif.format == "GIF"
            assert getattr(out_gif, "n_frames", 1) == 2
            assert "comment" not in out_gif.info

    shutil.rmtree(tmp_path, ignore_errors=True)


def test_scrubber_strips_mp4_metadata(monkeypatch, tmp_path):
    ffmpeg_bin = scrubber_service._find_bin("ffmpeg")
    if not ffmpeg_bin:
        pytest.skip("FFmpeg not available")

    monkeypatch.setattr(scrubber_service, "SCRUBBER_DIR", tmp_path)
    monkeypatch.setattr(scrubber_router, "SCRUBBER_DIR", tmp_path)

    src_mp4 = tmp_path / "source_tagged.mp4"
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=64x64:d=0.4",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-metadata",
            "title=PrivateVideoTitle",
            "-metadata",
            "comment=CameraGPSComment",
            str(src_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    with TestClient(main.app) as client:
        inspect_resp = client.post(
            "/api/scrubber/inspect",
            files={"file": ("source_tagged.mp4", src_mp4.read_bytes(), "video/mp4")},
        )
        assert inspect_resp.status_code == 200
        info = inspect_resp.json()
        job_id = info["job_id"]
        assert info["media_kind"] == "video"
        assert info["metadata_count"] >= 2
        keys = {t["key"] for t in info["metadata_tags"]}
        assert "title" in keys

        start_resp = client.post(
            f"/api/scrubber/jobs/{job_id}",
            json={"format_id": "scrub_mp4"},
        )
        assert start_resp.status_code == 200

        status_resp = client.get(f"/api/scrubber/jobs/{job_id}")
        assert status_resp.status_code == 200
        status_body = status_resp.json()
        assert status_body["stage"] == "ready"
        assert status_body["remaining_metadata_count"] == 0

        file_resp = client.get(f"/api/scrubber/jobs/{job_id}/file")
        assert file_resp.status_code == 200
        assert len(file_resp.content) > 500
        assert not (tmp_path / job_id).exists()


def test_scrubber_discard_endpoint_cleans_uploaded_session(monkeypatch, tmp_path):
    monkeypatch.setattr(scrubber_service, "SCRUBBER_DIR", tmp_path)
    monkeypatch.setattr(scrubber_router, "SCRUBBER_DIR", tmp_path)

    payload = _make_jpg_with_exif()
    with TestClient(main.app) as client:
        inspect_resp = client.post(
            "/api/scrubber/inspect",
            files={"file": ("discard_me.jpg", payload, "image/jpeg")},
        )
        assert inspect_resp.status_code == 200
        job_id = inspect_resp.json()["job_id"]
        assert (tmp_path / job_id).exists()

        discard_resp = client.post(f"/api/scrubber/jobs/{job_id}/discard")
        assert discard_resp.status_code == 200
        assert discard_resp.json()["status"] == "discarded"
        assert not (tmp_path / job_id).exists()

        # Idempotent when already removed
        discard_again = client.post(f"/api/scrubber/jobs/{job_id}/discard")
        assert discard_again.status_code == 200
        assert discard_again.json()["status"] == "already_cleaned"
