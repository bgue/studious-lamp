"""Helper for dev/demos/P2-VP2.sh: the viewer kit checks of clause 1 (T18a) and the photo fixtures
and timestamps of clauses 7 and 8 (T18b).

``uv run python dev/demos/p2_vp2_demo.py kit`` reads only the kit under
docs/reference/viewer-contract/, the fake host under dev/viewer-kit/, and the fragment parser in
tl_core.locators.fragment. It prints its counts and exits non-zero (with the reason on standard
error) when a check is not met:

* the six kit artefacts exist (grammar, bridge page, constraints sheet, schema, samples, fake host);
* every vector of fragment-vectors.json agrees with the parser (accepted: canonical text; refused:
  one fixed text and the vector's reason class);
* every sample packet (samples/*.json, the ``body_open`` shape) and every sample message
  (samples/bodies/*.json, its ``body_<type>`` shape) validates against bridge-messages.schema.json;
* no kit file and no viewer-bridge or viewer-pane source file names xeokit or web-ifc code, and the
  kit holds no script, wasm or map file.

``photos DIR`` writes the upload fixtures of clauses 7 and 8 into DIR (created if missing) and
prints one ``name size`` line per file: distinct JPEG-headed files ``jpeg-NN.jpg``, a GIF
(``picture.gif``), an SVG (``picture.svg``), HTML named as a JPEG (``disguised.jpg``) and one
just over 16 MiB (``too-big.jpg``), so that the multipart body is over the limit.

``stamp HOURS`` prints the instant HOURS ago as ISO-8601 with an offset (the ``captured_at`` of a
create that was queued that long before it was delivered).
"""

from __future__ import annotations

import json
import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jsonschema
from tl_core.locators import fragment as fr

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "docs/reference/viewer-contract"
HOST = ROOT / "dev/viewer-kit/fake-host.html"
SCHEMA = KIT / "bridge-messages.schema.json"
SOURCES = [
    ROOT / "packages/tl-web/src/tl_web/static/viewerbridge.js",
    ROOT / "packages/tl-web/src/tl_web/pane.py",
    ROOT / "packages/tl-core/src/tl_core/viewer",
]
ARTEFACTS = [
    KIT / "fragment.md",
    KIT / "bridge.md",
    KIT / "embedding-constraints.md",
    SCHEMA,
    KIT / "fragment-vectors.json",
    HOST,
]
# a viewer library in code: an import, a require or a script source (prose that names it is
# not code)
LIBRARY = re.compile(
    r"import\s[^\n]*from\s+['\"][^'\"]*(xeokit|web-ifc)"
    r"|require\(['\"][^'\"]*(xeokit|web-ifc)"
    r"|<script[^>]*src=[^>]*(xeokit|web-ifc)",
    re.I,
)
JPEG_HEAD = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01"
MEBIBYTE = 1024 * 1024


def fail(what: str) -> None:
    print(f"kit check not met: {what}", file=sys.stderr)
    raise SystemExit(1)


def check_artefacts() -> None:
    missing = [str(p.relative_to(ROOT)) for p in ARTEFACTS if not p.is_file()]
    if missing or not any((KIT / "samples").glob("*.json")):
        fail(f"missing artefacts: {missing or 'samples'}")
    print(
        f"artefacts: {len(ARTEFACTS)} of 6 kit artefacts present (samples: "
        f"{len(list((KIT / 'samples').glob('*.json')))} packets, "
        f"{len(list((KIT / 'samples' / 'bodies').glob('*.json')))} bodies)"
    )


def check_vectors() -> None:
    data = json.loads((KIT / "fragment-vectors.json").read_text(encoding="utf-8"))
    for vector in data["accept"]:
        if fr.print_fragment(fr.parse_fragment(vector["input"])) != vector["canonical"]:
            fail(f"accepted vector {vector['id']} does not print as its canonical text")
    for vector in data["refuse"]:
        try:
            fr.parse_fragment(vector["input"])
        except fr.FragmentError as err:
            if err.reason != vector["reason"] or str(err) != fr.REFUSAL_TEXT:
                fail(
                    f"refused vector {vector['id']} gives {err.reason!r}, not {vector['reason']!r}"
                )
        else:
            fail(f"refused vector {vector['id']} was accepted")
    print(
        f"fragment vectors: {len(data['accept'])} accepted agree with the parser, "
        f"{len(data['refuse'])} refused agree (one text, the reason class)"
    )


def check_samples() -> None:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)

    def validator(name: str) -> jsonschema.Draft202012Validator:
        if name not in schema["$defs"]:
            fail(f"the schema has no {name}")
        return jsonschema.Draft202012Validator(
            {"$ref": f"#/$defs/{name}", "$defs": schema["$defs"]}
        )

    packets = sorted((KIT / "samples").glob("*.json"))
    for path in packets:
        instance = json.loads(path.read_text(encoding="utf-8"))
        errors = list(validator("body_open").iter_errors(instance))
        if errors:
            fail(f"packet {path.name}: {errors[0].message}")
    bodies = sorted((KIT / "samples" / "bodies").glob("*.json"))
    for path in bodies:
        name = "body_" + path.stem.replace("-", "_")
        instance = json.loads(path.read_text(encoding="utf-8"))
        errors = list(validator(name).iter_errors(instance))
        if errors:
            fail(f"message {path.name}: {errors[0].message}")
    print(
        f"samples: {len(packets)} of {len(packets)} packets and {len(bodies)} of {len(bodies)} "
        "messages validate against bridge-messages.schema.json"
    )


def source_files(paths: list[Path]) -> list[Path]:
    found: list[Path] = []
    for path in paths:
        found.extend(sorted(path.rglob("*")) if path.is_dir() else [path])
    suffixes = {".md", ".json", ".html", ".js", ".mjs", ".py"}
    return [p for p in found if p.is_file() and p.suffix in suffixes]


def check_no_library() -> None:
    kit = [p for p in KIT.rglob("*") if p.is_file()] + [HOST]
    if any(p.suffix in {".wasm", ".js", ".mjs", ".map"} for p in kit):
        fail("the kit holds a script, wasm or map file")
    checked = source_files([*kit, *SOURCES])
    hits = [
        str(p.relative_to(ROOT)) for p in checked if LIBRARY.search(p.read_text(encoding="utf-8"))
    ]
    if hits:
        fail(f"a file imports or loads xeokit or web-ifc code: {hits}")
    print(
        f"no library: {len(checked)} kit and viewer source files checked, "
        "none imports or loads xeokit or web-ifc"
    )


def write_photos(target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)

    def jpeg(n: int) -> bytes:
        return (JPEG_HEAD + b"%08d" % n).ljust(120, b"x")

    files: dict[str, bytes] = {f"jpeg-{n:02d}.jpg": jpeg(n) for n in range(1, 18)}
    files["picture.gif"] = b"GIF89a" + b"\x01\x00\x01\x00\x80\x00\x00" + b"\x00" * 16
    files["picture.svg"] = b'<svg xmlns="http://www.w3.org/2000/svg"><circle r="4"/></svg>'
    files["disguised.jpg"] = b"<html><body>not a picture</body></html>"
    files["too-big.jpg"] = JPEG_HEAD + b"\x00" * (16 * MEBIBYTE + 1 - len(JPEG_HEAD))
    for name, data in files.items():
        (target / name).write_bytes(data)
        print(f"{name} {len(data)}")


def stamp(hours: float) -> str:
    instant = datetime.now(UTC) - timedelta(hours=hours)
    return instant.isoformat(timespec="seconds")


def main(argv: list[str]) -> None:
    if argv == ["kit"]:
        check_artefacts()
        check_vectors()
        check_samples()
        check_no_library()
    elif len(argv) == 2 and argv[0] == "photos":
        write_photos(Path(argv[1]))
    elif len(argv) == 2 and argv[0] == "stamp":
        print(stamp(float(argv[1])))
    else:
        fail(f"unknown mode {argv!r}; the modes are kit, photos DIR and stamp HOURS")


if __name__ == "__main__":
    main(sys.argv[1:])
