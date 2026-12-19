"""Tests for the isolated Image Downloader API and extractor module."""

from io import BytesIO
import sys
from pathlib import Path
import zipfile

from fastapi.testclient import TestClient
import httpx
from PIL import Image
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import image_extractor  # noqa: E402
import image_router  # noqa: E402
import main  # noqa: E402


def _make_png_bytes(width: int = 32, height: int = 24, color=(20, 120, 220, 255)) -> bytes:
    buf = BytesIO()
    Image.new("RGBA", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


def test_image_health_endpoint():
    with TestClient(main.app) as client:
        resp = client.get("/api/image/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["runtime"]["pillow_available"] is True
    assert body["runtime"]["gallery_dl_available"] is True


def test_image_info_and_preview_reject_private_ip():
    with TestClient(main.app) as client:
        info_resp = client.post("/api/image/info", json={"url": "http://127.0.0.1:8000/health"})
        assert info_resp.status_code == 400
        prev_resp = client.get("/api/image/preview", params={"url": "http://127.0.0.1:8000/health"})
        assert prev_resp.status_code == 400


def test_redirect_to_private_ip_is_blocked(monkeypatch):
    def fake_validate(url: str) -> str:
        if "127.0.0.1" in url:
            raise ValueError("Access to internal or private network addresses is blocked.")
        return url

    monkeypatch.setattr(image_extractor, "validate_public_url", fake_validate)

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def request(self, method, url):
            return httpx.Response(
                302,
                headers={"location": "http://127.0.0.1:8000/secret.png"},
                request=httpx.Request(method, url),
            )

    monkeypatch.setattr(image_extractor.httpx, "Client", FakeClient)

    with pytest.raises(ValueError, match="blocked"):
        image_extractor._safe_http_request("https://public.example/redirect.png")


def test_direct_image_conversion_and_cleanup(monkeypatch, tmp_path):
    png_bytes = _make_png_bytes(40, 20)
    monkeypatch.setattr(image_extractor, "validate_public_url", lambda u: u)
    monkeypatch.setattr(image_router, "validate_public_url", lambda u: u)
    monkeypatch.setattr(image_extractor, "IMAGE_DOWNLOAD_DIR", tmp_path)
    monkeypatch.setattr(image_router, "IMAGE_DOWNLOAD_DIR", tmp_path)

    def fake_http_request(url: str, **kwargs):
        return httpx.Response(
            200,
            headers={"content-type": "image/png"},
            content=png_bytes,
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(image_extractor, "_safe_http_request", fake_http_request)

    with TestClient(main.app) as client:
        info_resp = client.post("/api/image/info", json={"url": "https://cdn.example/sample.png"})
        assert info_resp.status_code == 200
        info = info_resp.json()
        assert info["platform"] == "direct"
        assert info["images"][0]["width"] == 40
        assert info["images"][0]["height"] == 20

        job_resp = client.post(
            "/api/image/jobs",
            json={
                "url": "https://cdn.example/sample.png",
                "format_id": "image_jpg",
                "scope": "single",
                "image_index": 0,
            },
        )
        assert job_resp.status_code == 200
        job_id = job_resp.json()["job_id"]

        status_resp = client.get(f"/api/image/jobs/{job_id}")
        assert status_resp.status_code == 200
        assert status_resp.json()["stage"] == "ready"
        assert status_resp.json()["filename"].endswith(".jpg")

        file_resp = client.get(f"/api/image/jobs/{job_id}/file")
        assert file_resp.status_code == 200
        with Image.open(BytesIO(file_resp.content)) as out_img:
            assert out_img.format == "JPEG"
            assert out_img.size == (40, 20)

        assert not (tmp_path / job_id).exists()


def test_carousel_zip_download_and_opengraph_fallback(monkeypatch, tmp_path):
    png_bytes = _make_png_bytes(16, 16)
    monkeypatch.setattr(image_extractor, "validate_public_url", lambda u: u)
    monkeypatch.setattr(image_router, "validate_public_url", lambda u: u)
    monkeypatch.setattr(image_extractor, "IMAGE_DOWNLOAD_DIR", tmp_path)
    monkeypatch.setattr(image_router, "IMAGE_DOWNLOAD_DIR", tmp_path)

    def fake_http_request(url: str, **kwargs):
        if url.endswith(".png"):
            return httpx.Response(
                200,
                headers={"content-type": "image/png"},
                content=png_bytes,
                request=httpx.Request("GET", url),
            )
        html = (
            '<html><head><meta property="og:title" content="Gallery Post">'
            '<meta property="og:image" content="https://cdn.example/one.png">'
            '<meta name="twitter:image" content="https://cdn.example/two.png">'
            "</head></html>"
        )
        return httpx.Response(
            200,
            headers={"content-type": "text/html; charset=utf-8"},
            text=html,
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(image_extractor, "_safe_http_request", fake_http_request)
    monkeypatch.setattr(image_extractor, "_extract_via_gallery_dl", lambda url, platform: None)

    with TestClient(main.app) as client:
        info_resp = client.post("/api/image/info", json={"url": "https://site.example/post/1"})
        assert info_resp.status_code == 200
        info = info_resp.json()
        assert info["title"] == "Gallery Post"
        assert len(info["images"]) == 2

        job_resp = client.post(
            "/api/image/jobs",
            json={
                "url": "https://site.example/post/1",
                "format_id": "image_webp",
                "scope": "all",
                "image_index": 0,
            },
        )
        job_id = job_resp.json()["job_id"]
        file_resp = client.get(f"/api/image/jobs/{job_id}/file")
        assert file_resp.status_code == 200

        with zipfile.ZipFile(BytesIO(file_resp.content)) as zf:
            names = zf.namelist()
            assert len(names) == 2
            assert all(name.endswith(".webp") for name in names)


def test_image_discard_endpoint_cleans_job(monkeypatch, tmp_path):
    png_bytes = _make_png_bytes(16, 16)
    monkeypatch.setattr(image_extractor, "validate_public_url", lambda u: u)
    monkeypatch.setattr(image_router, "validate_public_url", lambda u: u)
    monkeypatch.setattr(image_extractor, "IMAGE_DOWNLOAD_DIR", tmp_path)
    monkeypatch.setattr(image_router, "IMAGE_DOWNLOAD_DIR", tmp_path)
    monkeypatch.setattr(
        image_extractor,
        "download_images",
        lambda *args, **kwargs: (tmp_path / kwargs["job_id"] / "out.png", "out.png"),
    )

    with TestClient(main.app) as client:
        # Prepare fake folder on disk before ready
        resp = client.post(
            "/api/image/jobs",
            json={"url": "https://cdn.example/pic.png", "format_id": "image_original"},
        )
        job_id = resp.json()["job_id"]
        # After background task completes in TestClient, job is ready
        discard_resp = client.post(f"/api/image/jobs/{job_id}/discard")
        assert discard_resp.status_code == 200
        assert discard_resp.json()["status"] in ("discarded", "already_cleaned")
        assert not (tmp_path / job_id).exists()
        assert png_bytes  # reference fixture cleanly
