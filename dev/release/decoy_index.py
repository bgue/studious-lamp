"""A hostile package index on loopback, for the smoke test only (P2-REL-T09 round 2). Stdlib only.

Usage: python dev/release/decoy_index.py RELEASE_DIR WORK_DIR
  For every wheel name of RELEASE_DIR it offers a wheel of the same name at 99.0.0 and at the
  release version. Importing a decoy package, or running its `tl` or `tl-tui` command, appends its
  name to the file named by TL_DECOY_MARKER. The server listens on 127.0.0.1 on a free port, writes
  the port to WORK_DIR/port and one line per request (the path) to WORK_DIR/requests.log, and runs
  until stopped. Any other name is 404, so an installer goes on to its public index. Nothing is
  uploaded anywhere.
"""

from __future__ import annotations

import base64
import functools
import hashlib
import http.server
import sys
import zipfile
from pathlib import Path

DECOY_HIGH = "99.0.0"
COMMANDS = {"tl-cli": "tl", "tl-tui": "tl-tui"}
CODE = """import os


def main():
    pass


with open(os.environ.get("TL_DECOY_MARKER", os.devnull), "a") as marker:
    marker.write(__name__ + "\\n")
"""


def decoy_wheel(directory: Path, name: str, version: str) -> Path:
    """Write the decoy wheel of distribution `name` (normalised) and return its path."""
    module = name.replace("-", "_")
    info = f"{module}-{version}.dist-info"
    members = {
        f"{module}/__init__.py": CODE,
        f"{info}/METADATA": f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n",
        f"{info}/WHEEL": "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    if name in COMMANDS:
        members[f"{info}/entry_points.txt"] = (
            f"[console_scripts]\n{COMMANDS[name]} = {module}:main\n"
        )
    record = [
        f"{member},sha256={_record_digest(text.encode())},{len(text.encode())}"
        for member, text in members.items()
    ]
    members[f"{info}/RECORD"] = "\n".join([*record, f"{info}/RECORD,,"]) + "\n"
    path = directory / f"{module}-{version}-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as zf:
        for member, text in members.items():
            zf.writestr(member, text)
    return path


def _record_digest(data: bytes) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()


def build_index(release: Path, root: Path) -> list[str]:
    """Write a PEP 503 index for every wheel name of `release` under `root`; return the names."""
    files = root / "files"
    files.mkdir(parents=True, exist_ok=True)
    names: list[str] = []
    for wheel in sorted(release.glob("*.whl")):
        module, version = wheel.name.split("-")[:2]
        name = module.replace("_", "-").lower()
        names.append(name)
        links = []
        for offered in (DECOY_HIGH, version):
            path = decoy_wheel(files, name, offered)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            links.append(f'<a href="/files/{path.name}#sha256={digest}">{path.name}</a>')
        page = root / "simple" / name
        page.mkdir(parents=True, exist_ok=True)
        (page / "index.html").write_text("\n".join(links) + "\n", encoding="utf-8")
    return names


class _Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass

    def send_head(self):  # type: ignore[no-untyped-def]
        with (Path(self.directory).parent / "requests.log").open("a", encoding="utf-8") as log:
            log.write(f"{self.command} {self.path}\n")
        return super().send_head()


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: decoy_index.py RELEASE_DIR WORK_DIR", file=sys.stderr)
        return 2
    release, work = Path(argv[0]), Path(argv[1])
    root = work / "root"
    if not build_index(release, root):
        print(f"decoy_index: no wheel in {release}", file=sys.stderr)
        return 1
    handler = functools.partial(_Handler, directory=str(root))
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        (work / "requests.log").touch()
        (work / "port").write_text(str(server.server_address[1]), encoding="utf-8")
        server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
