"""URL validation, SSRF protection, YouTube-priority normalization, and quality allowlists."""

from __future__ import annotations

import ipaddress
import re
import socket
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

YOUTUBE_DOMAINS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}
INSTAGRAM_DOMAINS = {"instagram.com", "www.instagram.com", "instagr.am"}

VIDEO_QUALITY_RE = re.compile(r"^video_(\d{3,4}|best)$")
ALLOWED_AUDIO_QUALITIES: dict[str, tuple[str, str]] = {
    "audio_mp3_320": ("mp3", "320"),
    "audio_mp3_192": ("mp3", "192"),
    "audio_m4a": ("m4a", "0"),
}


def _is_disallowed_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return True if an IP (including IPv4-mapped IPv6) is non-public."""
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_reserved
        or ip_obj.is_multicast
        or ip_obj.is_unspecified
    )


def _assert_public_ip(hostname: str) -> None:
    """Resolve all IPv4/IPv6 records for hostname and reject internal targets."""
    try:
        addr_info = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise ValueError("Could not resolve domain host.") from exc

    if not addr_info:
        raise ValueError("No DNS records found for host.")

    for entry in addr_info:
        ip_raw = entry[4][0].split("%")[0]
        ip_obj = ipaddress.ip_address(ip_raw)
        if _is_disallowed_ip(ip_obj):
            raise ValueError("Access to internal or private network addresses is blocked.")


def validate_public_url(raw_url: str) -> str:
    """Validate that raw_url is a clean public HTTP(S) URL."""
    cleaned = raw_url.strip()
    if not cleaned:
        raise ValueError("Please enter a valid URL.")

    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise ValueError("Invalid URL. Only HTTP and HTTPS links are supported.")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing embedded credentials are not allowed.")

    _assert_public_ip(parsed.hostname)
    return cleaned


def detect_platform(url: str) -> str:
    """Detect source platform with YouTube checked at highest priority."""
    host = (urlparse(url).hostname or "").lower()
    if (
        host in YOUTUBE_DOMAINS
        or host.endswith(".youtube.com")
        or host.endswith(".youtube-nocookie.com")
    ):
        return "youtube"
    if host in INSTAGRAM_DOMAINS or host.endswith(".instagram.com"):
        return "instagram"
    return "generic"


def normalize_priority_url(url: str, platform: str) -> str:
    """Normalize YouTube URLs to canonical single-video links; keep others intact."""
    if platform != "youtube":
        return url

    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path_parts = [p for p in parsed.path.split("/") if p]

    if host in ("youtu.be", "www.youtu.be") and path_parts:
        return f"https://www.youtube.com/watch?v={path_parts[0]}"

    if parsed.path == "/watch":
        video_id = parse_qs(parsed.query).get("v", [None])[0]
        if video_id:
            return urlunparse(
                ("https", "www.youtube.com", "/watch", "", urlencode({"v": video_id}), "")
            )

    if len(path_parts) >= 2 and path_parts[0] in ("shorts", "live"):
        return f"https://www.youtube.com/{path_parts[0]}/{path_parts[1]}"

    if len(path_parts) >= 2 and path_parts[0] == "embed":
        return f"https://www.youtube.com/watch?v={path_parts[1]}"

    return url


def parse_quality(mode: str, quality: str) -> dict:
    """Validate download mode and quality strictly against allowlists."""
    if mode == "audio":
        if quality not in ALLOWED_AUDIO_QUALITIES:
            raise ValueError("Unsupported audio quality option.")
        codec, bitrate = ALLOWED_AUDIO_QUALITIES[quality]
        return {"mode": "audio", "codec": codec, "bitrate": bitrate}

    if mode == "video":
        match = VIDEO_QUALITY_RE.match(quality)
        if not match:
            raise ValueError("Unsupported video quality option.")
        value = match.group(1)
        height = None if value == "best" else int(value)
        if height is not None and not (144 <= height <= 4320):
            raise ValueError("Video resolution out of supported range.")
        return {"mode": "video", "height": height}

    raise ValueError("Mode must be 'video' or 'audio'.")
