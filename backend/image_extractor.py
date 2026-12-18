"""Isolated image extraction and conversion engine (direct images, gallery-dl, OG meta, YouTube thumbnails)."""

from __future__ import annotations

from html.parser import HTMLParser
import importlib.util
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Callable, Literal, Optional
from urllib.parse import parse_qs, urljoin, urlparse
import uuid
import zipfile

import httpx
from PIL import Image

from security import detect_platform, validate_public_url

BASE_DIR = Path(__file__).resolve().parent
IMAGE_DOWNLOAD_DIR = Path(tempfile.gettempdir()) / "image_downloads"
IMAGE_DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

MAX_IMAGE_BYTES = int(os.getenv("MAX_IMAGE_BYTES", str(25 * 1024 * 1024)))
MAX_GALLERY_ITEMS = 20

IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "gif", "bmp", "avif", "tiff"}
VIDEO_EXTENSIONS = {"mp4", "m4v", "mov", "webm", "mkv", "avi", "m3u8", "mpd"}

ALLOWED_IMAGE_FORMATS: dict[str, tuple[str, Optional[str]]] = {
    "image_original": ("original", None),
    "image_jpg": ("jpg", "JPEG"),
    "image_png": ("png", "PNG"),
    "image_webp": ("webp", "WEBP"),
}

EXT_BY_MIME = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
    "image/bmp": "bmp",
    "image/avif": "avif",
    "image/tiff": "tiff",
}


class ImageExtractionError(Exception):
    """User-facing image extraction or download failure with HTTP status code."""

    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


def _resolve_optional_path(raw_path: str) -> Optional[Path]:
    value = raw_path.strip()
    if not value:
        return None
    p = Path(value)
    if not p.is_absolute():
        p = BASE_DIR / p
    return p


def get_image_runtime_status() -> dict:
    """Return diagnostics for /api/image/health without exposing secret paths."""
    ig_cookies = _resolve_optional_path(os.getenv("IG_COOKIES_PATH", ""))
    return {
        "pillow_available": importlib.util.find_spec("PIL") is not None,
        "gallery_dl_available": importlib.util.find_spec("gallery_dl") is not None,
        "ig_cookies_configured": bool(ig_cookies and ig_cookies.exists()),
        "max_image_mb": round(MAX_IMAGE_BYTES / (1024 * 1024)),
    }


def parse_image_format(format_id: str) -> tuple[str, Optional[str]]:
    if format_id not in ALLOWED_IMAGE_FORMATS:
        raise ValueError("Unsupported image format option.")
    return ALLOWED_IMAGE_FORMATS[format_id]


def _safe_http_request(
    url: str,
    *,
    method: str = "GET",
    timeout: float = 15.0,
    max_bytes: int = MAX_IMAGE_BYTES,
) -> httpx.Response:
    """Perform an HTTP request validating every redirect hop against SSRF."""
    current = validate_public_url(url)
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "image/avif,image/webp,image/apng,image/*,text/html,*/*;q=0.8",
    }

    with httpx.Client(timeout=timeout, follow_redirects=False, headers=headers) as client:
        for _ in range(6):
            resp = client.request(method, current)
            if resp.is_redirect and resp.headers.get("location"):
                next_url = urljoin(current, resp.headers["location"])
                current = validate_public_url(next_url)
                continue
            if len(resp.content) > max_bytes:
                raise ImageExtractionError(
                    f"Image exceeds the {max_bytes // (1024 * 1024)} MB size limit.",
                    status_code=413,
                )
            return resp

    raise ImageExtractionError("Too many redirects while fetching image.", status_code=422)


def _guess_ext_from_url(url: str) -> str:
    path = urlparse(url).path.lower()
    if "." in path.rsplit("/", 1)[-1]:
        ext = path.rsplit(".", 1)[-1]
        if ext in IMAGE_EXTENSIONS:
            return "jpg" if ext == "jpeg" else ext
    return "jpg"


def _youtube_video_id(url: str) -> Optional[str]:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    parts = [p for p in parsed.path.split("/") if p]
    if host in ("youtu.be", "www.youtu.be") and parts:
        return parts[0]
    if parsed.path == "/watch":
        return parse_qs(parsed.query).get("v", [None])[0]
    if len(parts) >= 2 and parts[0] in ("shorts", "live", "embed"):
        return parts[1]
    return None


