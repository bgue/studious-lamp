"""Finish a directory of built release wheels (P2-REL-T09 round 2). Stdlib only.

Usage: python dev/release/release_files.py DIR VERSION
  1. In the METADATA of every wheel of DIR, writes `==VERSION` into each requirement of a `tl-*`
     distribution (extras and markers are kept) and rewrites the wheel's RECORD line for it. The
     repository's pyproject.toml files are not touched.
  2. Writes DIR/requirements.txt: one line per wheel, `./<file>  # sha256:<hex>`, so that pip and uv
     take each `tl-*` package from its file and look up none of them in an index.
Exit: 0 on success, 2 on bad usage.
"""

from __future__ import annotations

import base64
import hashlib
import re
import sys
import zipfile
from pathlib import Path

REQUIREMENTS = "requirements.txt"
HEADER = """\
# Every Throughline package of this release, by file, with its sha256. Install with install.sh, or
# into a NEW venv from this folder: check SHA256SUMS first, then
# `pip install --force-reinstall -r requirements.txt`.
"""
OURS = re.compile(r"^(Requires-Dist: *)(tl[-_.][A-Za-z0-9._-]+)(\[[^\]]*\])?[^;]*?( *;.*)?$", re.I)


def pin_metadata(text: str, version: str) -> str:
    """METADATA with `==version` on every `tl-*` requirement of its headers."""
    head, blank, body = text.partition("\n\n")
    lines = []
    for line in head.split("\n"):
        match = OURS.match(line)
        if match:
            key, name, extras, marker = match.groups()
            line = f"{key}{name}{extras or ''}=={version}{marker or ''}"
        lines.append(line)
    return "\n".join(lines) + blank + body


def _record_entry(member: str, data: bytes) -> str:
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
    return f"{member},sha256={digest},{len(data)}"


def pin_wheel(path: Path, version: str) -> None:
    """Rewrite one wheel in place with its `tl-*` requirements pinned."""
    with zipfile.ZipFile(path) as zf:
        members = [(info, zf.read(info)) for info in zf.infolist()]
    changed: dict[str, bytes] = {}
    for info, data in members:
        if info.filename.count("/") == 1 and info.filename.endswith(".dist-info/METADATA"):
            pinned = pin_metadata(data.decode("utf-8"), version).encode("utf-8")
            if pinned != data:
                changed[info.filename] = pinned
    if not changed:
        return
    for info, data in members:
        if info.filename.count("/") == 1 and info.filename.endswith(".dist-info/RECORD"):
            lines = data.decode("utf-8").splitlines()
            for member, pinned in changed.items():
                lines = [
                    _record_entry(member, pinned) if line.startswith(f"{member},") else line
                    for line in lines
                ]
            changed[info.filename] = ("\n".join(lines) + "\n").encode("utf-8")
    temporary = path.with_suffix(".tmp")
    with zipfile.ZipFile(temporary, "w") as zf:
        for info, data in members:
            zf.writestr(info, changed.get(info.filename, data))
    temporary.replace(path)


def requirements_text(wheel_dir: Path) -> str:
    lines = [
        f"./{wheel.name}  # sha256:{hashlib.sha256(wheel.read_bytes()).hexdigest()}\n"
        for wheel in sorted(wheel_dir.glob("*.whl"))
    ]
    return HEADER + "".join(lines)


def main(argv: list[str]) -> int:
    if len(argv) != 2 or not Path(argv[0]).is_dir():
        print("usage: release_files.py DIR VERSION", file=sys.stderr)
        return 2
    wheel_dir, version = Path(argv[0]), argv[1]
    for wheel in sorted(wheel_dir.glob("*.whl")):
        pin_wheel(wheel, version)
    (wheel_dir / REQUIREMENTS).write_text(requirements_text(wheel_dir), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
