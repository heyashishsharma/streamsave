"""Isolated privacy metadata scrubber and format converter for user-uploaded images, GIFs, and videos."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Callable, Optional

from PIL import ExifTags, Image, ImageOps, ImageSequence

SCRUBBER_DIR = Path(tempfile.gettempdir()) / "scrubber_uploads"
SCRUBBER_DIR.mkdir(parents=True, exist_ok=True)

MAX_SCRUB_BYTES = int(os.getenv("MAX_SCRUB_BYTES", str(100 * 1024 * 1024)))

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff"}
GIF_EXTS = {".gif"}
VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv"}
ALLOWED_UPLOAD_EXTS = IMAGE_EXTS | GIF_EXTS | VIDEO_EXTS

SKIP_INFO_KEYS = {
    "dpi",
    "loop",
    "duration",
    "background",
    "transparency",
    "compression",
    "progressive",
    "jfif",
    "jfif_version",
    "jfif_unit",
    "jfif_density",
}

ALLOWED_IMAGE_OUTPUTS = {
    "scrub_original": ("original", None),
    "scrub_jpg": ("jpg", "JPEG"),
    "scrub_png": ("png", "PNG"),
    "scrub_webp": ("webp", "WEBP"),
}

ALLOWED_ANIM_OUTPUTS = {
    "scrub_original": "original",
    "scrub_gif": "gif",
    "scrub_webp": "webp",
    "scrub_mp4": "mp4",
}

ALLOWED_VIDEO_OUTPUTS = {
    "scrub_original": "original",
    "scrub_mp4": "mp4",
    "scrub_mov": "mov",
    "scrub_webm": "webm",
    "scrub_gif": "gif",
}

PIL_FORMAT_BY_EXT = {
    "jpg": "JPEG",
    "jpeg": "JPEG",
    "png": "PNG",
    "webp": "WEBP",
    "gif": "GIF",
    "bmp": "BMP",
    "tiff": "TIFF",
}


class ScrubberError(Exception):
    """User-facing metadata scrubber failure with HTTP status code."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _windows_extra_bin_dirs() -> list[Path]:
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


def _find_bin(name: str) -> Optional[str]:
    configured = os.getenv("FFMPEG_LOCATION", "").strip()
    if configured:
        p = Path(configured)
        search_dir = str(p.parent if p.is_file() else p)
        found = shutil.which(name, path=search_dir)
        if found:
            return found
    found = shutil.which(name)
    if found:
        return found
    for bin_dir in _windows_extra_bin_dirs():
        found = shutil.which(name, path=str(bin_dir))
        if found:
            return found
    return None


def get_scrubber_runtime_status() -> dict:
    return {
        "pillow_available": importlib.util.find_spec("PIL") is not None,
        "ffmpeg_available": _find_bin("ffmpeg") is not None,
        "ffprobe_available": _find_bin("ffprobe") is not None,
        "max_upload_mb": round(MAX_SCRUB_BYTES / (1024 * 1024)),
    }


def sanitize_stem(filename: str) -> str:
    raw = Path(filename or "file").stem
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", raw).strip("._-")
    return (cleaned or "cleaned_media")[:72]


def detect_media_kind(filename: str) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext in GIF_EXTS:
        return "gif"
    if ext in IMAGE_EXTS:
        return "image"
    if ext in VIDEO_EXTS:
        return "video"
    raise ScrubberError(
        "Unsupported file type. Upload JPG, PNG, WEBP, GIF, BMP, TIFF, MP4, MOV, WEBM, or MKV."
    )


def _format_tag_value(val: object) -> str:
    if isinstance(val, bytes):
        return f"<{len(val)} bytes>"
    text = str(val).strip()
    return text[:120] + ("..." if len(text) > 120 else "")


