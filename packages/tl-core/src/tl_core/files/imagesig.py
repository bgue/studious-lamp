"""The image signature check of the web upload route (P2-VP2 S8; ADR-0033 decision 7).

``sniff_image`` looks at the first ``HEAD_BYTES`` of an upload and names the media type by what the
bytes are: JPEG, PNG or WebP, nothing else. The route takes the media type from here, never from
the client's header or file name. The checks are deliberately tight (a JPEG needs a marker after
the start, a PNG its first chunk header, a WebP one of its three chunk tags), so text that merely
starts with the same few bytes is not an image.
"""

from __future__ import annotations

HEAD_BYTES = 32

_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR"  # the signature and the header of chunk 1
_WEBP_TAGS = frozenset({b"VP8 ", b"VP8L", b"VP8X"})


def sniff_image(head: bytes) -> str | None:
    """``image/jpeg``, ``image/png`` or ``image/webp`` by signature, else ``None``."""
    head = head[:HEAD_BYTES]
    if head[:3] == b"\xff\xd8\xff" and len(head) >= 4 and 0xC0 <= head[3] <= 0xFE:
        return "image/jpeg"
    if head[: len(_PNG)] == _PNG and len(head) >= len(_PNG):
        return "image/png"
    if (
        len(head) >= 16
        and head[:4] == b"RIFF"
        and head[8:12] == b"WEBP"
        and head[12:16] in _WEBP_TAGS
    ):
        return "image/webp"
    return None