class _MetaImageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title: Optional[str] = None
        self._in_title = False
        self.image_urls: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            key = (attr_map.get("property") or attr_map.get("name") or "").lower()
            content = attr_map.get("content", "").strip()
            if key in ("og:title", "twitter:title") and content and not self.title:
                self.title = content
            elif key in ("og:image", "og:image:secure_url", "twitter:image", "twitter:image:src") and content:
                self.image_urls.append(content)
        elif tag == "link":
            rel = attr_map.get("rel", "").lower()
            href = attr_map.get("href", "").strip()
            if "image_src" in rel and href:
                self.image_urls.append(href)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title and data.strip() and not self.title:
            self.title = data.strip()


def _extract_via_gallery_dl(url: str, platform: str) -> Optional[dict]:
    if importlib.util.find_spec("gallery_dl") is None:
        return None

    cmd = [sys.executable, "-m", "gallery_dl", "-J", "--range", f"1-{MAX_GALLERY_ITEMS}"]
    if platform == "instagram":
        ig_cookies = _resolve_optional_path(os.getenv("IG_COOKIES_PATH", ""))
        if ig_cookies and ig_cookies.exists():
            cmd.extend(["--cookies", str(ig_cookies)])
    cmd.append(url)

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=25,
        )
    except subprocess.TimeoutExpired:
        return None

    raw_stdout = proc.stdout.strip()
    if not raw_stdout:
        return None

    try:
        entries = json.loads(raw_stdout)
    except json.JSONDecodeError:
        return None

    if not isinstance(entries, list):
        return None

    images: list[dict] = []
    seen_urls: set[str] = set()
    title: Optional[str] = None
    author: Optional[str] = None
    category: Optional[str] = None
    age_limit = 0

    for item in entries:
        if not isinstance(item, list) or len(item) < 2:
            continue
        code = item[0]
        if code == -1 and isinstance(item[1], dict):
            err_msg = str(item[1].get("message", "")).lower()
            if "cloudflare" in err_msg or "403" in err_msg or "captcha" in err_msg:
                raise ImageExtractionError(
                    "This site is protected by anti-bot verification and cannot be fetched automatically.",
                    status_code=403,
                )
            continue

        meta = item[-1] if isinstance(item[-1], dict) else {}
        if meta:
            title = title or meta.get("title") or meta.get("description") or meta.get("content")
            author = author or meta.get("username") or meta.get("uploader") or (
                meta.get("author", {}).get("name") if isinstance(meta.get("author"), dict) else meta.get("author")
            )
            category = category or meta.get("category")
            if meta.get("over_18") or meta.get("nsfw") or meta.get("age_limit", 0) >= 18:
                age_limit = 18

        if code == 3 and len(item) >= 3 and isinstance(item[1], str):
            img_url = item[1].strip()
            ext = str(meta.get("extension") or _guess_ext_from_url(img_url)).lower()
            ext = "jpg" if ext == "jpeg" else ext
            if ext in VIDEO_EXTENSIONS:
                continue
            if ext not in IMAGE_EXTENSIONS:
                ext = _guess_ext_from_url(img_url)
            if img_url in seen_urls:
                continue
            try:
                validate_public_url(img_url)
            except ValueError:
                continue

            seen_urls.add(img_url)
            w = meta.get("width")
            h = meta.get("height")
            dim = f"{w}x{h} " if isinstance(w, int) and isinstance(h, int) else ""
            idx = len(images)
            images.append(
                {
                    "index": idx,
                    "url": img_url,
                    "width": w if isinstance(w, int) else None,
                    "height": h if isinstance(h, int) else None,
                    "ext": ext,
                    "label": f"Image {idx + 1} ({dim}{ext.upper()})",
                }
            )
            if len(images) >= MAX_GALLERY_ITEMS:
                break

    if not images:
        return None

    clean_title = (str(title).strip().splitlines()[0][:120] if title else None) or "Extracted Image"
    return {
        "platform": category or platform,
        "title": clean_title,
        "author": str(author) if author else None,
        "age_limit": age_limit,
        "images": images,
    }


