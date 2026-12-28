"""Check a photo without a decoder: a small still WebP or JPEG without any metadata.

Safari cannot write WebP, so its photos are JPEG files.
"""

import re
from collections.abc import Iterator

from skadi.errors import ApiError
from skadi.signing import unb64

MAX_BYTES = 100_000
MAX_SIDE = 512

# The browser re-encodes the photo, so a file with anything else was not made by the app. EXIF and
# XMP can hold the place and the camera, and ANIM and ANMF an animation.
_ALLOWED = {b"VP8 ", b"VP8L", b"VP8X", b"ALPH"}
# JFIF, the tables, the restart interval, the frame, and the scans. No comment, no other APP part.
_SCAN = 0xDA
_SEGMENTS = {0xE0, 0xDB, 0xC4, 0xDD, 0xC0, 0xC2, _SCAN}
_FRAMES = {0xC0, 0xC2}
# The next segment after the data of a scan. FF00 is data, and FFD0 to FFD7 are restart marks.
_MARKER = re.compile(rb"\xff[^\x00\xd0-\xd7]", re.DOTALL)
_END = b"\xff\xd9"
_JPEG = b"\xff\xd8"


def read_photo(text: str) -> bytes:
    """Decode a photo, and refuse a text that is not a file."""
    try:
        raw = unb64(text)
    except ValueError as error:
        raise _refused() from error
    check_photo(raw)
    return raw


def check_photo(raw: bytes) -> None:
    """Refuse a file that is not a small still picture without metadata."""
    if len(raw) > MAX_BYTES:
        raise ApiError(413, "too_large", "A fotografia é demasiado grande.")
    try:
        width, height = _jpeg_size(raw) if raw[:2] == _JPEG else _webp_size(raw)
    except (ValueError, LookupError) as error:
        raise _refused() from error
    if not (0 < width <= MAX_SIDE and 0 < height <= MAX_SIDE):
        raise _refused()


def media_type(raw: bytes) -> str:
    """Return the media type of a checked photo."""
    return "image/jpeg" if raw[:2] == _JPEG else "image/webp"


def _after(raw: bytes, marker: int, end: int) -> int:
    """Return where the next segment starts. The picture itself follows the segment of a scan."""
    if marker != _SCAN:
        return end
    following = _MARKER.search(raw, end)
    return following.start() if following else len(raw)


def _jpeg_size(raw: bytes) -> tuple[int, int]:
    """Read every segment up to the end, and return the width and the height."""
    at, found = 2, (0, 0)
    while raw[at : at + 2] != _END:
        marker, size = raw[at + 1], int.from_bytes(raw[at + 2 : at + 4])
        if raw[at] != 0xFF or marker not in _SEGMENTS or size < 2:
            raise ValueError("a segment that the app does not write")
        if marker in _FRAMES:
            found = int.from_bytes(raw[at + 7 : at + 9]), int.from_bytes(raw[at + 5 : at + 7])
        at = _after(raw, marker, at + 2 + size)
    # Nothing may hide after the end of the picture.
    if at != len(raw) - 2:
        raise ValueError("the picture does not end the file")
    return found


def _webp_size(raw: bytes) -> tuple[int, int]:
    """Read every chunk, and return the width and the height."""
    chunks = dict(_chunks(raw))
    if not chunks.keys() <= _ALLOWED:
        raise ValueError("a chunk that the app does not write")
    return _size(chunks)


def _refused() -> ApiError:
    """Build the reply for another kind of file."""
    return ApiError(422, "invalid_photo", "Esta fotografia não é válida.")


def _chunks(raw: bytes) -> Iterator[tuple[bytes, bytes]]:
    """Yield the name and the content of every chunk, and refuse anything between or after them."""
    if raw[:4] != b"RIFF" or raw[8:12] != b"WEBP" or _number(raw[4:8]) != len(raw) - 8:
        raise ValueError("not a WebP file")
    at = 12
    while at < len(raw):
        size = _number(raw[at + 4 : at + 8])
        content = raw[at + 8 : at + 8 + size]
        if len(content) != size:
            raise ValueError("a chunk is cut")
        yield raw[at : at + 4], content
        at += 8 + size + size % 2


def _number(raw: bytes) -> int:
    """Read a little-endian number of three or four bytes."""
    if len(raw) < 3:
        raise ValueError("a number is cut")
    return int.from_bytes(raw, "little")


def _size(chunks: dict[bytes, bytes]) -> tuple[int, int]:
    """Read the width and the height from the picture itself."""
    if b"VP8L" in chunks:
        head = chunks[b"VP8L"][:5]
        if head[:1] != b"\x2f" or len(head) < 5:
            raise ValueError("not a lossless picture")
        bits = _number(head[1:])
        return (bits & 0x3FFF) + 1, (bits >> 14 & 0x3FFF) + 1
    lossy = chunks[b"VP8 "]
    if lossy[3:6] != b"\x9d\x01\x2a" or len(lossy) < 10:
        raise ValueError("not a lossy picture")
    width, height = _number(lossy[6:8] + b"\0"), _number(lossy[8:10] + b"\0")
    return width & 0x3FFF, height & 0x3FFF
