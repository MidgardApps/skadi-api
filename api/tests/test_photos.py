"""Which files a team accepts as a photo."""

import pytest

from photos import ALPHA, CAMERA, LOSSLESS, LOSSY, WIDE, jpeg, scans, segment
from skadi.errors import ApiError
from skadi.teams.photo import MAX_BYTES, check_photo, media_type


@pytest.mark.parametrize(
    "raw", [LOSSY, LOSSLESS, ALPHA, jpeg(), jpeg(width=512), scans(), scans(segment(0xC4, b"\0"))]
)
def test_a_small_still_picture_is_fine(raw: bytes) -> None:
    """In each form that a browser writes."""
    check_photo(raw)


@pytest.mark.parametrize(
    "raw",
    [
        CAMERA,
        WIDE,
        LOSSY + b"more",
        LOSSY[:-4],
        LOSSY.replace(b"\x9d\x01\x2a", b"\0\0\0"),
        LOSSLESS.replace(b"\x2f\x0f", b"\0\x0f"),
        LOSSY.replace(b"VP8 ", b"ANIM"),
        b"",
        b"RIFF",
        b"\x89PNG\r\n\x1a\n",
        b"<svg xmlns='http://www.w3.org/2000/svg'/>",
        jpeg(segment(0xE1, b"Exif\0\0")),
        jpeg(segment(0xFE, b"a comment")),
        jpeg(width=513),
        jpeg(width=0),
        jpeg(after=b"hidden\xff\xd9"),
        scans(segment(0xE1, b"Exif\0\0")),
        scans(segment(0xFE, b"a comment")),
        scans()[:-2],
        scans(b"\xff\xc4\xff\xff"),
        jpeg()[:-2],
        jpeg()[:9],
        b"\xff\xd8\xff\xdb\0\0",
        b"\xff\xd8\0\xdb\0\2",
    ],
)
def test_anything_else_is_refused(raw: bytes) -> None:
    """Metadata, a wide picture, a hidden tail, a cut file, or another format."""
    with pytest.raises(ApiError) as refused:
        check_photo(raw)
    assert (refused.value.status, refused.value.code) == (422, "invalid_photo")


def test_a_large_file_is_refused_first() -> None:
    """Before anything reads it. The largest allowed file is read."""
    for size, status in ((MAX_BYTES + 1, 413), (MAX_BYTES, 422)):
        with pytest.raises(ApiError) as refused:
            check_photo(bytes(size))
        assert refused.value.status == status


def test_the_media_type_follows_the_file() -> None:
    """The row does not store it."""
    assert (media_type(LOSSY), media_type(jpeg())) == ("image/webp", "image/jpeg")
