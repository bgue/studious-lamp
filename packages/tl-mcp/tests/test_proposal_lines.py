"""Every agent proposal shows the program's own line first (P2-RT2A S12).

A guard over the source tree: no call of ``proposals.submit`` or ``proposals.propose`` takes a
summary that is not made by ``program_summary``, so a new module cannot bring the fault back. The
line of each tool family is tested beside that tool."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from tl_core.services import proposals

PACKAGES = Path(__file__).resolve().parents[2]
#: The models viewer tool keeps the old form until the viewer work (DEFERRED row).
EXCEPTION = "tl-modules/models/src/tl_mod_models/tools.py"
#: The helper's own module: ``submit`` hands its argument to ``propose``.
HOME = "tl-core/src/tl_core/services/proposals.py"


def unhelped(source: str) -> list[int]:
    """The lines of the calls that file a proposal with a summary that is neither a literal nor a
    ``program_summary`` call."""
    tree = ast.parse(source)
    bare = {
        alias.asname or alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "tl_core.services.proposals"
        for alias in node.names
        if alias.name in ("submit", "propose")
    }
    found: list[int] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Attribute):
            files = func.attr in ("submit", "propose") and ast.unparse(func.value).endswith(
                "proposals"
            )
        else:
            files = isinstance(func, ast.Name) and func.id in bare
        if not files:
            continue
        said = next((k.value for k in node.keywords if k.arg == "summary"), None)
        helped = isinstance(said, ast.Call) and ast.unparse(said.func).endswith("program_summary")
        if not (helped or isinstance(said, ast.Constant)):
            found.append(node.lineno)
    return found


def test_no_source_file_files_a_summary_without_the_helper() -> None:
    files = [p for p in PACKAGES.glob("**/src/**/*.py") if ".venv" not in p.parts]
    names = {p.relative_to(PACKAGES).as_posix() for p in files}
    assert {EXCEPTION, HOME, "tl-mcp/src/tl_mcp/write_tools.py"} <= names
    found = {
        name: lines
        for p in files
        if (name := p.relative_to(PACKAGES).as_posix()) not in (EXCEPTION, HOME)
        and (lines := unhelped(p.read_text(encoding="utf-8")))
    }
    assert found == {}
    assert unhelped((PACKAGES / EXCEPTION).read_text(encoding="utf-8"))  # still the old form


@pytest.mark.parametrize(
    "call",
    [
        "proposals.submit(f, summary=summary)",
        "proposals.submit(f, summary=summary or 'x')",
        "proposals.propose(uow, summary=f'{line}')",
        "proposals.submit(f, **kwargs)",
        "from tl_core.services.proposals import submit as file\nfile(f, summary=said)",
    ],
)
def test_the_guard_sees_each_way_past_the_helper(call: str) -> None:
    assert unhelped(call)


def test_a_value_is_bare_only_when_it_has_the_shape_of_a_key() -> None:
    assert proposals.named("P123-REC-0001") == "P123-REC-0001"
    assert proposals.named("A1, level 9") == proposals.Free('"A1, level 9"')
    assert proposals.quoted(False) == "false"
    assert proposals.quoted([1, 2]) == "[1, 2]"  # numbers are never cut
    assert proposals.quoted(["a"]) == proposals.Free('["a"]')
    assert proposals.program_summary(["x ", proposals.Free("a\u202eb\tc")], None) == "x a\\u202eb c"
