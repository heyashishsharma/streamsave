"""API and extractor tests (with mocked yt-dlp extraction & job lifecycle)."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import extractor  # noqa: E402
import main  # noqa: E402


def test_health_endpoint():
    with TestClient(main.app) as client:
        resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "yt_dlp_version" in body["runtime"]
    assert "js_runtime" in body["runtime"]


def test_info_rejects_private_ip():
    with TestClient(main.app) as client:
        resp = client.post("/api/info", json={"url": "http://127.0.0.1:8000/health"})
    assert resp.status_code == 400
    assert "blocked" in resp.json()["detail"].lower()


def test_youtube_age_restricted_cookie_fallback(monkeypatch, tmp_path):
    cookie_file = tmp_path / "youtube_cookies.txt"
    cookie_file.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")

    monkeypatch.setattr(extractor, "_cookie_file_for_platform", lambda p: cookie_file if p == "youtube" else None)
    monkeypatch.setattr(extractor, "validate_public_url", lambda u: u)

    calls = []

    class FakeYDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=False):
            has_cookie = "cookiefile" in self.opts
            calls.append(has_cookie)
            if not has_cookie:
                raise extractor.yt_dlp.utils.DownloadError("Sign in to confirm your age")
            return {
                "title": "Age Restricted Demo",
                "thumbnail": "https://i.ytimg.com/vi/demo/hqdefault.jpg",
                "duration": 120,
                "uploader": "Creator",
                "age_limit": 18,
                "formats": [
                    {"vcodec": "avc1", "height": 1080},
                    {"vcodec": "avc1", "height": 720},
                ],
            }

    monkeypatch.setattr(extractor.yt_dlp, "YoutubeDL", FakeYDL)

    result = extractor.fetch_media_info("https://youtu.be/demo123?si=xyz")
    assert calls == [False, True]
    assert result["platform"] == "youtube"
    assert result["normalized_url"] == "https://www.youtube.com/watch?v=demo123"
    assert result["age_limit"] == 18
    assert [opt["id"] for opt in result["video_options"]] == ["video_1080", "video_720"]


def test_async_job_download_and_cleanup(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "validate_public_url", lambda u: u)

    def fake_download_media(url, mode, quality, job_id=None, on_progress=None):
        job_dir = tmp_path / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        out = job_dir / "Sample Video 🎵.mp4"
        out.write_bytes(b"fake-mp4-payload")
        if on_progress:
            on_progress("downloading", 50.0)
            on_progress("merging", 99.5)
        return out, out.name

    monkeypatch.setattr(main, "download_media", fake_download_media)
    monkeypatch.setattr(main, "DOWNLOAD_DIR", tmp_path)

    with TestClient(main.app) as client:
        create_resp = client.post(
            "/api/jobs",
            json={"url": "https://www.youtube.com/watch?v=demo", "mode": "video", "quality": "video_1080"},
        )
        assert create_resp.status_code == 200
        job_id = create_resp.json()["job_id"]

        status_resp = client.get(f"/api/jobs/{job_id}")
        assert status_resp.status_code == 200
        assert status_resp.json()["stage"] == "ready"
        assert status_resp.json()["filename"] == "Sample Video 🎵.mp4"

        file_resp = client.get(f"/api/jobs/{job_id}/file")
        assert file_resp.status_code == 200
        assert file_resp.content == b"fake-mp4-payload"
        assert "content-disposition" in file_resp.headers

        # Temp directory and job state should be cleaned up after streaming
        assert not (tmp_path / job_id).exists()
        missing_resp = client.get(f"/api/jobs/{job_id}")
        assert missing_resp.status_code == 404


def test_instagram_carousel_and_generic_18plus_info(monkeypatch):
    monkeypatch.setattr(extractor, "validate_public_url", lambda u: u)

    class FakeYDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=False):
            if "instagram.com" in url:
                return {
                    "_type": "playlist",
                    "entries": [
                        {
                            "title": "IG Carousel Reel",
                            "thumbnail": "https://cdninstagram.example/thumb.jpg",
                            "duration": 30,
                            "uploader": "creator_ig",
                            "age_limit": 0,
                            "formats": [{"vcodec": "avc1", "height": 1080}],
                        }
                    ],
                }
            return {
                "title": "Adult Tube Video",
                "thumbnail": "https://cdn.adult.example/thumb.jpg",
                "duration": 300,
                "uploader": "adult_channel",
                "age_limit": 18,
                "formats": [{"vcodec": "h264", "height": 720}],
            }

    monkeypatch.setattr(extractor.yt_dlp, "YoutubeDL", FakeYDL)

    ig = extractor.fetch_media_info("https://www.instagram.com/reel/C123/")
    assert ig["platform"] == "instagram"
    assert ig["title"] == "IG Carousel Reel"
    assert ig["video_options"][0]["id"] == "video_1080"

    adult = extractor.fetch_media_info("https://adult-tube.example/watch/99")
    assert adult["platform"] == "generic"
    assert adult["age_limit"] == 18
    assert [a["id"] for a in adult["audio_options"]] == [
        "audio_mp3_320",
        "audio_mp3_192",
        "audio_m4a",
    ]


def test_thumbnail_proxy_blocks_ssrf_and_invalid_job_mode():
    with TestClient(main.app) as client:
        thumb_resp = client.get("/api/thumbnail", params={"url": "http://127.0.0.1:8000/health"})
        assert thumb_resp.status_code == 400

        bad_job = client.post(
            "/api/jobs",
            json={"url": "https://www.youtube.com/watch?v=demo", "mode": "invalid", "quality": "video_1080"},
        )
        assert bad_job.status_code == 422


def test_detect_ffmpeg_fallback_dirs(monkeypatch, tmp_path):
    fake_bin = tmp_path / "ffmpeg_bin"
    fake_bin.mkdir()
    fake_exe = fake_bin / ("ffmpeg.exe" if extractor.os.name == "nt" else "ffmpeg")
    fake_exe.write_text("", encoding="utf-8")

    monkeypatch.delenv("FFMPEG_LOCATION", raising=False)
    monkeypatch.setattr(extractor.shutil, "which", lambda name, path=None: str(fake_exe) if path == str(fake_bin) else None)
    monkeypatch.setattr(extractor, "_windows_extra_bin_dirs", lambda: [fake_bin])

    assert extractor._detect_ffmpeg_location() == str(fake_bin)


def test_build_base_opts_resilience_and_ipv4(monkeypatch):
    monkeypatch.setenv("YTDLP_FORCE_IPV4", "true")
    opts = extractor._build_base_opts("youtube", use_cookies=False)
    assert opts["socket_timeout"] == 45
    assert opts["retries"] == 20
    assert opts["fragment_retries"] == 20
    assert opts["continuedl"] is True
    assert opts["http_chunk_size"] == 10 * 1024 * 1024
    assert opts["source_address"] == "0.0.0.0"

    generic_opts = extractor._build_base_opts("generic", use_cookies=False)
    assert generic_opts["http_chunk_size"] == 10 * 1024 * 1024
    assert "source_address" not in generic_opts

    ig_opts = extractor._build_base_opts("instagram", use_cookies=False)
    assert ig_opts["http_chunk_size"] == 10 * 1024 * 1024
    assert "source_address" not in ig_opts

    monkeypatch.setenv("YTDLP_FORCE_IPV4", "false")
    opts_v6 = extractor._build_base_opts("youtube", use_cookies=False)
    assert "source_address" not in opts_v6


def test_cloudflare_403_returns_friendly_403_without_cli_flags(monkeypatch):
    monkeypatch.setattr(extractor, "validate_public_url", lambda u: u)

    class FakeCloudflareYDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=False):
            raise extractor.yt_dlp.utils.DownloadError(
                'ERROR: [generic] Got HTTP Error 403 caused by Cloudflare anti-bot challenge; '
                'see https://github.com/yt-dlp/yt-dlp#impersonation for how to install the required '
                'impersonation dependency, and try again with --extractor-args "generic:impersonate"'
            )

    monkeypatch.setattr(extractor.yt_dlp, "YoutubeDL", FakeCloudflareYDL)

    with TestClient(main.app) as client:
        resp = client.post("/api/info", json={"url": "https://blocked-site.example/video/1"})

    assert resp.status_code == 403
    detail = resp.json()["detail"]
    assert "Cloudflare or anti-bot" in detail
    assert "--extractor-args" not in detail
    assert "impersonate" not in detail


def test_drm_and_timeout_error_mapping():
    drm_err = extractor.format_extraction_error(
        RuntimeError("ERROR: This video is known to use DRM protection"), "generic"
    )
    assert drm_err.status_code == 403
    assert "DRM-protected" in str(drm_err)

    timeout_err = extractor.format_extraction_error(
        RuntimeError("ERROR: [download] Got error: HTTPSConnectionPool: Read timed out."),
        "youtube",
    )
    assert timeout_err.status_code == 504
    assert "timed out" in str(timeout_err).lower()

    no_fmt_err = extractor.format_extraction_error(
        RuntimeError("ERROR: [XHamster] abc: No video formats found!; please report this issue"),
        "generic",
    )
    assert no_fmt_err.status_code == 422
    assert "yt-dlp extractor update" in str(no_fmt_err)
    assert "DRM" not in str(no_fmt_err)


def test_xhamster_plugin_loaded_and_decipher_roundtrip():
    with extractor.yt_dlp.YoutubeDL({"quiet": True}) as ydl:
        ie = ydl.get_info_extractor("XHamster")
    assert ie.__class__.__module__.startswith("yt_dlp_plugins.extractor")

    # Encode a sample https URL using PR #18213's algo 0 & custom base64 table to test _decipher_v2_token
    from yt_dlp_plugins.extractor import xhamster_patch as xp

    table = ie._TABLE
    key = ie._KEY
    # Pick seed whose ORDER[(imul(seed, 0xe8980ba3) >> 16) % 6] == 0
    seed = next(
        s for s in range(1, 500)
        if ie._ORDER[(xp._math_imul(s, 0xE8980BA3) >> 16) % 6] == 0
    )
    gen = xp._V2ByteGenerator(0, seed + key)
    plain = b"https://cdn.example.com/video.m3u8\x00"
    enc = bytes(b ^ next(gen) for b in plain) + (seed ^ key).to_bytes(4, "little")

    def encode_custom_b64(raw: bytes) -> str:
        out = []
        for i in range(0, len(raw), 3):
            chunk = raw[i : i + 3]
            val = int.from_bytes(chunk.ljust(3, b"\x00"), "big")
            chars = [table[(val >> shift) & 63] for shift in (18, 12, 6, 0)]
            out.append("".join(chars[: len(chunk) + 1]))
        return "".join(out)

    token = encode_custom_b64(enc)
    assert ie._decipher_format_url(token, "hls-h264") == "https://cdn.example.com/video.m3u8"


def test_download_discard_endpoint_cleans_job(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "validate_public_url", lambda u: u)
    monkeypatch.setattr(main, "DOWNLOAD_DIR", tmp_path)

    def fake_download(url, mode, quality, job_id, on_progress=None):
        job_dir = tmp_path / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        out = job_dir / "video.mp4"
        out.write_bytes(b"video-bytes")
        return out, "video.mp4"

    monkeypatch.setattr(main, "download_media", fake_download)

    with TestClient(main.app) as client:
        resp = client.post(
            "/api/jobs",
            json={"url": "https://youtube.com/watch?v=dQw4w9WgXcQ", "mode": "video", "quality": "video_1080"},
        )
        assert resp.status_code == 200
        job_id = resp.json()["job_id"]

        discard_resp = client.post(f"/api/jobs/{job_id}/discard")
        assert discard_resp.status_code == 200
        assert discard_resp.json()["status"] == "discarded"
        assert not (tmp_path / job_id).exists()

        discard_again = client.post(f"/api/jobs/{job_id}/discard")
        assert discard_again.status_code == 200
        assert discard_again.json()["status"] == "already_cleaned"



