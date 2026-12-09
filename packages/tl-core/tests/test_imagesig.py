"""Provided test, P2-VP2 S8: the image signature check (JPEG, PNG and WebP; nothing else)."""

from __future__ import annotations

import pytest
from tl_core.files.imagesig import HEAD_BYTES, sniff_image

JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01"
PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"


def riff(tag: bytes) -> bytes:
    return b"RIFF\x24\x00\x00\x00" + tag


ACCEPT = [
    (JPEG, "image/jpeg"),
    (b"\xff\xd8\xff\xe1\x12\x34Exif\x00\x00", "image/jpeg"),
    (b"\xff\xd8\xff\xdb\x00\x43\x00", "image/jpeg"),
    (PNG, "image/png"),
    (PNG + b"\x00" * 40, "image/png"),
    (riff(b"WEBPVP8 "), "image/webp"),
    (riff(b"WEBPVP8L"), "image/webp"),
    (riff(b"WEBPVP8X"), "image/webp"),
]
REFUSE = [
    b"",
    b"\x00" * 32,
    b"\xff\xd8",  # too short
    b"\xff\xd8\x00\xe0\x00\x10JFIF",
    b"\xff\xd8\xff\x00\x10JFIF\x00\x01",  # not a marker
    b"\xff\xd8\xff\x3c\x68\x74\x6d\x6c",  # html behind a jpeg start
    b"\x89PNG\r\n\x1a\n",  # signature only, no first chunk
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIDAT",
    riff(b"WAVEfmt "),
    riff(b"WEBPJUNK"),
    b"GIF89a\x01\x00\x01\x00",
    b"GIF87a",
    b"<svg xmlns='http://www.w3.org/2000/svg'/>",
    b"<?xml version='1.0'?><svg/>",
    b"<!DOCTYPE html><html>",
    b" \n<svg>",
    b"BM\x36\x00\x00\x00",
    b"%PDF-1.7\n",
    b"\x00\x00\x00\x18ftypheic",
    b"PK\x03\x04",
]


@pytest.mark.parametrize(("head", "media_type"), ACCEPT)
def test_accepts_the_three_signatures(head: bytes, media_type: str) -> None:
    assert sniff_image(head) == media_type
    assert sniff_image(head[:HEAD_BYTES]) == media_type  # the first HEAD_BYTES are enough


@pytest.mark.parametrize("head", REFUSE)
def test_refuses_everything_else(head: bytes) -> None:
    assert sniff_image(head) is None


def test_head_size() -> None:
    assert 16 <= HEAD_BYTES <= 64
