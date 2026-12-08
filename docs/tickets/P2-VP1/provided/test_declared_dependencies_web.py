"""Every ``tl_mod_*`` package that ``tl_web`` imports is declared as a dependency of ``tl-web``,
except the debt pinned below (P2-VP1-T03).

``tl_web`` imports ``tl_mod_requisitions`` (pages/requisitions and pages/work_orders) but the ``tl-web`` metadata did not name
``tl-mod-requisitions``: it imported only because the workspace installs every package. These tests
read the installed metadata of ``tl-web`` (what ``pyproject.toml`` declares, after ``uv sync``).

``KNOWN_UNDECLARED`` is existing debt, not a licence: it may only shrink. A new ``tl_mod_*`` import
without a dependency line, and ``tl-mod-requisitions`` itself, fail the tests.
"""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from importlib.metadata import requires
from pathlib import Path

import tl_web

SOURCE = Path(tl_web.__file__).resolve().parent
MODULE_PREFIX = "tl_mod_"
KNOWN_UNDECLARED = {"tl-mod-awp", "tl-mod-correspondence", "tl-mod-documents", "tl-mod-materials"}


def declared() -> set[str]:
    """The normalised names of the requirements of ``tl-web`` (markers and extras dropped)."""
    names: set[str] = set()
    for line in requires("tl-web") or []:
        match = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", line)
        assert match is not None, line
        names.add(re.sub(r"[-_.]+", "-", match.group(0)).lower())
    return names


def imported_modules() -> dict[str, str]:
    """``tl-mod-<x>`` -> one file under ``tl_web`` that imports ``tl_mod_<x>`` (at any depth)."""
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
    assert "tl-mod-materials" in found
    assert "tl-mod-requisitions" in found, "the scan no longer sees the requisitions import"


def test_no_new_module_import_is_undeclared() -> None:
    names = declared()
    new = {
        name: where
        for name, where in imported_modules().items()
        if name not in names and name not in KNOWN_UNDECLARED
    }
    assert not new, f"imported by tl_web but not in its pyproject dependencies: {new}"


def test_the_known_debt_is_still_debt() -> None:
    """A module that is now declared leaves KNOWN_UNDECLARED, so the list only shrinks."""
    assert not KNOWN_UNDECLARED & declared(), sorted(KNOWN_UNDECLARED & declared())


def test_tl_web_lists_the_requisitions_module() -> None:
    assert "tl-mod-requisitions" in declared()
    assert "tl-mod-requisitions" not in KNOWN_UNDECLARED


def test_the_requisitions_imports_work_from_a_clean_interpreter() -> None:
    code = "import tl_web.pages.requisitions, tl_web.pages.work_orders, tl_mod_requisitions.views"
    done = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr[-400:]
