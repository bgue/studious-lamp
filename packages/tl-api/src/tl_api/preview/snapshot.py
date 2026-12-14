"""Re-encode a viewer snapshot, bounded and off the UI thread (P2-MOD3 S2; ADR-0033 decision 7).

``reencode_snapshot`` is the parent. It refuses bytes over ``SNAPSHOT_MAX_BYTES`` without starting
anything and otherwise runs ``python -I -m tl_api.preview._snapshot_worker`` as a child, the way
``render_first_page`` runs its worker (argument list, stripped environment, no stdin, own process
group, killed at the timeout, its own address-space and CPU limits). The picture is never opened
in this process. A decompression bomb, a bad or truncated image, a picture of more than 16
megapixels and a timeout are all ``UploadRefused("image_refused")``: one fixed text that names no
byte, size or path.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import time
from pathlib import Path

from tl_core.files.uploads import SNAPSHOT_MAX_BYTES, UploadRefused

from tl_api.preview.render import _child_env, _kill  # pyright: ignore[reportPrivateUsage]

#: The child's command. A test points it at a script that misbehaves.
WORKER_COMMAND: tuple[str, ...] = (sys.executable, "-I", "-m", "tl_api.preview._snapshot_worker")
TIMEOUT_S = 8.0
_POLL_S = 0.02


def reencode_snapshot(data: bytes, *, timeout_s: float | None = None) -> bytes:
    """The PNG or JPEG copy of ``data`` (a PNG or JPEG), without metadata, at most 4 096 px a side.

    Raises ``UploadRefused``: ``too_large`` over 2 MiB in or out, ``image_refused`` for anything
    the child will not or cannot do (including the wall-clock limit ``timeout_s``).
    """
    if len(data) > SNAPSHOT_MAX_BYTES:
        raise UploadRefused("too_large")
    limit = TIMEOUT_S if timeout_s is None else timeout_s
    with tempfile.TemporaryDirectory(prefix="tl-snapshot-") as directory:  # mode 0700
        source, target = Path(directory) / "in", Path(directory) / "out"
        source.write_bytes(data)
        try:
            child = subprocess.Popen(
                [*WORKER_COMMAND, str(source), str(target)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=_child_env(),
                shell=False,
                start_new_session=True,
            )
        except (OSError, ValueError):
            raise UploadRefused("image_refused") from None
        deadline = time.monotonic() + limit
        while child.poll() is None:
            if time.monotonic() >= deadline:
                _kill(child)
                raise UploadRefused("image_refused")
            time.sleep(_POLL_S)
        if child.returncode != 0:
            raise UploadRefused("image_refused")
        try:
            with target.open("rb") as made:
                copy = made.read(SNAPSHOT_MAX_BYTES + 1)
        except OSError:
            raise UploadRefused("image_refused") from None
    if len(copy) > SNAPSHOT_MAX_BYTES:
        raise UploadRefused("too_large")
    return copy