def _extract_youtube_thumbnails(url: str) -> Optional[dict]:
    video_id = _youtube_video_id(url)
    if not video_id:
        return None

    candidates = [
        ("maxresdefault.jpg", 1280, 720, "Max Resolution (1280x720 JPG)"),
        ("sddefault.jpg", 640, 480, "Standard Definition (640x480 JPG)"),
        ("hqdefault.jpg", 480, 360, "High Quality (480x360 JPG)"),
    ]
    images: list[dict] = []
    for filename, w, h, label in candidates:
        thumb_url = f"https://i.ytimg.com/vi/{video_id}/{filename}"
        try:
            resp = _safe_http_request(thumb_url, method="HEAD", timeout=8.0)
            if resp.status_code == 200:
                idx = len(images)
                images.append(
                    {
                        "index": idx,
                        "url": thumb_url,
                        "width": w,
                        "height": h,
                        "ext": "jpg",
                        "label": label,
                    }
                )
        except Exception:
            continue

    if not images:
        return None

    title = f"YouTube Thumbnail ({video_id})"
    try:
        oembed = _safe_http_request(
            f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={video_id}&format=json",
            timeout=8.0,
            max_bytes=512 * 1024,
        )
        if oembed.status_code == 200:
            data = oembed.json()
            if data.get("title"):
                title = data["title"]
    except Exception:
        pass

    return {
        "platform": "youtube",
        "title": title,
        "author": None,
        "age_limit": 0,
        "images": images,
    }


def _format_options() -> list[dict]:
    return [
        {"id": "image_original", "label": "Original Quality"},
        {"id": "image_jpg", "label": "JPG — Universal High Quality"},
        {"id": "image_png", "label": "PNG — Lossless"},
        {"id": "image_webp", "label": "WEBP — Compact"},
    ]


def fetch_image_info(raw_url: str) -> dict:
    clean_url = validate_public_url(raw_url)
    platform = detect_platform(clean_url)

    # 1. YouTube URLs -> extract high-resolution video thumbnails cleanly
    if platform == "youtube":
        yt_res = _extract_youtube_thumbnails(clean_url)
        if yt_res:
            return {
                **yt_res,
                "normalized_url": clean_url,
                "format_options": _format_options(),
            }

    # 2. Check if URL points directly to an image resource
    try:
        resp = _safe_http_request(clean_url, timeout=12.0, max_bytes=MAX_IMAGE_BYTES)
    except ImageExtractionError:
        raise
    except Exception as exc:
        resp = None
        http_err = exc
    else:
        http_err = None

    if resp is not None:
        ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
        if ctype in EXT_BY_MIME:
            ext = EXT_BY_MIME[ctype]
            width = height = None
            try:
                with Image.open(BytesIO(resp.content)) as im:
                    width, height = im.size
            except Exception:
                pass
            dim = f"{width}x{height} " if width and height else ""
            filename = Path(urlparse(str(resp.url)).path).name or f"image.{ext}"
            return {
                "platform": "direct",
                "normalized_url": str(resp.url),
                "title": filename,
                "author": urlparse(str(resp.url)).hostname,
                "age_limit": 0,
                "images": [
                    {
                        "index": 0,
                        "url": str(resp.url),
                        "width": width,
                        "height": height,
                        "ext": ext,
                        "label": f"Direct Image ({dim}{ext.upper()})",
                    }
                ],
                "format_options": _format_options(),
            }

    # 3. Try gallery-dl for social posts, galleries, and Instagram photo carousels
    gdl_res = _extract_via_gallery_dl(clean_url, platform)
    if gdl_res:
        return {
            **gdl_res,
            "normalized_url": clean_url,
            "format_options": _format_options(),
        }

    # 4. OpenGraph / HTML meta fallback for standard web pages
    if resp is not None and resp.status_code == 200 and "html" in resp.headers.get("content-type", "").lower():
        parser = _MetaImageParser()
        parser.feed(resp.text[:500_000])
        images: list[dict] = []
        seen: set[str] = set()
        for candidate in parser.image_urls:
            abs_url = urljoin(str(resp.url), candidate)
            if abs_url in seen:
                continue
            try:
                validate_public_url(abs_url)
            except ValueError:
                continue
            seen.add(abs_url)
            ext = _guess_ext_from_url(abs_url)
            idx = len(images)
            images.append(
                {
                    "index": idx,
                    "url": abs_url,
                    "width": None,
                    "height": None,
                    "ext": ext,
                    "label": f"Page Image {idx + 1} ({ext.upper()})",
                }
            )
            if len(images) >= MAX_GALLERY_ITEMS:
                break

        if images:
            return {
                "platform": platform if platform != "generic" else "web",
                "normalized_url": str(resp.url),
                "title": parser.title or (urlparse(clean_url).hostname or "Web Image"),
                "author": urlparse(clean_url).hostname,
                "age_limit": 0,
                "images": images,
                "format_options": _format_options(),
            }

    if resp is not None and resp.status_code == 403:
        raise ImageExtractionError(
            "Access was denied by the website (HTTP 403). It may require login or anti-bot verification.",
            status_code=403,
        )
    if http_err is not None:
        raise ImageExtractionError(f"Could not connect to URL: {http_err}", status_code=422)

    raise ImageExtractionError(
        "No downloadable images were found at this URL.",
        status_code=422,
    )


