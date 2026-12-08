"""Every ``tl_mod_*`` package that ``tl_api`` imports is declared as a dependency of ``tl-api``
(P2-VP1-T02).

``tl_api.errors`` and ``tl_api.routes.requisitions`` import ``tl_mod_requisitions`` at run time, but
the ``tl-api`` metadata did not name ``tl-mod-requisitions``: it imported only because the
workspace happens to install every package. A wheel of ``tl-api`` installed alone would fail on
import. These tests read the installed metadata of ``tl-api`` (what ``pyproject.toml`` declares,
after ``uv sync``), so they fail when a module import has no matching dependency line.
"""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from importlib.metadata import requires
from pathlib import Path

import tl_api

SOURCE = Path(tl_api.__file__).resolve().parent
MODULE_PREFIX = "tl_mod_"


def declared() -> set[str]:
    """The normalised names of the requirements of ``tl-api`` (markers and extras dropped)."""
    names: set[str] = set()
    for line in requires("tl-api") or []:
        match = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", line)
        assert match is not None, line
        names.add(re.sub(r"[-_.]+", "-", match.group(0)).lower())
    return names


def imported_modules() -> dict[str, str]:
    """``tl-mod-<x>`` -> one file under ``tl_api`` that imports ``tl_mod_<x>`` (at any depth)."""
    found: dict[str, str] = {}
    for path in sorted(SOURCE.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            for name in names:
                top = name.split(".")[0]
                if top.startswith(MODULE_PREFIX):
                    found.setdefault(top.replace("_", "-"), str(path.relative_to(SOURCE)))
    return found


def test_the_scan_finds_the_module_imports() -> None:
    found = imported_modules()
    assert "tl-mod-correspondence" in found
    assert "tl-mod-requisitions" in found, "the scan no longer sees the requisitions import"


def test_every_module_tl_api_imports_is_a_declared_dependency() -> None:
    names = declared()
    missing = {name: where for name, where in imported_modules().items() if name not in names}
    assert not missing, f"imported by tl_api but not in its pyproject dependencies: {missing}"


def test_tl_api_lists_the_requisitions_module() -> None:
    assert "tl-mod-requisitions" in declared()


def test_the_requisitions_imports_work_from_a_clean_interpreter() -> None:
    code = "import tl_api.errors, tl_api.routes.requisitions, tl_mod_requisitions.views"
    done = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr[-400:]