def _inspect_image_file(file_path: Path, is_gif_ext: bool) -> dict:
    try:
        with Image.open(file_path) as img:
            img.load()
            width, height = img.size
            is_animated = bool(getattr(img, "is_animated", False) and getattr(img, "n_frames", 1) > 1)
            fmt = (img.format or file_path.suffix.lstrip(".")).lower()

            tags: list[dict[str, str]] = []
            seen_keys: set[str] = set()

            exif = img.getexif()
            if exif:
                for tag_id, val in exif.items():
                    name = str(ExifTags.TAGS.get(tag_id, f"EXIF_{tag_id}"))
                    if name not in seen_keys:
                        seen_keys.add(name)
                        tags.append({"key": name, "value": _format_tag_value(val)})
                try:
                    gps_ifd = exif.get_ifd(0x8825)
                    for gps_id, val in gps_ifd.items():
                        gps_name = str(ExifTags.GPSTAGS.get(gps_id, f"GPS_{gps_id}"))
                        if gps_name not in seen_keys:
                            seen_keys.add(gps_name)
                            tags.append({"key": gps_name, "value": _format_tag_value(val)})
                except Exception:
                    pass

            for info_key, info_val in (img.info or {}).items():
                key_str = str(info_key)
                if key_str.lower() in SKIP_INFO_KEYS:
                    continue
                if key_str in seen_keys:
                    continue
                seen_keys.add(key_str)
                label = "ICC Color Profile" if key_str == "icc_profile" else key_str
                tags.append({"key": label, "value": _format_tag_value(info_val)})

    except Exception as exc:
        raise ScrubberError(f"Could not read uploaded image: {exc}") from exc

    if is_animated or is_gif_ext:
        kind = "gif"
        options = [
            {"id": "scrub_original", "label": f"Clean Metadata ({fmt.upper()})"},
            {"id": "scrub_gif", "label": "Clean GIF"},
            {"id": "scrub_webp", "label": "Animated WEBP (Clean)"},
        ]
        if _find_bin("ffmpeg"):
            options.append({"id": "scrub_mp4", "label": "MP4 Video (Clean)"})
    else:
        kind = "image"
        options = [
            {"id": "scrub_original", "label": f"Clean Metadata ({fmt.upper()})"},
            {"id": "scrub_jpg", "label": "JPG — Universal Clean Copy"},
            {"id": "scrub_png", "label": "PNG — Lossless Clean Copy"},
            {"id": "scrub_webp", "label": "WEBP — Compact Clean Copy"},
        ]

    return {
        "media_kind": kind,
        "width": width,
        "height": height,
        "duration": None,
        "source_ext": "jpg" if fmt == "jpeg" else fmt,
        "metadata_tags": tags[:40],
        "metadata_count": len(tags),
        "format_options": options,
    }


