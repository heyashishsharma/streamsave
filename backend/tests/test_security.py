"""Unit tests for SSRF protection, YouTube-priority routing, and quality validation."""

import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import security


def test_validate_public_url_rejects_bad_schemes():
    with pytest.raises(ValueError, match="HTTP and HTTPS"):
        security.validate_public_url("file:///etc/passwd")
    with pytest.raises(ValueError, match="HTTP and HTTPS"):
        security.validate_public_url("ftp://example.com/video.mp4")


def test_validate_public_url_rejects_embedded_credentials():
    with pytest.raises(ValueError, match="credentials"):
        security.validate_public_url("https://user:pass@youtube.com/watch?v=123")


def test_validate_public_url_blocks_loopback_and_private_ips(monkeypatch):
    def fake_getaddrinfo(host, port):
        mapping = {
            "localhost": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))],
            "metadata.internal": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 0))],
            "ipv6local": [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::ffff:127.0.0.1", 0, 0, 0))],
            "public.example": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))],
        }
        return mapping[host]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

    for bad in ("http://localhost:8000", "http://metadata.internal/latest", "http://ipv6local/"):
        with pytest.raises(ValueError, match="blocked"):
            security.validate_public_url(bad)

    assert security.validate_public_url("https://public.example/video") == "https://public.example/video"


def test_youtube_priority_detection_and_normalization():
    assert security.detect_platform("https://youtu.be/dQw4w9WgXcQ") == "youtube"
    assert security.detect_platform("https://music.youtube.com/watch?v=abc123") == "youtube"
    assert security.detect_platform("https://www.instagram.com/reel/XYZ/") == "instagram"
    assert security.detect_platform("https://example-adult-site.com/view/123") == "generic"

    assert (
        security.normalize_priority_url("https://youtu.be/dQw4w9WgXcQ?si=tracking", "youtube")
        == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    )
    assert (
        security.normalize_priority_url(
            "https://www.youtube.com/watch?v=abc123&list=RDabc123&index=2", "youtube"
        )
        == "https://www.youtube.com/watch?v=abc123"
    )
    assert (
        security.normalize_priority_url("https://www.youtube.com/shorts/shortId99?feature=share", "youtube")
        == "https://www.youtube.com/shorts/shortId99"
    )
    assert (
        security.normalize_priority_url("https://www.youtube.com/embed/emb123?autoplay=1", "youtube")
        == "https://www.youtube.com/watch?v=emb123"
    )


def test_parse_quality_allowlists():
    assert security.parse_quality("video", "video_1080") == {"mode": "video", "height": 1080}
    assert security.parse_quality("video", "video_best") == {"mode": "video", "height": None}
    assert security.parse_quality("audio", "audio_mp3_320") == {
        "mode": "audio",
        "codec": "mp3",
        "bitrate": "320",
    }
    assert security.parse_quality("audio", "audio_m4a") == {
        "mode": "audio",
        "codec": "m4a",
        "bitrate": "0",
    }

    with pytest.raises(ValueError):
        security.parse_quality("audio", "audio_flac_999")
    with pytest.raises(ValueError):
        security.parse_quality("video", "video_99999")
    with pytest.raises(ValueError):
        security.parse_quality("other", "video_1080")
