"""Run every schema generator and write the outputs under ``generated/``.

``just gen`` writes the generated files; ``just check`` runs ``--check``, which exits non-zero when
the committed generated files differ from what the generators would write. ``--check`` never
modifies files.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from pathlib import Path

from linkml_runtime.utils.schemaview import SchemaView  # pyright: ignore[reportMissingTypeStubs]

from tl_schema.generators import catalog, ddl, jsonschema_gen, offline, pydantic_gen, type_labels
from tl_schema.kit import generate as kit_generate
from tl_schema.kit.load import KitSpecError
from tl_schema.resources import schema_root

GENERATED_DIR: Path = Path(__file__).resolve().parent / "generated"
SCHEMA_DIR: Path = schema_root() / "core"
GENERATORS: list[Callable[[Path], dict[str, str]]] = [
    pydantic_gen.generate,
    jsonschema_gen.generate,
    ddl.generate,
    catalog.generate,
    type_labels.generate,
    offline.generate,
]

INIT_TEXT = '"""Generated from schema/ by `just gen`. Do not edit by hand."""\n'


def _normalise(text: str) -> str:
    return text.rstrip("\n") + "\n"


def release_schema_views() -> None:
    """Drop what ``SchemaView`` keeps of every view it has built.

    Its methods are ``lru_cache(None)`` on the class, so each cache entry holds its view and the
    whole parsed schema alive: about 500 MB left behind by each run of the generators, 8 GB for the
    tests of this package. A view is never reused across runs.
    """
    for member in vars(SchemaView).values():
        clear = getattr(member, "cache_clear", None)
        if callable(clear):
            clear()


def outputs(schema_dir: Path = SCHEMA_DIR) -> dict[str, str]:
    """Run every generator. Keys are posix paths relative to generated/, sorted.

    Always includes "__init__.py" with the text
    '\"\"\"Generated from schema/ by `just gen`. Do not edit by hand.\"\"\"\n'.
    Every value is normalised to end with exactly one newline.
    """
    collected: dict[str, str] = {"__init__.py": INIT_TEXT}
    try:
        for generator in GENERATORS:
            collected.update(generator(schema_dir))
    finally:
        release_schema_views()
    return {path: _normalise(collected[path]) for path in sorted(collected)}


def existing(out_dir: Path) -> set[str]:
    """Posix paths of every file under out_dir.

    Ignores any __pycache__ directory; returns an empty set if out_dir is absent.
    """
    if not out_dir.is_dir():
        return set()
    found: set[str] = set()
    for path in out_dir.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(out_dir)
        if "__pycache__" in relative.parts:
            continue
        found.add(relative.as_posix())
    return found


def problems(out_dir: Path, files: dict[str, str]) -> list[str]:
    """Return lines 'missing: <path>', 'differs: <path>', 'stale: <path>'.

    A stale line is a file on disk that is not in files. An empty list means in sync.
    """
    on_disk = existing(out_dir)
    lines: list[str] = []
    for path in sorted(files):
        if path not in on_disk:
            lines.append(f"missing: {path}")
            continue
        current = (out_dir / path).read_bytes().decode("utf-8")
        if current != files[path]:
            lines.append(f"differs: {path}")
    for path in sorted(on_disk - set(files)):
        lines.append(f"stale: {path}")
    return lines


def write(out_dir: Path, files: dict[str, str]) -> None:
    """Delete stale files, create parent directories, write every file as UTF-8."""
    for path in existing(out_dir) - set(files):
        (out_dir / path).unlink()
    for path, text in files.items():
        target = out_dir / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8"))


def main(argv: list[str] | None = None) -> int:
    """Run the generators; write the output, or verify it with --check.

    Flags: --check (verify only), --out DIR (default GENERATED_DIR), --schema-dir DIR
    (default SCHEMA_DIR).

    With neither --out nor --schema-dir the ``_kit.py`` of every module with a ``kit.yaml`` is
    written or verified too (``tl_schema.kit.generate``). A wrong spec prints one line per problem,
    writes nothing and returns 1.

    Without --check: write and print 'wrote N files to <out>', return 0.
    With --check: print each problem to stderr, then
    'codegen drift: run `just gen` and commit the result' to stderr and return 1 when there are
    problems; otherwise print 'generated files are up to date (N files)' and return 0.
    """
    parser = argparse.ArgumentParser(prog="python -m tl_schema.generate")
    parser.add_argument("--check", action="store_true", help="verify only; do not write")
    parser.add_argument("--out", type=Path, help="output directory")
    parser.add_argument("--schema-dir", type=Path, help="LinkML schema root directory")
    args = parser.parse_args(argv)
    out_dir: Path = args.out or GENERATED_DIR
    schema_dir: Path = args.schema_dir or SCHEMA_DIR
    repo = SCHEMA_DIR.parent.parent
    with_kit = args.out is None and args.schema_dir is None and (repo / "packages").is_dir()
    files = outputs(schema_dir)
    kit_files: dict[Path, str] = {}
    kit_drift: list[str] = []
    try:
        if with_kit and args.check:
            kit_drift = kit_generate.problems(repo)
        elif with_kit:
            kit_files = kit_generate.outputs(repo)
    except KitSpecError as exc:
        for line in exc.problems:
            print(line, file=sys.stderr)
        return 1

    if args.check:
        found = problems(out_dir, files) + kit_drift
        if found:
            for line in found:
                print(line, file=sys.stderr)
            print("codegen drift: run `just gen` and commit the result", file=sys.stderr)
            return 1
        print(f"generated files are up to date ({len(files)} files)")
        return 0

    write(out_dir, files)
    print(f"wrote {len(files)} files to {out_dir}")
    if with_kit:
        kit_generate.write(repo, kit_files)
        print(f"wrote {len(kit_files)} module kit files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
