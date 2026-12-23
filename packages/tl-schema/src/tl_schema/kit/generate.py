"""The ``_kit.py`` files of every module that has a ``kit.yaml``: write them or find them stale.

``tl_schema.generate`` runs this beside the schema generators (``just gen``, ``just check``).
"""

from __future__ import annotations

from pathlib import Path

from tl_schema.kit.load import SPEC_FILE, KitSpecError, load_module
from tl_schema.modules import module_roots

PACKAGES = Path("packages") / "tl-modules"
PATTERN = "*/src/tl_mod_*/_kit.py"


def outputs(repo_root: Path) -> dict[Path, str]:
    """``{path of _kit.py: its text}``, sorted by module.

    ``KitSpecError`` holds the problems of every module, each line led by the module's directory.
    """
    schema = repo_root / "schema"
    workflows = schema / "fixtures" / "workflows"
    files: dict[Path, str] = {}
    problems: list[str] = []
    for root in module_roots(schema / "core"):
        if not (root.directory / SPEC_FILE).is_file():
            continue
        from tl_schema.kit.compile import compile_kit
        from tl_schema.kit.render import render

        lead = f"schema/modules/{root.name}/"
        package = repo_root / PACKAGES / root.name / "src" / f"tl_mod_{root.name}"
        try:
            kit = compile_kit(load_module(root, workflows))
        except KitSpecError as exc:
            problems += [lead + text for text in exc.problems]
            continue
        if not package.is_dir():
            where = package.relative_to(repo_root).as_posix()
            problems.append(f"{lead}{SPEC_FILE}: module: no package directory {where}")
            continue
        files[package / "_kit.py"] = render(kit)
    if problems:
        raise KitSpecError(problems)
    return files


def _stale(repo_root: Path, files: dict[Path, str]) -> list[Path]:
    return sorted(p for p in (repo_root / PACKAGES).glob(PATTERN) if p not in files)


def problems(repo_root: Path) -> list[str]:
    """``missing: <path>``, ``differs: <path>``, ``stale: <path>``; empty when in sync."""
    files = outputs(repo_root)
    lines: list[str] = []
    for path, text in files.items():
        name = path.relative_to(repo_root).as_posix()
        if not path.is_file():
            lines.append(f"missing: {name}")
        elif path.read_bytes() != text.encode("utf-8"):
            lines.append(f"differs: {name}")
    lines += [f"stale: {p.relative_to(repo_root).as_posix()}" for p in _stale(repo_root, files)]
    return lines


def write(repo_root: Path, files: dict[Path, str]) -> None:
    """Delete stale files and write ``files`` (the result of ``outputs``)."""
    for path in _stale(repo_root, files):
        path.unlink()
    for path, text in files.items():
        path.write_bytes(text.encode("utf-8"))