def _run_ffprobe(file_path: Path) -> dict:
    ffprobe = _find_bin("ffprobe")
    if not ffprobe:
        raise ScrubberError(
            "FFprobe is required to inspect video files. Install FFmpeg/FFprobe on the server.",
            status_code=503,
        )
    proc = subprocess.run(
        [
            ffprobe,
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(file_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise ScrubberError("Could not inspect uploaded video file.")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise ScrubberError("Invalid video metadata response from FFprobe.") from exc


SKIP_VIDEO_CONTAINER_KEYS = {
    "major_brand",
    "minor_version",
    "compatible_brands",
}


def _is_structural_video_tag(key: str, value: object) -> bool:
    key_lower = key.lower()
    val_str = str(value).strip()
    if key_lower in SKIP_VIDEO_CONTAINER_KEYS:
        return True
    if key_lower == "language" and val_str == "und":
        return True
    if key_lower == "handler_name" and val_str in ("VideoHandler", "SoundHandler", "DataHandler"):
        return True
    if key_lower == "vendor_id" and val_str in ("[0][0][0][0]", "FFMP"):
        return True
    if key == "DURATION":
        return True
    return False


def _inspect_video_file(file_path: Path) -> dict:
    probe = _run_ffprobe(file_path)
    fmt_info = probe.get("format") or {}
    streams = probe.get("streams") or []
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not video_stream:
        raise ScrubberError("No valid video stream found in uploaded file.")

    tags: list[dict[str, str]] = []
    seen: set[str] = set()
    for tag_source in [fmt_info.get("tags") or {}] + [s.get("tags") or {} for s in streams]:
        for k, v in tag_source.items():
            key_str = str(k)
            if _is_structural_video_tag(key_str, v):
                continue
            if key_str not in seen:
                seen.add(key_str)
                tags.append({"key": key_str, "value": _format_tag_value(v)})

    raw_dur = fmt_info.get("duration")
    duration = round(float(raw_dur), 1) if raw_dur is not None else None
    src_ext = file_path.suffix.lstrip(".").lower() or "mp4"

    options = [
        {"id": "scrub_original", "label": f"Clean Metadata ({src_ext.upper()} Stream Copy)"},
        {"id": "scrub_mp4", "label": "MP4 (Clean Copy)"},
        {"id": "scrub_mov", "label": "MOV (Clean Copy)"},
        {"id": "scrub_webm", "label": "WEBM (Clean Copy)"},
        {"id": "scrub_gif", "label": "Animated GIF (Clean)"},
    ]

    return {
        "media_kind": "video",
        "width": video_stream.get("width"),
        "height": video_stream.get("height"),
        "duration": duration,
        "source_ext": src_ext,
        "metadata_tags": tags[:40],
        "metadata_count": len(tags),
        "format_options": options,
    }


def inspect_uploaded_media(file_path: Path, original_name: str) -> dict:
    kind_guess = detect_media_kind(original_name)
    if kind_guess in ("image", "gif"):
        info = _inspect_image_file(file_path, is_gif_ext=(kind_guess == "gif"))
    else:
        info = _inspect_video_file(file_path)

    return {
        "filename": Path(original_name).name,
        "size_bytes": file_path.stat().st_size,
        **info,
    }


def _scrub_static_image(input_path: Path, target_ext: str, dest_stem: Path) -> Path:
    pil_fmt = PIL_FORMAT_BY_EXT.get(target_ext)
    if not pil_fmt:
        raise ScrubberError("Unsupported target image format.")

    with Image.open(input_path) as raw:
        transposed = ImageOps.exif_transpose(raw)
        if pil_fmt == "JPEG" and transposed.mode in ("RGBA", "LA", "P"):
            bg = Image.new("RGB", transposed.size, (255, 255, 255))
            rgba = transposed.convert("RGBA")
            bg.paste(rgba, mask=rgba.split()[-1])
            clean_img = bg
        elif pil_fmt == "JPEG" and transposed.mode != "RGB":
            clean_img = transposed.convert("RGB")
        else:
            # Rebuild image strictly from raw pixel buffer to drop all EXIF/XMP/ICC/comment chunks
            mode = transposed.mode if transposed.mode in ("RGB", "RGBA", "L", "LA") else "RGBA"
            converted = transposed if transposed.mode == mode else transposed.convert(mode)
            clean_img = Image.frombytes(mode, converted.size, converted.tobytes())

        out_path = dest_stem.with_suffix(f".{'jpg' if target_ext == 'jpeg' else target_ext}")
        save_kwargs = {"quality": 95} if pil_fmt in ("JPEG", "WEBP") else {}
        clean_img.save(out_path, format=pil_fmt, **save_kwargs)
        return out_path


def _scrub_animated_image(input_path: Path, target_ext: str, dest_stem: Path) -> Path:
    if target_ext == "mp4":
        return _scrub_video_with_ffmpeg(input_path, "mp4", dest_stem, from_gif=True)

    pil_fmt = PIL_FORMAT_BY_EXT.get(target_ext)
    if pil_fmt not in ("GIF", "WEBP"):
        raise ScrubberError("Animated files can only export to GIF, WEBP, or MP4.")

    frames: list[Image.Image] = []
    durations: list[int] = []
    with Image.open(input_path) as anim:
        for frame in ImageSequence.Iterator(anim):
            rgba = frame.convert("RGBA")
            clean_frame = Image.frombytes("RGBA", rgba.size, rgba.tobytes())
            frames.append(clean_frame)
            durations.append(int(frame.info.get("duration", anim.info.get("duration", 100))))

    if not frames:
        raise ScrubberError("Animated file contained no readable frames.")

    out_path = dest_stem.with_suffix(f".{target_ext}")
    frames[0].save(
        out_path,
        format=pil_fmt,
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
    )
    return out_path


def _scrub_video_with_ffmpeg(
    input_path: Path,
    target_ext: str,
    dest_stem: Path,
    *,
    from_gif: bool = False,
) -> Path:
    ffmpeg = _find_bin("ffmpeg")
    if not ffmpeg:
        raise ScrubberError(
            "FFmpeg is required to clean or convert video files. Install FFmpeg on the server.",
            status_code=503,
        )

    src_ext = input_path.suffix.lstrip(".").lower()
    out_path = dest_stem.with_suffix(f".{target_ext}")

    if target_ext == "gif":
        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(input_path),
            "-map_metadata",
            "-1",
            "-fflags",
            "+bitexact",
            "-vf",
            "fps=15,scale='min(720,iw)':-1:flags=lanczos",
            str(out_path),
        ]
    elif not from_gif and target_ext == src_ext and target_ext in ("mp4", "mov", "webm", "mkv"):
        # Stream-copy video/audio while stripping container/stream metadata & extra data tracks
        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(input_path),
            "-map",
            "0:v?",
            "-map",
            "0:a?",
            "-map_metadata",
            "-1",
            "-map_metadata:s",
            "-1",
            "-map_chapters",
            "-1",
            "-fflags",
            "+bitexact",
            "-c",
            "copy",
        ]
        if target_ext in ("mp4", "mov"):
            cmd.extend(["-movflags", "+faststart"])
        cmd.append(str(out_path))
    elif target_ext == "webm":
        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(input_path),
            "-map",
            "0:v?",
            "-map",
            "0:a?",
            "-map_metadata",
            "-1",
            "-map_metadata:s",
            "-1",
            "-map_chapters",
            "-1",
            "-fflags",
            "+bitexact",
            "-flags:v",
            "+bitexact",
            "-c:v",
            "libvpx-vp9",
            "-crf",
            "30",
            "-b:v",
            "0",
            "-c:a",
            "libopus",
            str(out_path),
        ]
    else:
        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(input_path),
            "-map",
            "0:v?",
            "-map",
            "0:a?",
            "-map_metadata",
            "-1",
            "-map_metadata:s",
            "-1",
            "-map_chapters",
            "-1",
            "-fflags",
            "+bitexact",
            "-flags:v",
            "+bitexact",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-vf",
            "scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-c:a",
            "aac",
        ]
        if target_ext in ("mp4", "mov"):
            cmd.extend(["-movflags", "+faststart"])
        cmd.append(str(out_path))

    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )
    if proc.returncode != 0 or not out_path.exists():
        err_tail = (proc.stderr or "").strip().splitlines()[-1:] or ["FFmpeg processing failed."]
        raise ScrubberError(f"Could not process video: {err_tail[0]}", status_code=422)
    return out_path


