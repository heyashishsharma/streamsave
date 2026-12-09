"""yt-dlp plugin fixing XHamster stream deciphering (aligned with upstream yt-dlp PR #18213)."""

from __future__ import annotations

import re

from yt_dlp.extractor.xhamster import XHamsterIE as _BaseXHamsterIE
from yt_dlp.utils import ExtractorError, decode_base_n, determine_ext, try_get, url_or_none

_M32 = 0xFFFFFFFF


def _math_imul(a: int, b: int) -> int:
    return (a * b) & _M32


def _rotate_l(x: int, n: int) -> int:
    n %= 32
    return ((x << n) | (x >> (32 - n))) & _M32


class _V2ByteGenerator:
    """PRNG stream generator for xHamster custom base64 stream tokens."""

    def __init__(self, algo_id: int, seed: int) -> None:
        algo = getattr(self, f"_algo{algo_id}", None)
        if algo is None:
            raise ExtractorError(f'Unknown algorithm ID "{algo_id}"')
        self._algorithm = algo
        self._s = seed & _M32

    def _algo0(self, s: int) -> int:
        s = self._s = (s + 0x8164D35D) & _M32
        e = _math_imul(s ^ (s >> 15), 0x37C82373)
        e = _math_imul(e ^ (e >> 13), 0x0A4955D1)
        return e ^ (e >> 16)

    def _algo1(self, s: int) -> int:
        s = self._s = (_math_imul(s, 0xC2569A5D) + 0x0299B133) & _M32
        return (s ^ (s >> 17)) >> (((s >> 28) + 8) % 32)

    def _algo2(self, s: int) -> int:
        s = self._s = (s + 0x697D0BB7) & _M32
        e = (s ^ (s << 7)) & _M32
        return _math_imul(e ^ (e >> 11), 0xFB43A483) >> 19

    def _algo3(self, s: int) -> int:
        s = self._s = (s + 0xE5939839) & _M32
        e = ((_rotate_l(s, 11) ^ s) + 0x2965C351) & _M32
        return _math_imul(e ^ (e >> 12), 0x0228CE65) >> 21

    def _algo4(self, s: int) -> int:
        s = self._s = (_math_imul(s, 0xAADAD1E9) + 0xEC5E86A1) & _M32
        return _rotate_l(s ^ (s >> 13), 32 - (s >> 27))

    def _algo5(self, s: int) -> int:
        s = self._s = (s + 0xA645B893) & _M32
        e = _math_imul(s, 0x6A077C9D)
        e = _math_imul(e ^ (e >> 16), 0xD6EA4269)
        return ((e ^ (e >> 12)) + (s >> 7)) >> 8

    def __next__(self) -> int:
        return self._algorithm(self._s) & 0xFF


