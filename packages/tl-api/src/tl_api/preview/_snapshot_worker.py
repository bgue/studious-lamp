"""The child that re-encodes a viewer snapshot (P2-MOD3 S2). Run as
``python -I -m tl_api.preview._snapshot_worker``.

``argv``: the path of the picture as sent and the path to write the copy to. It reads that one
file, writes one PNG or JPEG (the kind it was sent as) at most ``MAX_SIDE`` px on a side, without
any metadata (no EXIF, text chunk, colour profile or comment: the copy is built from the pixels
alone), prints one JSON line (``{"ok": true}`` or ``{"error": "refused"}``) and exits. It imports
no network module, prints no traceback and opens no other file. The parent sets the wall-clock
limit; the child sets its own address-space and CPU limits where the system supports them
(``tl_api.preview._worker``).
"""

from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

from tl_api.preview._worker import _limit_resources  # pyright: ignore[reportPrivateUsage]

MAX_SIDE = 4096  # px
MAX_PIXELS = 16_000_000  # width times height, checked from the header before any pixel is read
FORMATS = ("PNG", "JPEG")
JPEG_QUALITY = 85


def reencode(source: Path, target: Path) -> None:
    """Write the clean copy of ``source`` to ``target``; ``ValueError`` or ``OSError`` refuse."""
    from PIL import Image, ImageOps

    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    warnings.simplefilter("error")  # a decompression-bomb warning is a refusal
    with Image.open(source, formats=FORMATS) as opened:
        kind = opened.format
        width, height = opened.size
        if width < 1 or height < 1 or width * height > MAX_PIXELS:
            raise ValueError("too many pixels")
        opened.load()  # a truncated file raises here
        upright = ImageOps.exif_transpose(opened)
    if kind == "JPEG":
        mode = upright.mode if upright.mode in ("L", "RGB") else "RGB"
    elif upright.mode in ("L", "LA", "RGB", "RGBA"):
        mode = upright.mode
    else:  # a palette, a bit depth the copy does not keep, a transparency colour
        has_alpha = "A" in upright.getbands() or "transparency" in upright.info
        mode = "RGBA" if has_alpha else "RGB"
    pixels = upright.convert(mode)
    clean = Image.frombytes(mode, pixels.size, pixels.tobytes())  # no info, no profile
    if max(clean.size) > MAX_SIDE:
        clean.thumbnail((MAX_SIDE, MAX_SIDE))
    if kind == "JPEG":
        clean.save(target, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    else:
        clean.save(target, format="PNG")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(json.dumps({"error": "refused"}))
        return 2
    _limit_resources()
    try:
        reencode(Path(argv[0]), Path(argv[1]))
    except Exception:  # noqa: BLE001  # a bad picture, no memory: one word, never a traceback
        print(json.dumps({"error": "refused"}))
        return 1
    print(json.dumps({"ok": True}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