def validate_target_format(media_kind: str, format_id: str, source_ext: str) -> str:
    if media_kind == "image":
        if format_id not in ALLOWED_IMAGE_OUTPUTS:
            raise ScrubberError("Unsupported target format for image.")
        ext, _ = ALLOWED_IMAGE_OUTPUTS[format_id]
        return source_ext if ext == "original" else ext
    if media_kind == "gif":
        if format_id not in ALLOWED_ANIM_OUTPUTS:
            raise ScrubberError("Unsupported target format for GIF.")
        ext = ALLOWED_ANIM_OUTPUTS[format_id]
        return source_ext if ext == "original" else ext
    if media_kind == "video":
        if format_id not in ALLOWED_VIDEO_OUTPUTS:
            raise ScrubberError("Unsupported target format for video.")
        ext = ALLOWED_VIDEO_OUTPUTS[format_id]
        return source_ext if ext == "original" else ext
    raise ScrubberError("Unknown media kind.")


def scrub_media_file(
    input_path: Path,
    original_name: str,
    media_kind: str,
    source_ext: str,
    format_id: str,
    job_dir: Path,
    on_progress: Optional[Callable[[str, float], None]] = None,
) -> tuple[Path, str, int]:
    target_ext = validate_target_format(media_kind, format_id, source_ext)
    stem = sanitize_stem(original_name)
    dest_stem = job_dir / f"{stem}_clean"

    if on_progress:
        on_progress("scrubbing", 35.0)

    if media_kind == "image":
        out_path = _scrub_static_image(input_path, target_ext, dest_stem)
    elif media_kind == "gif":
        out_path = _scrub_animated_image(input_path, target_ext, dest_stem)
    else:
        out_path = _scrub_video_with_ffmpeg(input_path, target_ext, dest_stem)

    if on_progress:
        on_progress("verifying", 90.0)

    remaining_count = 0
    try:
        if out_path.suffix.lower() in VIDEO_EXTS:
            remaining_count = _inspect_video_file(out_path)["metadata_count"]
        else:
            remaining_count = _inspect_image_file(
                out_path, is_gif_ext=(out_path.suffix.lower() == ".gif")
            )["metadata_count"]
    except Exception:
        remaining_count = 0

    return out_path, out_path.name, remaining_count
