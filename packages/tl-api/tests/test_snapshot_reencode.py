"""The re-encode of a viewer snapshot (P2-MOD3 S2): bounded, metadata dropped, fixed texts."""

from __future__ import annotations

import io
import random
import struct
import sys
import time
import zlib

import pytest
from PIL import Image
from PIL.PngImagePlugin import PngInfo
from tl_api.preview import snapshot
from tl_api.preview._snapshot_worker import MAX_PIXELS, MAX_SIDE
from tl_core.files.uploads import REFUSALS, SNAPSHOT_MAX_BYTES, UploadRefused

REFUSED = REFUSALS["image_refused"]


def png(width: int, height: int, *, mode: str = "RGB", text: bool = False) -> bytes:
    info = PngInfo()
    if text:
        info.add_text("Comment", "GPS 51.5N 0.1W SECRET-OPERATOR")
        info.add_text("Software", "camera-app")
    out = io.BytesIO()
    Image.new(mode, (width, height), "navy").save(out, format="PNG", pnginfo=info if text else None)
    return out.getvalue()


def jpeg(width: int, height: int, *, exif: bool = False) -> bytes:
    out = io.BytesIO()
    image = Image.new("RGB", (width, height), "teal")
    if exif:
        tags = Image.Exif()
        tags[0x010F] = "SECRET-MAKER"  # Make
        tags[0x013B] = "SECRET-ARTIST"  # Artist
        image.save(out, format="JPEG", exif=tags, comment=b"SECRET-COMMENT")
    else:
        image.save(out, format="JPEG")
    return out.getvalue()


def noisy_png(side: int) -> bytes:
    out = io.BytesIO()
    # Seeded: the bytes sit in a parametrised id, so every xdist worker must build the same ones.
    noise = random.Random(side).randbytes(side * side * 3)
    Image.frombytes("RGB", (side, side), noise).save(out, format="PNG")
    return out.getvalue()


def refused_with(data: bytes, **kw: float) -> UploadRefused:
    with pytest.raises(UploadRefused) as caught:
        snapshot.reencode_snapshot(data, **kw)
    return caught.value


def chunk(kind: bytes, body: bytes) -> bytes:
    return (
        struct.pack(">I", len(body))
        + kind
        + body
        + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    )


def declared_png(width: int, height: int) -> bytes:
    """A PNG whose header claims ``width`` x ``height`` of grey, with almost no data behind it:
    the shape of a decompression bomb, which the child must refuse from the header."""
    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    body = zlib.compress(b"\x00" * 64)
    return (
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", body) + chunk(b"IEND", b"")
    )


def test_a_large_png_with_text_chunks_comes_out_small_clean_and_a_png() -> None:
    sent = png(5000, 3000, text=True)  # 15 megapixels, under the pixel bound
    assert b"SECRET-OPERATOR" in sent
    made = snapshot.reencode_snapshot(sent)
    image = Image.open(io.BytesIO(made))
    assert image.format == "PNG"
    assert max(image.size) == MAX_SIDE == 4096
    assert image.size == (4096, 2458)  # the ratio holds
    assert image.info == {}  # no text chunk, no profile, no gamma
    assert b"SECRET" not in made and b"camera-app" not in made


def test_a_3000_px_png_keeps_its_size_and_loses_its_metadata() -> None:
    made = snapshot.reencode_snapshot(png(3000, 2000, text=True))
    image = Image.open(io.BytesIO(made))
    assert (image.format, image.size, image.info) == ("PNG", (3000, 2000), {})


def test_a_jpeg_stays_a_jpeg_and_loses_its_exif_and_comment() -> None:
    sent = jpeg(800, 600, exif=True)
    assert b"SECRET-MAKER" in sent and b"SECRET-COMMENT" in sent
    made = snapshot.reencode_snapshot(sent)
    image = Image.open(io.BytesIO(made))
    assert (image.format, image.size) == ("JPEG", (800, 600))
    assert len(image.getexif()) == 0 and "comment" not in image.info
    assert b"SECRET" not in made