class XHamsterIE(_BaseXHamsterIE):
    """Overrides built-in XHamsterIE to decode both legacy hex and custom base64 tokens."""

    _TABLE = "mK5kEwoGMevnTQcqLdYz-jt394J6xy_10hSIPAROBW8lCUrZiHVDp2gNufsbX7aF"
    _KEY = 1237489019
    _ORDER = [4, 5, 1, 0, 2, 3]

    def _decipher_v2_token(self, token: str, format_id: str) -> str | None:
        if not token or any(ch not in self._TABLE for ch in token):
            return None
        try:
            byte_data = b"".join(
                decode_base_n(
                    group.ljust(4, self._TABLE[0]),
                    64,
                    self._TABLE,
                ).to_bytes(3, "big")[: len(group) - 1]
                for group in (token[i : i + 4] for i in range(0, len(token), 4))
                if len(group) > 1
            )
            if len(byte_data) <= 4:
                return None

            seed = int.from_bytes(byte_data[-4:], byteorder="little") ^ self._KEY
            algo_id = self._ORDER[(_math_imul(seed, 0xE8980BA3) >> 16) % 6]
            gen = _V2ByteGenerator(algo_id, seed + self._KEY)
            output = bytes(b ^ next(gen) for b in byte_data[:-4])[:-1]
            return url_or_none(output.decode("utf-8", "ignore"))
        except Exception as exc:
            self.write_debug(f'V2 decipher skipped for "{format_id}": {exc}')
            return None

    def _decipher_format_url(self, format_url, format_id):
        if not isinstance(format_url, str) or not format_url:
            return None

        # 1. Try current custom base64 token format first
        if not format_url.startswith(("http://", "https://")) and not re.fullmatch(
            self._VALID_HEX_RE, format_url
        ):
            decoded = self._decipher_v2_token(format_url, format_id)
            if decoded:
                return decoded

        # 2. Fall back to built-in hex / path-segment deciphering
        return super()._decipher_format_url(format_url, format_id)

    def _real_extract(self, url):
        # Ensure nested xplayerSettings.sources.hls.{codec}.url formats are also parsed
        # even if standard HTTP formats fail validation.
        info = None
        try:
            info = super()._real_extract(url)
        except ExtractorError:
            info = None

        if info and info.get("formats"):
            return info

        mobj = self._match_valid_url(url)
        video_id = mobj.group("id") or mobj.group("id_2")
        display_id = mobj.group("display_id") or mobj.group("display_id_2")
        desktop_url = re.sub(r"^(https?://(?:.+?\.)?)m\.", r"\1", url)
        webpage, urlh = self._download_webpage_handle(
            desktop_url, video_id, impersonate=True
        )
        initials = self._parse_json(
            self._search_regex(
                (
                    r"window\.initials\s*=\s*({.+?})\s*;\s*</script>",
                    r"window\.initials\s*=\s*({.+?})\s*;",
                ),
                webpage,
                "initials",
                default="{}",
            ),
            video_id,
            fatal=False,
        )
        if not initials:
            return super()._real_extract(url)

        video = initials.get("videoModel") or {}
        hls_sources = try_get(
            initials, lambda x: x["xplayerSettings"]["sources"]["hls"], dict
        ) or {}
        formats = []
        seen = set()
        for codec, entry in hls_sources.items():
            candidates = (
                [entry]
                if isinstance(entry, str)
                else [entry.get("url"), entry.get("fallback")]
                if isinstance(entry, dict)
                else []
            )
            for token in candidates:
                if not token:
                    continue
                hls_url = self._decipher_format_url(token, f"hls-{codec}")
                if not hls_url or hls_url in seen:
                    continue
                seen.add(hls_url)
                if determine_ext(hls_url, "m3u8") == "m3u8" or ".m3u8" in hls_url:
                    formats.extend(
                        self._extract_m3u8_formats(
                            hls_url,
                            video_id,
                            "mp4",
                            entry_protocol="m3u8_native",
                            m3u8_id=f"hls-{codec}",
                            fatal=False,
                        )
                    )
                else:
                    formats.append(
                        {
                            "format_id": f"hls-{codec}",
                            "url": hls_url,
                            "ext": determine_ext(hls_url, "mp4"),
                            "http_headers": {"Referer": urlh.url},
                        }
                    )

        if not formats:
            return super()._real_extract(url)

        age_limit = self._rta_search(webpage)
        uploader_url = url_or_none(try_get(video, lambda x: x["author"]["pageURL"]))
        return {
            "id": video_id,
            "display_id": display_id,
            "title": video.get("title") or display_id or video_id,
            "description": video.get("description"),
            "uploader": try_get(video, lambda x: x["author"]["name"], str),
            "uploader_url": uploader_url,
            "thumbnail": video.get("thumbURL"),
            "duration": video.get("duration"),
            "age_limit": age_limit if age_limit is not None else 18,
            "formats": self._fixup_formats(formats),
            "_format_sort_fields": ("res", "proto:m3u8", "tbr"),
        }


__all__ = ["XHamsterIE"]
