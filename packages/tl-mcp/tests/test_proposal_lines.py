"""Every agent proposal shows the program's own line first (P2-RT2A S12).

A guard over the source tree: no call of ``proposals.submit`` or ``proposals.propose`` takes a
summary that is not made by ``program_summary``, so a new module cannot bring the fault back. The
line of each tool family is tested beside that tool."""

from __future__ import annotations

import ast
import asyncio
from pathlib import Path

import pytest
from tl_core.services import proposals
from tl_core.services.errors import InvalidProposalError
from tl_testkit.mcp.mcp_harness import McpHarness

PACKAGES = Path(__file__).resolve().parents[2]
#: The models viewer tool keeps the old form until the viewer work (DEFERRED row).
EXCEPTION = "tl-modules/models/src/tl_mod_models/tools.py"
#: The helper's own module: ``submit`` hands its argument to ``propose``.
HOME = "tl-core/src/tl_core/services/proposals.py"


#: The names of the agent's own text: none may stand in the line handed to the helper.
AGENT_TEXT = "summary"
FILES = ("submit", "propose")
SERVICE = "tl_core.services.proposals"


def _helped(value: ast.expr) -> bool:
    return isinstance(value, ast.Call) and ast.unparse(value.func).endswith("program_summary")


def _names_agent_text(node: ast.AST) -> bool:
    return any(
        (isinstance(x, ast.Name) and x.id == AGENT_TEXT)
        or (isinstance(x, ast.Attribute) and x.attr == AGENT_TEXT)
        for x in ast.walk(node)
    )


def unhelped(source: str) -> list[int]:
    """The lines that file a proposal past the helper: a ``submit`` or ``propose`` whose
    ``summary`` is neither a literal nor a ``program_summary`` call, the service's ``submit`` or
    ``propose`` taken as a value, or the agent's text inside the helper's line."""
    tree = ast.parse(source)
    modules = {"proposals", SERVICE}  # what the service module is called here
    bare: set[str] = set()  # what its functions are called here
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules |= {a.asname for a in node.names if a.name == SERVICE and a.asname}
        elif isinstance(node, ast.ImportFrom) and node.module == "tl_core.services":
            modules |= {a.asname or a.name for a in node.names if a.name == "proposals"}
        elif isinstance(node, ast.ImportFrom) and node.module == SERVICE:
            bare |= {a.asname or a.name for a in node.names if a.name in FILES}
    called = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}

    def of_service(node: ast.AST) -> bool:
        if isinstance(node, ast.Attribute):
            return node.attr in FILES and ast.unparse(node.value) in modules
        return isinstance(node, ast.Name) and node.id in bare

    found: list[int] = []
    for node in ast.walk(tree):
        if of_service(node) and id(node) not in called:
            found.append(node.lineno)  # type: ignore[attr-defined]
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = ast.unparse(func)
        if name.endswith("program_summary"):
            line = [*node.args[:1], *(k.value for k in node.keywords if k.arg == "line")]
            if any(map(_names_agent_text, line)):
                found.append(node.lineno)
        said = next((k.value for k in node.keywords if k.arg == "summary"), None)
        files = of_service(func) or (isinstance(func, ast.Attribute) and func.attr in FILES)
        if files and (said is not None or of_service(func)):
            if said is None or not (_helped(said) or isinstance(said, ast.Constant)):
                found.append(node.lineno)
    return sorted(set(found))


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
        "from tl_core.services import proposals as props\nprops.submit(f, summary=said)",
        "import tl_core.services.proposals as p\np.submit(f, summary=said)",
        "file = proposals.submit\nfile(f, summary=said)",
        "proposals.submit(f, summary=proposals.program_summary([summary or 'x'], None))",
        "proposals.submit(f, summary=proposals.program_summary([f'{summary}'], summary))",
    ],
)
def test_the_guard_sees_each_way_past_the_helper(call: str) -> None:
    assert unhelped(call)


@pytest.mark.parametrize(
    "call",
    [
        "proposals.submit(f, summary=proposals.program_summary(line, summary))",
        "pool.submit(work, 1)",
    ],
)
def test_the_guard_lets_the_helper_and_other_submits_be(call: str) -> None:
    assert unhelped(call) == []


def test_a_name_is_never_cut_a_filing_that_does_not_fit_is_refused() -> None:
    # F1: a name with a space is quoted as a plain str, which the helper never shortens
    assert proposals.named("A 1") == '"A 1"'
    assert isinstance(proposals.named("Material received"), str)
    tags: list[str | proposals.Free] = [proposals.named(f"T {n}") for n in range(3)]
    assert proposals.program_summary(tags, None) == '"T 0""T 1""T 2"'
    long = [proposals.named("Material received")] * 20
    with pytest.raises(InvalidProposalError):
        proposals.program_summary(long, None)


def test_a_look_alike_double_quote_is_shown_as_a_single_one() -> None:
    marks = "\u201c\u201d\u201e\u201f\u2033\u2036\u301d\u301e\u301f\uff02\u02ba\u02dd\u3003"
    said = proposals.program_summary([proposals.quoted(f"a{marks}b")], None)
    assert said == f'"a{"'" * len(marks)}b"'


#: The tools whose keys or names must all fit the line, and those filed against a version.
ALL_NAMED = (
    "create_record",
    "update_psets",
    "propose_dispatch",
    "propose_progress",
    "propose_iwp_scope",
    "propose_members",
    "propose_requisition",
    "propose_triage",
    "propose_assignment_offer",
    "propose_traveler",
)
IN_PARTS = ("update_psets", "propose_progress")


def test_each_tool_whose_names_must_fit_says_so(tmp_path: Path) -> None:
    env = McpHarness.build(tmp_path)
    try:
        listed = {t.name: t for t in asyncio.run(env.server.list_tools())}
    finally:
        env.close()
    for name in ALL_NAMED:
        said = " ".join((listed[name].description or "").split())
        assert "must fit in 300 characters together" in said, name
        assert "propose less at once" in said, name
        assert ("after the first is accepted" in said) is (name in IN_PARTS), name


def test_a_value_is_bare_only_when_it_has_the_shape_of_a_key() -> None:
    assert proposals.named("P123-REC-0001") == "P123-REC-0001"
    assert proposals.named("A1, level 9") == '"A1, level 9"'
    assert proposals.quoted(False) == "false"
    assert proposals.quoted([1, 2]) == "[1, 2]"  # numbers are never cut
    assert proposals.quoted(["a"]) == proposals.Free('["a"]')
    assert proposals.program_summary(["x ", proposals.Free("a\u202eb\tc")], None) == "x a\\u202eb c"
