"""The demo driver of clause 5 (``dev/demos/p2_siteforms_c05_permit.py``), read as text, never run
here: it defines ``CLAUSES`` with the clause ``permit`` and the legs ``leg_u2b`` and
``leg_msg_permit`` (S7: a permit by text) and ``leg_web_stage`` (S9), imports only the world helpers
of the demo and the confirm driver of clause 6, and no longer says the message legs are open."""

from __future__ import annotations

import ast
from pathlib import Path

DEMOS = Path(__file__).resolve().parents[4] / "dev" / "demos"
DRIVER = DEMOS / "p2_siteforms_c05_permit.py"
STANDARD = {"__future__", "collections", "datetime", "typing"}
OTHER = {"p2_siteforms_world", "p2_field_world", "p2_siteforms_c06_confirm"}


def tree() -> ast.Module:
    return ast.parse(DRIVER.read_text(encoding="utf-8"))


def test_the_driver_defines_clauses_with_permit_and_one_leg_for_this_unit() -> None:
    found = [
        node
        for node in tree().body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "CLAUSES"
    ]
    assert len(found) == 1 and isinstance(found[0].value, ast.Dict)
    keys = [k.value for k in found[0].value.keys if isinstance(k, ast.Constant)]
    assert keys == ["permit"]
    legs = [
        n.name for n in tree().body if isinstance(n, ast.FunctionDef) and n.name.startswith("leg_")
    ]
    # S7 added the message leg; S9 adds the sign-on page in a browser
    assert legs == ["leg_u2b", "leg_msg_permit", "leg_web_stage"]


def test_the_driver_imports_only_the_world_helpers() -> None:
    modules: set[str] = set()
    for node in ast.walk(tree()):
        if isinstance(node, ast.Import):
            modules |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            modules.add(node.module.split(".")[0])
    assert modules <= STANDARD | OTHER, sorted(modules - STANDARD - OTHER)
    assert "p2_siteforms_world" in modules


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


def test_the_result_no_longer_says_the_message_legs_are_open() -> None:
    assert "the message legs are U4b2's" not in DRIVER.read_text(encoding="utf-8")


def test_every_command_it_sends_is_a_command_of_the_module() -> None:
    from tl_mod_permits.module import COMMANDS

    known = {c.model.__name__ for c in COMMANDS}
    sent = {
        node.args[0].value
        for node in ast.walk(tree())
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in ("ok", "command")
        and node.args
        and isinstance(node.args[0], ast.Constant)
    }
    assert {"RequestPermit", "SignOnPermit", "HandBackPermit", "ClosePermit"} <= sent
    assert sent - {"RecordGasTest"} <= known and "RecordGasTest" in known