def _save_image_bytes(
    raw_bytes: bytes,
    source_ext: str,
    target_ext: str,
    pil_format: Optional[str],
    dest_stem: Path,
) -> Path:
    if target_ext == "original" or pil_format is None:
        out_path = dest_stem.with_suffix(f".{source_ext}")
        out_path.write_bytes(raw_bytes)
        return out_path

    with Image.open(BytesIO(raw_bytes)) as img:
        if pil_format == "JPEG" and img.mode in ("RGBA", "LA", "P"):
            bg = Image.new("RGB", img.size, (255, 255, 255))
            rgba = img.convert("RGBA")
            bg.paste(rgba, mask=rgba.split()[-1])
            converted = bg
        elif pil_format == "JPEG" and img.mode != "RGB":
            converted = img.convert("RGB")
        else:
            converted = img

        out_path = dest_stem.with_suffix(f".{target_ext}")
        save_kwargs = {"quality": 95} if pil_format in ("JPEG", "WEBP") else {}
        converted.save(out_path, format=pil_format, **save_kwargs)
        return out_path


def _sanitize_stem(raw_title: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_title).strip("._-")
    return (cleaned or "image")[:80]


def download_images(
    raw_url: str,
    format_id: str,
    scope: Literal["single", "all"] = "single",
    image_index: int = 0,
    job_id: Optional[str] = None,
    on_progress: Optional[Callable[[str, float], None]] = None,
) -> tuple[Path, str]:
    target_ext, pil_format = parse_image_format(format_id)
    info = fetch_image_info(raw_url)
    images = info.get("images") or []
    if not images:
        raise ImageExtractionError("No downloadable images were found at this URL.", status_code=422)

    if scope == "all":
        selected = images
    else:
        if image_index < 0 or image_index >= len(images):
            raise ValueError("Selected image index is out of range.")
        selected = [images[image_index]]

    job_dir = IMAGE_DOWNLOAD_DIR / (job_id or uuid.uuid4().hex)
    job_dir.mkdir(parents=True, exist_ok=True)
    stem_base = _sanitize_stem(info.get("title") or "image")

    try:
        saved_paths: list[Path] = []
        total = len(selected)
        for idx, item in enumerate(selected):
            if on_progress:
                on_progress("downloading", round((idx / total) * 85, 1))
            resp = _safe_http_request(item["url"], timeout=20.0, max_bytes=MAX_IMAGE_BYTES)
            if resp.status_code != 200:
                raise ImageExtractionError(
                    f"Source server returned HTTP {resp.status_code} while downloading image.",
                    status_code=502,
                )
            ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
            src_ext = EXT_BY_MIME.get(ctype) or item.get("ext") or "jpg"
            suffix_idx = f"_{idx + 1}" if total > 1 else ""
            out_file = _save_image_bytes(
                resp.content,
                src_ext,
                target_ext,
                pil_format,
                job_dir / f"{stem_base}{suffix_idx}",
            )
            saved_paths.append(out_file)

        if on_progress:
            on_progress("converting", 95.0)

        if len(saved_paths) == 1 and scope == "single":
            return saved_paths[0], saved_paths[0].name

        zip_path = job_dir / f"{stem_base}_images.zip"
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for file_path in saved_paths:
                zf.write(file_path, arcname=file_path.name)
        return zip_path, zip_path.name
    except Exception:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise
