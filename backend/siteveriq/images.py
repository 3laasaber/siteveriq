"""Strict image identification for uploaded organization logos.

Only PNG, JPEG and WebP are accepted, identified by their bytes (never by file name or the client's
content type). SVG is refused because it can carry scripts. Dimensions are read from the header without
decoding the image, and both bytes and pixels are bounded.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

MAX_BYTES = 256 * 1024
MIN_SIDE, MAX_SIDE = 16, 2048


class ImageError(ValueError):
    pass


@dataclass(frozen=True)
class ImageInfo:
    kind: str  # png | jpeg | webp
    width: int
    height: int

    @property
    def content_type(self) -> str:
        return {"png": "image/png", "jpeg": "image/jpeg", "webp": "image/webp"}[self.kind]


def _png(data: bytes) -> tuple[int, int]:
    if len(data) < 24 or data[12:16] != b"IHDR":
        raise ImageError("The PNG file is damaged.")
    return struct.unpack(">II", data[16:24])


def _jpeg(data: bytes) -> tuple[int, int]:
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            raise ImageError("The JPEG file is damaged.")
        marker = data[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        length = struct.unpack(">H", data[i + 2:i + 4])[0]
        if length < 2:
            raise ImageError("The JPEG file is damaged.")
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return w, h
        i += 2 + length
    raise ImageError("The JPEG file has no size information.")


def _webp(data: bytes) -> tuple[int, int]:
    chunk = data[12:16]
    if chunk == b"VP8X" and len(data) >= 30:
        w = 1 + int.from_bytes(data[24:27], "little")
        h = 1 + int.from_bytes(data[27:30], "little")
        return w, h
    if chunk == b"VP8 " and len(data) >= 30 and data[23:26] == b"\x9d\x01\x2a":
        w, h = struct.unpack("<HH", data[26:30])
        return w & 0x3FFF, h & 0x3FFF
    if chunk == b"VP8L" and len(data) >= 25 and data[20] == 0x2F:
        bits = int.from_bytes(data[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    raise ImageError("The WebP file is damaged.")


def identify(data: bytes) -> ImageInfo:
    if not data:
        raise ImageError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise ImageError(f"The logo must be at most {MAX_BYTES // 1024} KB.")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        kind, (w, h) = "png", _png(data)
    elif data.startswith(b"\xff\xd8\xff"):
        kind, (w, h) = "jpeg", _jpeg(data)
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        kind, (w, h) = "webp", _webp(data)
    else:
        raise ImageError("Use a PNG, JPEG or WebP image. SVG and other formats are not accepted.")
    if not (MIN_SIDE <= w <= MAX_SIDE and MIN_SIDE <= h <= MAX_SIDE):
        raise ImageError(f"The logo must be between {MIN_SIDE} and {MAX_SIDE} pixels on each side.")
    return ImageInfo(kind, w, h)