def test_a_palette_png_with_transparency_keeps_its_picture_as_rgba() -> None:
    sent = io.BytesIO()
    Image.new("P", (40, 30), 1).save(sent, format="PNG", transparency=0)
    made = Image.open(io.BytesIO(snapshot.reencode_snapshot(sent.getvalue())))
    assert (made.format, made.size, made.mode) == ("PNG", (40, 30), "RGBA")


def test_the_copy_of_the_same_bytes_is_the_same_bytes() -> None:
    sent = png(300, 200, text=True)
    assert snapshot.reencode_snapshot(sent) == snapshot.reencode_snapshot(sent)  # the dedupe holds


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("17 megapixels", png(5000, 3400)),
        ("a decompression bomb", declared_png(60000, 60000)),
        ("a bomb just over the bound", declared_png(MAX_PIXELS // 1000 + 1, 1000)),
        ("a truncated png", noisy_png(300)[:20000]),
        ("a truncated jpeg", jpeg(400, 300)[:300]),
        ("not an image", b"%PDF-1.7 " + b"x" * 200),
    ],
)
def test_a_picture_the_child_will_not_take_is_refused_with_one_fixed_text(
    name: str, data: bytes
) -> None:
    error = refused_with(data)
    assert (error.reason, str(error)) == ("image_refused", REFUSED), name


def test_the_pixel_bound_is_inclusive_at_16_megapixels() -> None:
    made = snapshot.reencode_snapshot(png(4000, 4000))
    assert Image.open(io.BytesIO(made)).size == (4000, 4000)  # exactly 16 000 000 pixels


@pytest.mark.parametrize("kind", ["webp", "gif"])
def test_webp_and_gif_are_refused_by_the_child_too(kind: str) -> None:
    out = io.BytesIO()
    Image.new("RGB", (20, 20), "red").save(out, format=kind.upper())
    assert refused_with(out.getvalue()).reason == "image_refused"


def test_two_mib_plus_one_byte_is_too_large_and_starts_no_child(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(snapshot, "WORKER_COMMAND", ("/nonexistent/never-started",))
    error = refused_with(b"\x89PNG" + b"x" * SNAPSHOT_MAX_BYTES)
    assert (error.reason, str(error)) == ("too_large", REFUSALS["too_large"])


def test_a_copy_over_two_mib_is_too_large(monkeypatch: pytest.MonkeyPatch) -> None:
    script = "import sys; open(sys.argv[2], 'wb').write(b'x' * (2 * 1024 * 1024 + 1))"
    monkeypatch.setattr(snapshot, "WORKER_COMMAND", (sys.executable, "-c", script))
    assert refused_with(png(10, 10)).reason == "too_large"


def test_a_child_that_hangs_is_killed_at_the_timeout_not_waited_for(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        snapshot, "WORKER_COMMAND", (sys.executable, "-c", "import time; time.sleep(60)")
    )
    started = time.monotonic()
    error = refused_with(png(10, 10), timeout_s=0.3)
    assert time.monotonic() - started < 10
    assert (error.reason, str(error)) == ("image_refused", REFUSED)


def test_a_child_that_fails_or_cannot_start_is_a_refusal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        snapshot, "WORKER_COMMAND", (sys.executable, "-c", "import sys; sys.exit(3)")
    )
    assert refused_with(png(10, 10)).reason == "image_refused"
    monkeypatch.setattr(snapshot, "WORKER_COMMAND", ("/nonexistent/never-started",))
    assert refused_with(png(10, 10)).reason == "image_refused"
    monkeypatch.setattr(snapshot, "WORKER_COMMAND", (sys.executable, "-c", "pass"))
    assert refused_with(png(10, 10)).reason == "image_refused"  # exit 0 and no copy written


def test_a_refusal_text_names_no_byte_size_or_path() -> None:
    for reason in ("image_refused", "snapshot_type", "too_large"):
        text = REFUSALS[reason]
        assert not any(ch.isdigit() for ch in text) and "/" not in text
