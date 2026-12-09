"""yt-dlp media extraction and download engine with YouTube priority, cookie fallback, and PO tokens."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Callable, Optional

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import yt_dlp  # noqa: E402

from security import (  # noqa: E402
    detect_platform,
    normalize_priority_url,
    parse_quality,
    validate_public_url,
)

DOWNLOAD_DIR = Path(tempfile.gettempdir()) / "media_downloads"
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)


class MediaExtractionError(Exception):
    """User-facing extraction or download failure with HTTP status code."""

    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


AUTH_ERROR_KEYWORDS = (
    "age-restricted",
    "confirm your age",
    "sign in",
    "login required",
    "cookies",
    "empty media response",
    "rate-limit",
    "not a bot",
)


def _resolve_optional_path(raw_path: str) -> Optional[Path]:
    value = raw_path.strip()
    if not value:
        return None
    p = Path(value)
    if not p.is_absolute():
        p = BASE_DIR / p
    return p


def _windows_extra_bin_dirs() -> list[Path]:
    """Return common Windows tool directories (WinGet, Scoop, Chocolatey) for non-refreshed shells."""
    if os.name != "nt":
        return []
    dirs: list[Path] = []
    local_app_data = os.getenv("LOCALAPPDATA", "")
    if local_app_data:
        winget_links = Path(local_app_data) / "Microsoft" / "WinGet" / "Links"
        if winget_links.is_dir():
            dirs.append(winget_links)
        winget_pkgs = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
        if winget_pkgs.is_dir():
            for bin_dir in winget_pkgs.glob("Gyan.FFmpeg*/*/bin"):
                if bin_dir.is_dir():
                    dirs.append(bin_dir)
    for candidate in (
        Path.home() / "scoop" / "shims",
        Path("C:/ProgramData/chocolatey/bin"),
        Path("C:/ffmpeg/bin"),
    ):
        if candidate.is_dir():
            dirs.append(candidate)
    return dirs


def _find_executable(name: str) -> Optional[str]:
    found = shutil.which(name)
    if found:
        return found
    for bin_dir in _windows_extra_bin_dirs():
        found = shutil.which(name, path=str(bin_dir))
        if found:
            return found
    return None


def _detect_js_runtimes() -> dict[str, dict]:
    """Prefer Deno for yt-dlp-ejs; fall back to Node.js (>=22) when Deno is absent."""
    deno_path = _find_executable("deno")
    if not deno_path:
        home_deno = Path.home() / ".deno" / "bin" / ("deno.exe" if os.name == "nt" else "deno")
        if home_deno.exists():
            deno_path = str(home_deno)
    if deno_path:
        return {"deno": {"path": deno_path}}

    node_path = _find_executable("node")
    if node_path:
        return {"node": {"path": node_path}}

    return {}


def _detect_ffmpeg_location() -> Optional[str]:
    configured = os.getenv("FFMPEG_LOCATION", "").strip()
    if configured:
        p = Path(configured)
        return str(p.parent if p.is_file() else p)
    ffmpeg_path = _find_executable("ffmpeg")
    if ffmpeg_path:
        return str(Path(ffmpeg_path).parent)
    return None


def get_runtime_status() -> dict:
    """Return environment diagnostics for /health without exposing secret paths."""
    yt_cookies = _resolve_optional_path(os.getenv("YT_COOKIES_PATH", ""))
    ig_cookies = _resolve_optional_path(os.getenv("IG_COOKIES_PATH", ""))
    js_runtimes = _detect_js_runtimes()
    ffmpeg_loc = _detect_ffmpeg_location()

    return {
        "yt_dlp_version": getattr(yt_dlp.version, "__version__", "unknown"),
        "js_runtime": next(iter(js_runtimes.keys()), None),
        "ffmpeg_available": bool(ffmpeg_loc and shutil.which("ffmpeg", path=ffmpeg_loc)),
        "ffprobe_available": bool(ffmpeg_loc and shutil.which("ffprobe", path=ffmpeg_loc)),
        "yt_cookies_configured": bool(yt_cookies and yt_cookies.exists()),
        "ig_cookies_configured": bool(ig_cookies and ig_cookies.exists()),
        "pot_provider_url": os.getenv("POT_PROVIDER_URL", "").strip() or None,
    }


def _max_duration_seconds() -> int:
    return int(os.getenv("MAX_DURATION_SECONDS", "7200"))


def _max_filesize_bytes() -> int:
    return int(os.getenv("MAX_FILESIZE_BYTES", str(2 * 1024 * 1024 * 1024)))


def _match_filter(info: dict, *, incomplete: bool):
    if info.get("is_live"):
        return "Livestreams are not supported."
    limit = _max_duration_seconds()
    duration = info.get("duration")
    if duration is not None and duration > limit:
        return f"Media exceeds the {limit // 60}-minute limit."
    return None


def _cookie_file_for_platform(platform: str) -> Optional[Path]:
    if platform == "youtube":
        p = _resolve_optional_path(os.getenv("YT_COOKIES_PATH", ""))
        return p if p and p.exists() else None
    if platform == "instagram":
        p = _resolve_optional_path(os.getenv("IG_COOKIES_PATH", ""))
        return p if p and p.exists() else None
    return None


def _build_base_opts(platform: str, use_cookies: bool = False) -> dict:
    opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "restrictfilenames": True,
        "socket_timeout": 45,
        "retries": 20,
        "fragment_retries": 20,
        "extractor_retries": 5,
        "file_access_retries": 5,
        "continuedl": True,
        "http_chunk_size": 10 * 1024 * 1024,
        "retry_sleep_functions": {
            "http": lambda n: min(2 * n, 15),
            "fragment": lambda n: min(2 * n, 15),
        },
        "max_filesize": _max_filesize_bytes(),
        "match_filter": _match_filter,
        "remote_components": ["ejs:github"],
    }

    js_runtimes = _detect_js_runtimes()
    if js_runtimes:
        opts["js_runtimes"] = js_runtimes

    ffmpeg_loc = _detect_ffmpeg_location()
    if ffmpeg_loc:
        opts["ffmpeg_location"] = ffmpeg_loc

    if platform == "youtube":
        if os.getenv("YTDLP_FORCE_IPV4", "true").strip().lower() in ("1", "true", "yes"):
            opts["source_address"] = "0.0.0.0"
        pot_url = os.getenv("POT_PROVIDER_URL", "").strip()
        if pot_url:
            opts["extractor_args"] = {
                "youtubepot-bgutilhttp": {"base_url": [pot_url]}
            }

    elif platform == "instagram":
        opts["sleep_requests"] = 1.5

    if use_cookies:
        cookie_path = _cookie_file_for_platform(platform)
        if cookie_path:
            opts["cookiefile"] = str(cookie_path)

    return opts


def _needs_cookie_retry(err: Exception, platform: str) -> bool:
    if platform not in ("youtube", "instagram"):
        return False
    msg = str(err).lower()
    return any(k in msg for k in AUTH_ERROR_KEYWORDS)


def _unwrap_info(info: dict) -> dict:
    """Unwrap multi-item responses (such as Instagram carousels) cleanly."""
    if info.get("_type") == "playlist" and info.get("entries"):
        first = next((entry for entry in info["entries"] if entry), None)
        if first:
            return first
    return info


def format_extraction_error(err: Exception, platform: str) -> MediaExtractionError:
    """Translate raw yt-dlp / network errors into clean, user-friendly messages."""
    raw = str(err)
    msg = raw.lower()

    if any(
        k in msg
        for k in (
            "cloudflare",
            "anti-bot",
            "impersonate",
            "verify you are human",
            "turnstile",
            "captcha",
        )
    ):
        return MediaExtractionError(
            "This site is protected by Cloudflare or anti-bot verification and cannot be fetched automatically.",
            status_code=403,
        )

    if any(k in msg for k in ("drm", "widevine", "fairplay", "playready")):
        return MediaExtractionError(
            "This media is DRM-protected (Widevine, FairPlay, or PlayReady) and cannot be downloaded.",
            status_code=403,
        )

    if platform == "youtube" and any(k in msg for k in AUTH_ERROR_KEYWORDS):
        return MediaExtractionError(
            "YouTube requires a valid age-verified session for this video. Refresh secrets/youtube_cookies.txt and verify the PO Token server is running.",
            status_code=403,
        )

    if platform == "instagram" and any(k in msg for k in AUTH_ERROR_KEYWORDS):
        return MediaExtractionError(
            "Instagram requires login or temporarily rate-limited this request. Refresh secrets/ig_cookies.txt or try again shortly.",
            status_code=403,
        )

    if any(k in msg for k in ("http error 403", "403: forbidden", "access denied")):
        return MediaExtractionError(
            "Access was denied by the source website (HTTP 403). It may require a paid account or block automated downloads.",
            status_code=403,
        )

    if any(k in msg for k in ("subscribers-only", "members-only", "private video")):
        return MediaExtractionError(
            "This video is private or restricted to paid members and cannot be downloaded.",
            status_code=403,
        )

    if any(k in msg for k in ("video is unavailable", "video unavailable", "http error 404", "not found")):
        return MediaExtractionError(
            "This media is unavailable, private, or has been removed.",
            status_code=404,
        )

    if any(k in msg for k in ("read timed out", "timed out", "connection reset", "incomplete read")):
        return MediaExtractionError(
            "The source CDN timed out while streaming. Please try the download again.",
            status_code=504,
        )

    if "unsupported url" in msg:
        return MediaExtractionError(
            "This URL is not supported or does not contain a direct media page.",
            status_code=422,
        )

    if any(k in msg for k in ("no video formats found", "unable to extract")):
        return MediaExtractionError(
            "Could not extract playable formats from this page (the site may have changed its stream layout and requires a yt-dlp extractor update).",
            status_code=422,
        )

    cleaned = raw.split("; see https://")[0].strip()
    if cleaned.startswith("ERROR:"):
        cleaned = cleaned[len("ERROR:") :].strip()
    return MediaExtractionError(cleaned or "Could not extract media from this URL.", status_code=422)


def _run_with_cookie_fallback(platform: str, runner: Callable[[bool], object]):
    """Try anonymous extraction first to preserve cookie health, then retry with cookies."""
    try:
        return runner(False)
    except yt_dlp.utils.DownloadError as err:
        if not _needs_cookie_retry(err, platform):
            raise format_extraction_error(err, platform) from err
        cookie_path = _cookie_file_for_platform(platform)
        if not cookie_path:
            if platform == "youtube":
                raise MediaExtractionError(
                    "This YouTube video is age-restricted or gated by sign-in/bot verification. "
                    "Add an age-verified secrets/youtube_cookies.txt file to unlock it.",
                    status_code=403,
                ) from err
            raise MediaExtractionError(
                "This Instagram media requires login or hit a rate limit. "
                "Add secrets/ig_cookies.txt to enable authenticated extraction.",
                status_code=403,
            ) from err
        try:
            return runner(True)
        except yt_dlp.utils.DownloadError as retry_err:
            raise format_extraction_error(retry_err, platform) from retry_err


def fetch_media_info(raw_url: str) -> dict:
    clean_url = validate_public_url(raw_url)
    platform = detect_platform(clean_url)
    target_url = normalize_priority_url(clean_url, platform)

    def _extract(use_cookies: bool) -> dict:
        opts = _build_base_opts(platform, use_cookies=use_cookies)
        with yt_dlp.YoutubeDL(opts) as ydl:
            return ydl.extract_info(target_url, download=False)

    raw_info = _run_with_cookie_fallback(platform, _extract)
    info = _unwrap_info(raw_info)

    if info.get("is_live"):
        raise ValueError("Livestreams are not supported.")

    duration = info.get("duration")
    max_dur = _max_duration_seconds()
    if duration is not None and duration > max_dur:
        raise ValueError(f"Media exceeds the {max_dur // 60}-minute duration limit.")

    heights = {
        int(f["height"])
        for f in info.get("formats", [])
        if f.get("vcodec") not in (None, "none") and f.get("height")
    }
    sorted_heights = sorted((h for h in heights if h >= 240), reverse=True)

    video_options = [
        {"id": f"video_{h}", "label": f"{h}p MP4", "height": h}
        for h in sorted_heights
    ] or [{"id": "video_best", "label": "Best Available MP4", "height": None}]

    audio_options = [
        {"id": "audio_mp3_320", "label": "MP3 — 320 kbps (High)", "codec": "mp3", "bitrate": "320"},
        {"id": "audio_mp3_192", "label": "MP3 — 192 kbps (Standard)", "codec": "mp3", "bitrate": "192"},
        {"id": "audio_m4a", "label": "M4A — Original AAC", "codec": "m4a", "bitrate": "0"},
    ]

    return {
        "platform": platform,
        "normalized_url": target_url,
        "title": info.get("title") or "Untitled Media",
        "thumbnail": info.get("thumbnail"),
        "duration": duration,
        "uploader": info.get("uploader") or info.get("channel"),
        "age_limit": info.get("age_limit") or 0,
        "video_options": video_options,
        "audio_options": audio_options,
    }


def _find_output_file(job_dir: Path) -> Path:
    candidates = [
        p
        for p in job_dir.iterdir()
        if p.is_file() and not p.name.endswith((".part", ".ytdl", ".temp", ".tmp"))
    ]
    if not candidates:
        raise RuntimeError("Download completed, but no output file was produced.")
    return max(candidates, key=lambda p: p.stat().st_mtime)


def download_media(
    raw_url: str,
    mode: str,
    quality: str,
    job_id: Optional[str] = None,
    on_progress: Optional[Callable[[str, float], None]] = None,
) -> tuple[Path, str]:
    clean_url = validate_public_url(raw_url)
    platform = detect_platform(clean_url)
    target_url = normalize_priority_url(clean_url, platform)
    spec = parse_quality(mode, quality)

    job_dir = DOWNLOAD_DIR / (job_id or uuid.uuid4().hex)
    job_dir.mkdir(parents=True, exist_ok=True)

    def _progress_hook(d: dict) -> None:
        if not on_progress:
            return
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes") or 0
            pct = round((downloaded / total) * 100, 1) if total > 0 else 0.0
            on_progress("downloading", min(pct, 99.0))
        elif d.get("status") == "finished":
            on_progress("merging", 99.0)

    def _postprocessor_hook(d: dict) -> None:
        if not on_progress:
            return
        if d.get("status") in ("started", "processing"):
            on_progress("merging", 99.5)

    def _run(use_cookies: bool) -> Path:
        for item in job_dir.iterdir():
            if item.is_file():
                item.unlink(missing_ok=True)

        opts = _build_base_opts(platform, use_cookies=use_cookies)
        opts["outtmpl"] = str(job_dir / "%(title).80s.%(ext)s")
        opts["progress_hooks"] = [_progress_hook]
        opts["postprocessor_hooks"] = [_postprocessor_hook]

        if spec["mode"] == "audio":
            if spec["codec"] == "m4a":
                opts["format"] = "bestaudio[ext=m4a]/bestaudio/best"
            else:
                opts["format"] = "bestaudio/best"
            opts["postprocessors"] = [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": spec["codec"],
                    "preferredquality": spec["bitrate"],
                }
            ]
        else:
            height = spec["height"]
            if height is not None:
                opts["format"] = (
                    f"bestvideo[height<={height}][ext=mp4]+bestaudio[ext=m4a]/"
                    f"bestvideo[height<={height}]+bestaudio/best[height<={height}]/best"
                )
            else:
                opts["format"] = "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best"
            opts["merge_output_format"] = "mp4"

        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.extract_info(target_url, download=True)

        return _find_output_file(job_dir)

    try:
        output_file = _run_with_cookie_fallback(platform, _run)
        return output_file, output_file.name
    except Exception:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise
