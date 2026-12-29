"""The route format as package content (P2-RT1 S1): the section, its caps, R001 to R006."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
import yaml
from tl_schema.lint import lint_documents
from tl_schema.packages import BUILT_KEYS, UNBUILT_KEYS, PackageDoc, StepDef
from tl_schema.registry import PackageError, load_package, parse_package

REPO = Path(__file__).resolve().parents[3]
PACKAGE = REPO / "schema" / "fixtures" / "packages" / "co.acme.routes@1.0.0.yaml"


def _step(key: str, **extra: Any) -> dict[str, Any]:
    return {"key": key, "name": key.title(), "instruction": f"Do {key}.", **extra}


def _route(steps: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    return {
        "id": "r1",
        "version": 1,
        "title": "Route under test",
        "applies_to": {"record_type": "awp.ScopeItem"},
        "dial": "controlled",
        "steps": steps,
        **extra,
    }


def _text(routes: list[dict[str, Any]]) -> str:
    return yaml.safe_dump(
        {
            "package": "co.acme.routes",
            "version": "1.0.0",
            "kind": "company",
            "description": "Routes under test.",
            "routes": routes,
        }
    )


def _doc(steps: list[dict[str, Any]], **extra: Any) -> PackageDoc:
    return parse_package(_text([_route(steps, **extra)]), source="t")


def _errors(doc: PackageDoc) -> list[tuple[str, str]]:
    return [(i.rule, i.message) for i in lint_documents([doc]) if i.severity == "error"]


def _rules(doc: PackageDoc) -> list[str]:
    return [rule for rule, _ in _errors(doc)]


def test_the_shipped_package_loads_and_lints_clean() -> None:
    doc = load_package(PACKAGE)
    assert _errors(doc) == []
    (route,) = doc.routes
    assert (route.id, route.version, route.dial) == ("concrete-pour", 1, "controlled")
    assert route.applies_to.record_type == "awp.ScopeItem"
    assert route.applies_to.commodity == "concrete"
    keys = [s.key for s in route.steps]
    assert keys == [
        "formwork",
        "rebar",
        "embeds",
        "client-hold",
        "pour",
        "cure",
        "cold-weather-protection",
    ]
    assert sum(s.credit.weight for s in route.steps if s.credit) == 100
    hold = route.steps[3]
    assert hold.gate and hold.inspection is not None and hold.inspection.point == "hold"
    assert route.steps[4].after == ["client-hold"]


def test_the_key_lists_and_the_model_agree() -> None:
    fields = set(StepDef.model_fields)
    assert fields == {"key", "name", "instruction", *BUILT_KEYS, *UNBUILT_KEYS}
    assert len(BUILT_KEYS) == 8 and len(UNBUILT_KEYS) == 6
    assert not set(BUILT_KEYS) & set(UNBUILT_KEYS)


def test_a_package_without_the_section_is_unchanged() -> None:
    doc = parse_package(_text([]).replace("routes: []\n", ""), source="t")
    assert doc.routes == [] and _errors(doc) == []


def test_r001_a_step_key_used_twice() -> None:
    doc = _doc([_step("a"), _step("a")])
    assert _errors(doc)[0] == ("R001", "routes: step key a is repeated in r1 version 1")


def test_r002_after_names_an_unknown_step() -> None:
    doc = _doc([_step("a", after=["zzz"])])
    assert _errors(doc) == [("R002", "routes: step a comes after unknown zzz")]


def test_r002_after_names_the_step_itself() -> None:
    doc = _doc([_step("a", after=["a"])])
    assert _errors(doc) == [("R002", "routes: step a cannot come after itself")]


def test_r003_a_cycle_of_three() -> None:
    doc = _doc([_step("a", after=["c"]), _step("b", after=["a"]), _step("c", after=["b"])])
    assert _errors(doc) == [("R003", "routes: the order of the steps of r1 version 1 has a cycle")]


def test_r003_a_gate_counts_as_after_every_earlier_step() -> None:
    # x is listed before the gate, so the gate comes after x; x after the gate closes a cycle
    doc = _doc([_step("x", after=["g"]), _step("g", gate=True)])
    assert _rules(doc) == ["R003"]
    # the same two steps the other way round are fine
    assert _errors(_doc([_step("g", gate=True), _step("x", after=["g"])])) == []


def test_r003_a_gate_with_no_earlier_step_is_allowed() -> None:
    assert _errors(_doc([_step("g", gate=True), _step("x")])) == []


def test_r003_a_gate_after_a_cycle_listed_later_is_still_a_cycle() -> None:
    steps = [_step("g", gate=True), _step("a", after=["b"]), _step("b", after=["a"])]
    assert _rules(_doc(steps)) == ["R003"]


def test_a_diamond_is_not_a_cycle() -> None:
    steps = [
        _step("a"),
        _step("b", after=["a"]),
        _step("c", after=["a"]),
        _step("d", after=["b", "c"]),
    ]
    assert _errors(_doc(steps)) == []


_OPAQUE = {
    "material": {"item": "cement"},
    "labour": {"crew": 4},
    "tools": {"kit": ["vibrator"]},
    "documents": {"need": ["permit"]},
    "on_reject": {"go_to": "a"},
    "dial": {"level": "strict"},
}


@pytest.mark.parametrize("name", UNBUILT_KEYS)
def test_r004_each_unbuilt_key_is_refused_by_name(name: str) -> None:
    doc = _doc([_step("a", **{name: _OPAQUE[name]})])
    errors = _errors(doc)
    assert [r for r, _ in errors] == ["R004"]
    assert "step a" in errors[0][1] and "not published yet" in errors[0][1]
    if name != "dial":
        assert name in errors[0][1]


def test_sign_is_built_and_takes_one_word() -> None:
    assert _errors(_doc([_step("a", sign="quality.issue.close")])) == []
    for bad in ({"word": "quality.issue.close"}, "quality", "Quality.close", "quality.", "a.b c"):
        with pytest.raises(PackageError):
            _doc([_step("a", sign=bad)])


def test_r004_the_cases_cover_every_unbuilt_key() -> None:
    assert set(_OPAQUE) == set(UNBUILT_KEYS)


@pytest.mark.parametrize("dial", ["guide", "strict"])
def test_r005_only_the_controlled_dial_is_published(dial: str) -> None:
    doc = _doc([_step("a")], dial=dial)
    assert _errors(doc) == [("R005", f"routes: dial {dial} is not published yet in r1 version 1")]


def test_a_dial_outside_the_grammar_is_refused_by_the_model() -> None:
    with pytest.raises(PackageError):
        _doc([_step("a")], dial="lax")


@pytest.mark.parametrize(("second", "ok"), [(60, False), (40, True), (41, False), (39, False)])
def test_r006_the_weights_sum_to_exactly_100(second: int, ok: bool) -> None:
    steps = [_step("a", credit={"weight": 60}), _step("b", credit={"weight": second})]
    assert (_errors(_doc(steps)) == []) is ok


def test_r006_weights_of_99_and_101_are_refused_with_the_fixed_text() -> None:
    for weights in ([99], [50, 51]):
        steps = [_step(f"s{i}", credit={"weight": w}) for i, w in enumerate(weights)]
        assert _errors(_doc(steps)) == [
            ("R006", "routes: credit weights of r1 version 1 do not sum to 100")
        ]


def test_r006_no_credit_at_all_is_allowed() -> None:
    assert _errors(_doc([_step("a"), _step("b")])) == []


def test_r006_by_quantity_needs_a_quantity_on_the_step() -> None:
    bad = _doc([_step("a", credit={"weight": 100, "by_quantity": True})])
    assert _errors(bad) == [("R006", "routes: step a credits by quantity but has no quantity")]
    good = _doc([_step("a", credit={"weight": 100, "by_quantity": True}, quantity={"unit": "m3"})])
    assert _errors(good) == []


def test_an_unknown_key_on_a_step_is_refused_by_the_model() -> None:
    with pytest.raises(PackageError):
        _doc([_step("a", colour="red")])
    with pytest.raises(PackageError):
        _doc([_step("a")], extra=1)


def test_a_step_may_not_have_both_after_and_gate() -> None:
    with pytest.raises(PackageError):
        _doc([_step("a"), _step("b", after=["a"], gate=True)])


def test_the_same_route_version_twice_is_refused_but_two_versions_are_fine() -> None:
    one = _route([_step("a")])
    with pytest.raises(PackageError):
        parse_package(_text([one, copy.deepcopy(one)]), source="t")
    parse_package(_text([one, {**copy.deepcopy(one), "version": 2}]), source="t")


def test_caps_routes_steps_and_text() -> None:
    routes = [{**_route([_step("a")]), "id": f"r{i}"} for i in range(21)]
    with pytest.raises(PackageError):
        parse_package(_text(routes), source="t")
    parse_package(_text(routes[:20]), source="t")
    many = [_step(f"s{i}") for i in range(41)]
    with pytest.raises(PackageError):
        _doc(many)
    _doc(many[:40])
    with pytest.raises(PackageError):
        _doc([{**_step("a"), "name": "n" * 301}])
    _doc([{**_step("a"), "name": "n" * 300}])
    with pytest.raises(PackageError):
        _doc([{**_step("a"), "instruction": "i" * 1001}])
    _doc([{**_step("a"), "instruction": "i" * 1000}])


@pytest.mark.parametrize(
    "bad",
    [
        {"key": "A"},
        {"key": "has space"},
        {"name": ""},
        {"name": "a‮b"},
        {"instruction": "a\x00b"},
        {"evidence": {"form": "f", "version": 0}},
        {"evidence": {"form": "f", "version": 1, "min_photos": 11}},
        {"inspection": {"point": "stare", "checklist": "c", "party": "client"}},
        {"inspection": {"point": "hold", "checklist": "c", "party": "neighbour"}},
        {"credit": {"weight": 0}},
        {"credit": {"weight": 101}},
        {"quantity": {"unit": "two words"}},
    ],
)
def test_malformed_step_values_are_refused(bad: dict[str, Any]) -> None:
    with pytest.raises(PackageError):
        _doc([{**_step("a"), **bad}])


def test_an_instruction_may_run_over_lines() -> None:
    doc = _doc([{**_step("a"), "instruction": "First.\nSecond.\n\tThird."}])
    assert doc.routes[0].steps[0].instruction == "First.\nSecond.\n\tThird."


def test_defaults() -> None:
    step = _doc([_step("a")]).routes[0].steps[0]
    assert (step.after, step.gate, step.when, step.credit) == ([], False, None, None)
    ev = _doc([_step("a", evidence={"form": "f", "version": 1})]).routes[0].steps[0].evidence
    assert ev is not None and ev.min_photos == 0 and ev.reading is None


def _applies(**keys: str) -> PackageDoc:
    return _doc([_step("a")], applies_to={"record_type": "demo.Thing", **keys})


@pytest.mark.parametrize("subtype", ["rfi", "rfi.design", "a" * 32 + "." + "b" * 32])
def test_applies_to_takes_a_subtype_with_at_most_one_dot(subtype: str) -> None:
    assert _applies(subtype=subtype).routes[0].applies_to.subtype == subtype


@pytest.mark.parametrize(
    "subtype",
    ["", "Rfi", "NCR", "rfi.", ".rfi", "a.b.c", "1a", "a" * 33, "a." + "b" * 33, "a b", "rfi\n"],
)
def test_a_subtype_of_another_shape_is_refused(subtype: str) -> None:
    with pytest.raises(PackageError, match="must be a lower case code"):
        _applies(subtype=subtype)


@pytest.mark.parametrize("subtype", ["ControlValve", "pump_2", "P" * 128])
def test_the_subtype_of_a_tag_is_a_class_code(subtype: str) -> None:
    doc = _applies(record_type="engineering.Tag", subtype=subtype)
    assert doc.routes[0].applies_to.subtype == subtype


@pytest.mark.parametrize("subtype", ["", "Control.Valve", "Control-Valve", "2Pump", "P" * 129])
def test_a_tag_subtype_no_class_can_have_is_refused(subtype: str) -> None:
    with pytest.raises(PackageError, match="must be a tag class code"):
        _applies(record_type="engineering.Tag", subtype=subtype)


def test_a_route_names_a_commodity_or_a_subtype_not_both() -> None:
    assert _applies().routes[0].applies_to.subtype is None
    with pytest.raises(PackageError, match="commodity or a subtype, not both"):
        _applies(commodity="concrete", subtype="rfi")
