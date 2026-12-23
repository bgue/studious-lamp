"""The demo driver of clause 2 (``dev/demos/p2_siteforms_c02_kinds.py``), read as text, never run:
it defines ``CLAUSES`` with the clause ``kinds`` and imports only the world helpers of the demo."""

from __future__ import annotations

import ast
from pathlib import Path

DEMOS = Path(__file__).resolve().parents[4] / "dev" / "demos"
DRIVER = DEMOS / "p2_siteforms_c02_kinds.py"
STANDARD = {"__future__", "collections", "datetime", "pathlib", "typing"}
OTHER = {"yaml", "p2_siteforms_world"}  # a parser of the pack and the world helpers


def tree() -> ast.Module:
    return ast.parse(DRIVER.read_text(encoding="utf-8"))


def test_the_driver_defines_clauses_with_kinds() -> None:
    found = [
        node
        for node in tree().body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "CLAUSES"
    ]
    assert len(found) == 1 and isinstance(found[0].value, ast.Dict)
    keys = [k.value for k in found[0].value.keys if isinstance(k, ast.Constant)]
    assert keys == ["kinds"]


def test_the_driver_imports_only_the_world_helpers() -> None:
    modules: set[str] = set()
    for node in ast.walk(tree()):
        if isinstance(node, ast.Import):
            modules |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            modules.add(node.module.split(".")[0])
    assert modules <= STANDARD | OTHER, sorted(modules - STANDARD - OTHER)
    assert "p2_siteforms_world" in modules
    assert not [m for m in modules if m.startswith(("tl_", "dev"))]


def test_the_helpers_it_takes_are_exported_by_the_world_module() -> None:
    world = ast.parse((DEMOS / "p2_siteforms_world.py").read_text(encoding="utf-8"))
    exported: set[str] = set()
    for node in world.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets
        ):
            exported = {str(e.value) for e in ast.walk(node.value) if isinstance(e, ast.Constant)}
    taken = {
        a.name
        for node in tree().body
        if isinstance(node, ast.ImportFrom) and node.module == "p2_siteforms_world"
        for a in node.names
    }
    assert taken and taken <= exported
