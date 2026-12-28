"""Small pictures. The WebP files come from a real encoder."""

import base64

LOSSY = base64.b64decode(
    "UklGRjQAAABXRUJQVlA4ICgAAACQAQCdASoQAAkAA4BaJaACdLoAA5gA/uveLrvFpRr/5Z/5/fF3uYAA"
)
LOSSLESS = base64.b64decode("UklGRh4AAABXRUJQVlA4TBEAAAAvDwACAAdQjyLXo/+BiOh/AAA=")
ALPHA = base64.b64decode(
    "UklGRlgAAABXRUJQVlA4WAoAAAAQAAAADwAACAAAQUxQSAoAAAABB1CtiAhERP8DVlA4ICgAAACQAQCdASoQAAkA"
    "A4BaJaACdLoAA5gA/uveLrvFpRr/5Z/5/fF3uYAA"
)
# The same picture with the name of a camera in EXIF.
CAMERA = base64.b64decode(
    "UklGRmgAAABXRUJQVlA4WAoAAAAIAAAADwAACAAAVlA4ICgAAACQAQCdASoQAAkAA4BaJaACdLoAA5gA/uveLrvF"
    "pRr/5Z/5/fF3uYAARVhJRhoAAABNTQAqAAAACAABAQ8AAgAAAARDYW0AAAAAAAA="
)
# 600 pixels wide.
WIDE = base64.b64decode(
    "UklGRkYAAABXRUJQVlA4IDoAAADQBACdASpYAgkAPu12uFYppyUjoOgBMB2JaQAAC0g85l7jT3k306dOnTp06dN8"
    "AAD+8USAAAAAAAAA"
)


def segment(marker: int, content: bytes) -> bytes:
    """Build a part of a JPEG file."""
    return bytes((0xFF, marker)) + (len(content) + 2).to_bytes(2) + content


def jpeg(*extra: bytes, width: int = 16, after: bytes = b"") -> bytes:
    """Build the frame of a JPEG file. No test decodes the picture."""
    size = (9).to_bytes(2) + width.to_bytes(2)
    parts = (
        segment(0xE0, b"JFIF\0\1\1\0\0\1\0\1\0\0"),
        *extra,
        segment(0xC0, b"\x08" + size + b"\x01\x01\x11\0"),
        segment(0xDA, b"\x01\x01\0\0\x3f\0"),
    )
    return b"\xff\xd8" + b"".join(parts) + b"\x12\x34\xff\xd9" + after


def scans(between: bytes = b"") -> bytes:
    """Build a progressive JPEG file: two scans, with something between them."""
    scan = segment(0xDA, b"\x01\x01\0\0\x3f\0") + b"\x12\xff\0\x34\xff\xd0\x56"
    return jpeg()[:-2] + between + scan + b"\xff\xd9"
