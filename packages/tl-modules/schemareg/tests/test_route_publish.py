"""Publishing a package that carries routes (P2-RT1 S1): the fixture publishes, bad ones do not."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
import yaml
from tl_core import routes
from tl_core.forms import rules
from tl_mod_schemareg.analysis import lint_errors, parse_content
from tl_mod_schemareg.errors import InvalidSchemaPackageError
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.testing import ADMIN, RegistryWorld

REPO = Path(__file__).resolve().parents[4]
FIXTURES = REPO / "schema" / "fixtures"
PACKAGE = FIXTURES / "packages" / "co.acme.routes@1.0.0.yaml"
EVENTS = "SELECT COUNT(*) FROM events"


def _data() -> dict[str, Any]:
    return copy.deepcopy(yaml.safe_load(PACKAGE.read_text(encoding="utf-8")))


def _content(edit: Any = None) -> str:
    data = _data()
    if edit is not None:
        edit(data["routes"][0]["steps"])
    return yaml.safe_dump(data, sort_keys=False)


def _submit_refusal(world: RegistryWorld, content: str) -> tuple[str, int, int]:
    """Draft, analyse, submit; returns the refusal text and the event counts before and after."""
    package_id = world.do(DraftSchemaPackage, content=content).stream_id
    world.do(AnalyseSchemaPackage, package_id=package_id)
    before = int(world.scalar(EVENTS))
    with pytest.raises(InvalidSchemaPackageError) as caught:
        world.do(SubmitSchemaPackage, package_id=package_id)
    return str(caught.value), before, int(world.scalar(EVENTS))


def test_the_fixture_package_publishes(world: RegistryWorld) -> None:
    package_id = world.do(DraftSchemaPackage, content=PACKAGE.read_text(encoding="utf-8")).stream_id
    world.do(AnalyseSchemaPackage, package_id=package_id)
    world.do(SubmitSchemaPackage, package_id=package_id)
    world.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    world.do(PublishSchemaPackage, ADMIN, package_id=package_id)
    row = world.package(package_id)
    assert row.key == "co.acme.routes@1.0.0" and row.state == "Published"
    company = world.provider.effective("company")
    assert "co.acme.routes@1.0.0" in [f"{p.name}@{p.version}" for p in company.packages]


def test_the_fixture_has_no_lint_errors_and_no_when_problems() -> None:
    assert lint_errors(parse_content(PACKAGE.read_text(encoding="utf-8"))) == []


def test_a_cycle_is_refused_and_writes_nothing(world: RegistryWorld) -> None:
    def cycle(steps: list[dict[str, Any]]) -> None:
        by_key = {s["key"]: s for s in steps}
        by_key["formwork"]["after"] = ["cure"]  # cure comes after pour, which follows the gate

    text, before, after = _submit_refusal(world, _content(cycle))
    assert "R003 routes.concrete-pour.v1.steps" in text
    assert "the order of the steps of concrete-pour version 1 has a cycle" in text
    assert before == after


def test_an_unbuilt_key_is_refused_and_writes_nothing(world: RegistryWorld) -> None:
    def labour(steps: list[dict[str, Any]]) -> None:
        steps[1]["labour"] = {"crew": 4}

    text, before, after = _submit_refusal(world, _content(labour))
    assert "R004 routes.concrete-pour.v1.steps.rebar" in text
    assert "step rebar names labour, which is not published yet" in text
    assert before == after


def _issue_route(sign: str, step: str = "rebar") -> str:
    """The fixture's route made one for a kind of issue that owes no ``close``, with ``sign`` on
    ``step``."""
    data = _data()
    route = data["routes"][0]
    route["applies_to"] = {"record_type": "quality.Issue", "subtype": "qsr"}
    next(s for s in route["steps"] if s["key"] == step)["sign"] = sign
    return yaml.safe_dump(data, sort_keys=False)


_NOT_A_WORD = "names a sign word that is not a controller word of its module"


@pytest.mark.parametrize(
    "word",
    ["quality.ncr.teleport", "quality.punch.raise", "route.step.confirm"],
    ids=["unknown", "a user word", "another module's"],
)
def test_a_sign_word_that_is_not_a_controller_word_of_the_module_is_refused(
    world: RegistryWorld, word: str
) -> None:
    text, before, after = _submit_refusal(world, _issue_route(word))
    where = "R008 routes.concrete-pour.v1.steps.rebar.sign"
    assert f"{where}: routes: step rebar {_NOT_A_WORD}" in text
    assert before == after


def test_a_scope_item_route_names_no_sign(world: RegistryWorld) -> None:
    def signed(steps: list[dict[str, Any]]) -> None:
        steps[1]["sign"] = "awp.iwp.signoff"  # a controller word of awp all the same

    text, before, after = _submit_refusal(world, _content(signed))
    assert "R008" in text
    assert "routes: step rebar of a scope item route cannot name sign" in text
    assert before == after


def test_a_step_signed_by_its_inspection_names_no_sign(world: RegistryWorld) -> None:
    content = _issue_route("quality.ncr.disposition", "client-hold")
    text, before, after = _submit_refusal(world, content)
    assert (
        "routes: step client-hold is signed by its inspection's verification and names no sign"
        in text
    )
    assert before == after


@pytest.mark.parametrize("word", ["quality.ncr.disposition", "quality.issue.close"])
def test_a_controller_word_of_the_module_lints_clean(word: str) -> None:
    assert lint_errors(parse_content(_issue_route(word))) == []


def test_a_bad_when_is_refused_and_writes_nothing(world: RegistryWorld) -> None:
    def bad(steps: list[dict[str, Any]]) -> None:
        steps[-1]["when"] = {"q": "psets.Site.Cold Weather", "is": True}

    text, before, after = _submit_refusal(world, _content(bad))
    assert "R007 routes.concrete-pour.v1.steps.cold-weather-protection.when" in text
    assert "when must name a subject field or a psets.<pset>.<prop> value" in text
    assert before == after


def test_a_when_nested_too_deep_is_refused() -> None:
    def deep(steps: list[dict[str, Any]]) -> None:
        leaf: dict[str, Any] = {"q": "qty", "gte": 1}
        node = {"all": [{"any": [{"not": {"all": [leaf]}}]}]}
        steps[-1]["when"] = node

    issues = lint_errors(parse_content(_content(deep)))
    assert [i.rule for i in issues] == ["R007"]
    assert "nested deeper than 3" in issues[0].message


def test_bad_credit_is_refused_at_submit(world: RegistryWorld) -> None:
    def credit(steps: list[dict[str, Any]]) -> None:
        steps[0]["credit"] = {"weight": 16}

    text, before, after = _submit_refusal(world, _content(credit))
    assert "R006" in text and "do not sum to 100" in text
    assert before == after


def test_the_route_names_a_template_and_a_checklist_that_exist() -> None:
    (route,) = parse_content(PACKAGE.read_text(encoding="utf-8")).routes
    forms = [s.evidence for s in route.steps if s.evidence is not None]
    holds = [s.inspection for s in route.steps if s.inspection is not None]
    assert len(forms) == 1 and len(holds) == 1
    template = yaml.safe_load(
        (FIXTURES / "forms" / "templates" / f"{forms[0].form}.yaml").read_text()
    )
    assert forms[0].version == 1  # a fixture template is published as version 1
    assert rules.validate_questions(template["fields"], fmt=template["format_version"]) == []
    checklist = yaml.safe_load(
        (FIXTURES / "quality" / "checklists" / f"{holds[0].checklist}.yaml").read_text()
    )
    assert holds[0].point == "hold" and holds[0].party == "client"
    assert len(checklist["questions"]) <= 8
    assert rules.validate_questions(checklist["questions"]) == []


def test_the_pour_record_has_the_fields_the_step_needs() -> None:
    template = yaml.safe_load(
        (FIXTURES / "forms" / "templates" / "concrete-pour-record.yaml").read_text()
    )
    by_id = {f["id"]: f for f in template["fields"]}
    assert list(by_id) == ["truck_ticket", "slump_mm", "air_pct", "cylinders_taken", "pour_photo"]
    assert by_id["slump_mm"]["unit"] == "mm" and by_id["air_pct"]["unit"] == "%"
    assert (
        by_id["cylinders_taken"]["kind"] == "yes_no_na" and by_id["pour_photo"]["kind"] == "photo"
    )


def test_the_package_is_not_in_the_directory_the_registry_reads() -> None:
    from tl_schema.registry import DEFAULT_SCHEMA_DIR

    assert not list(Path(DEFAULT_SCHEMA_DIR).glob("co.acme.routes@*.yaml"))
    assert routes.BUILT_KEYS  # the re-export is in place


# --- an NCR or CAR route ends in a signed plain "close" -----------------------------------------

_NO_CLOSE = (
    'routes: a route of a nonconformance or a corrective action ends in a signed plain step "close"'
)
_SIGN = "quality.issue.close"


def _ending(*steps: dict[str, Any], subtype: str | None = "ncr") -> str:
    data = _data()
    route = data["routes"][0]
    applies = {"record_type": "quality.Issue"}
    route["applies_to"] = applies if subtype is None else {**applies, "subtype": subtype}
    route["steps"] = [{"name": s["key"], "instruction": "Do it.", **s} for s in steps]
    return yaml.safe_dump(data, sort_keys=False)


_FIX: dict[str, Any] = {"key": "fix"}
_CLOSE: dict[str, Any] = {"key": "close", "after": ["fix"], "sign": _SIGN}
_INSPECTION = {"point": "hold", "checklist": "pre-pour-hold", "party": "client"}

_BAD = {
    "unsigned": (_FIX, {"key": "close", "after": ["fix"]}),
    "closeout": (_FIX, {**_CLOSE, "key": "closeout"}),
    "with an inspection": (_FIX, {"key": "close", "after": ["fix"], "inspection": _INSPECTION}),
    "conditional": (_FIX, {**_CLOSE, "when": {"q": "severity", "in": ["major"]}}),
    "a step after": (_FIX, _CLOSE, {"key": "file", "after": ["close"]}),
    "a step beside": (_FIX, _CLOSE, {"key": "file"}),
    "a step named by nothing": (_FIX, {"key": "close", "sign": _SIGN}),
    "a later gate": (_FIX, _CLOSE, {"key": "file", "gate": True}),
    "a step behind close as a gate": (
        _FIX,
        {"key": "close", "gate": True, "sign": _SIGN},
        {"key": "file"},
    ),
}


@pytest.mark.parametrize("subtype", ["ncr", "car", None])
@pytest.mark.parametrize("shape", list(_BAD))
def test_a_route_that_does_not_end_in_a_signed_close_is_refused(
    shape: str, subtype: str | None
) -> None:
    issues = lint_errors(parse_content(_ending(*_BAD[shape], subtype=subtype)))
    assert ("R008", _NO_CLOSE) in [(i.rule, i.message) for i in issues]


def test_an_unsigned_route_is_refused_at_submit(world: RegistryWorld) -> None:
    text, before, after = _submit_refusal(world, _ending(*_BAD["unsigned"]))
    assert f"R008 routes.concrete-pour.v1.steps: {_NO_CLOSE}" in text
    assert before == after


@pytest.mark.parametrize(
    "steps",
    [
        (_FIX, _CLOSE),
        (_FIX, {"key": "close", "gate": True, "sign": _SIGN}),
        ({"key": "agree", "gate": True}, {"key": "fix"}, _CLOSE),
    ],
    ids=["after", "close is a gate", "behind an earlier gate"],
)
def test_a_route_that_ends_in_a_signed_close_passes(steps: tuple[dict[str, Any], ...]) -> None:
    assert lint_errors(parse_content(_ending(*steps))) == []


def test_another_kind_of_issue_owes_no_close() -> None:
    assert lint_errors(parse_content(_ending(_FIX, subtype="deficiency"))) == []


def test_the_provided_quality_routes_pass() -> None:
    path = REPO / "docs/tickets/P2-QUAL/provided/co.acme.quality-routes@1.0.0.yaml"
    assert lint_errors(parse_content(path.read_text(encoding="utf-8"))) == []
