"""The pure route module (P2-RT1 S1): the hash, the ``when`` check, the steps."""

from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any

import yaml
from tl_core.routes import (
    BUILT_KEYS,
    RouteDef,
    StepConfig,
    condition_problems,
    configure_steps,
    route_hash,
)
from tl_schema.registry import load_package, parse_package

REPO = Path(__file__).resolve().parents[3]
PACKAGE = REPO / "schema" / "fixtures" / "packages" / "co.acme.routes@1.0.0.yaml"
COLD = "psets.site.cold_weather"


def _leaf(q: str = "qty", **op: Any) -> dict[str, Any]:
    return {"q": q, **(op or {"gte": 1})}


def _route(steps: list[dict[str, Any]]) -> RouteDef:
    data = {
        "package": "co.acme.routes",
        "version": "1.0.0",
        "kind": "company",
        "description": "Routes under test.",
        "routes": [
            {
                "id": "r1",
                "version": 1,
                "title": "Route",
                "applies_to": {"record_type": "awp.ScopeItem"},
                "dial": "controlled",
                "steps": steps,
            }
        ],
    }
    return parse_package(yaml.safe_dump(data), source="t").routes[0]


def _step(key: str, **extra: Any) -> dict[str, Any]:
    return {"key": key, "name": key.title(), "instruction": f"Do {key}.", **extra}


def _shipped() -> RouteDef:
    return load_package(PACKAGE).routes[0]


# ---- BUILT_KEYS ------------------------------------------------------------------------------


def test_the_built_keys_are_those_of_rt1_and_sign() -> None:
    assert sorted(BUILT_KEYS) == sorted(
        ["after", "gate", "when", "evidence", "inspection", "credit", "quantity", "sign"]
    )


# ---- the check of a when ---------------------------------------------------------------------


def test_a_leaf_naming_a_subject_field_or_a_pset_value_is_sound() -> None:
    assert condition_problems({"q": COLD, "is": True}, label="s") == []
    assert condition_problems({"q": "commodity", "in": ["concrete", "steel"]}, label="s") == []
    assert condition_problems({"q": "qty", "gte": 10}, label="s") == []
    assert condition_problems({"q": "uom", "answered": True}, label="s") == []


def _nest(depth: int) -> dict[str, Any]:
    node: dict[str, Any] = _leaf()
    for i in range(depth):
        node = {"all": [node]} if i % 2 == 0 else {"not": node}
    return node


def test_a_condition_nested_to_depth_3_passes_and_depth_4_fails() -> None:
    assert condition_problems(_nest(3), label="s") == []
    problems = condition_problems(_nest(4), label="s")
    assert len(problems) == 1 and "nested deeper than 3" in problems[0]


def test_a_leaf_with_two_operators_fails() -> None:
    problems = condition_problems({"q": "qty", "gte": 1, "lte": 5}, label="s")
    assert problems == ["s: when leaf must be q plus exactly one operator"]


def test_a_leaf_name_with_a_space_a_capital_or_a_hyphen_fails() -> None:
    for name in ("two words", "Qty", "psets.Site.x", "psets.site.cold-weather", "", "1x", "a" * 65):
        problems = condition_problems({"q": name, "is": 1}, label="s")
        assert problems == ["s: when must name a subject field or a psets.<pset>.<prop> value"], (
            name
        )


def test_a_leaf_name_may_have_up_to_four_parts() -> None:
    assert condition_problems({"q": "a.b.c.d", "is": 1}, label="s") == []
    assert condition_problems({"q": "a.b.c.d.e", "is": 1}, label="s") != []


def test_a_condition_that_is_not_an_object_or_has_a_bad_value_fails() -> None:
    assert condition_problems("yes", label="s") == ["s: when node must be an object"]
    assert condition_problems({"q": "qty", "gte": "many"}, label="s") != []
    assert condition_problems({"all": []}, label="s") != []
    assert all(
        "visible_when" not in p for p in condition_problems({"q": "x y", "in": []}, label="s")
    )


# ---- configure_steps -------------------------------------------------------------------------


def _cold_route() -> RouteDef:
    return _route(
        [
            _step("a"),
            _step("b", when={"q": COLD, "is": True}),
            _step("c", when={"all": [_leaf("qty", gte=10), {"not": {"q": "uom", "is": "ea"}}]}),
            _step("d"),
        ]
    )


def test_a_step_without_a_when_is_included() -> None:
    assert configure_steps(_route([_step("a")]), {}) == [StepConfig("a", True, None)]


def test_a_step_whose_condition_holds_is_included() -> None:
    got = configure_steps(_cold_route(), {COLD: True, "qty": 12, "uom": "m3"})
    assert [(c.key, c.included, c.reason) for c in got] == [
        ("a", True, None),
        ("b", True, None),
        ("c", True, None),
        ("d", True, None),
    ]


def test_a_step_whose_condition_fails_is_excluded_with_its_reason() -> None:
    got = configure_steps(_cold_route(), {COLD: False, "qty": 12, "uom": "ea"})
    assert got[1] == StepConfig("b", False, "when: psets.site.cold_weather is true")
    assert got[2] == StepConfig("c", False, 'when: all(qty gte 10, not(uom is "ea"))')
    assert got[0].included and got[3].included


def test_a_missing_value_makes_the_leaf_false() -> None:
    got = configure_steps(_cold_route(), {})
    assert [c.included for c in got] == [True, False, False, True]
    # a negation of a missing value holds: not(false)
    only_not = _route([_step("n", when={"not": {"q": "uom", "is": "ea"}})])
    assert configure_steps(only_not, {})[0].included is True


def test_the_values_are_never_changed() -> None:
    values = {COLD: True, "qty": 12, "uom": "m3"}
    before = copy.deepcopy(values)
    configure_steps(_cold_route(), values)
    assert values == before


def test_the_steps_come_back_in_file_order() -> None:
    route = _cold_route()
    assert [c.key for c in configure_steps(route, {})] == [s.key for s in route.steps]


def test_a_long_condition_is_cut_in_the_reason() -> None:
    wide = {"all": [_leaf(f"field_{i}", gte=10_000 + i) for i in range(8)]}
    reason = configure_steps(_route([_step("w", when=wide)]), {})[0].reason
    assert reason is not None and len(reason) <= len("when: ") + 120 and reason.endswith("...")


def test_the_shipped_route_leaves_out_cold_weather_protection_unless_it_is_cold() -> None:
    route = _shipped()
    warm = configure_steps(route, {COLD: False})
    cold = configure_steps(route, {COLD: True})
    assert [c.key for c in warm if not c.included] == ["cold-weather-protection"]
    assert all(c.included for c in cold)


# ---- route_hash ------------------------------------------------------------------------------


def test_the_hash_is_64_hex_and_stable() -> None:
    first = route_hash(_shipped())
    assert re.fullmatch(r"[0-9a-f]{64}", first)
    assert route_hash(_shipped()) == first


def test_the_hash_does_not_depend_on_key_order() -> None:
    a = _route([_step("a", when={"q": COLD, "is": True})])
    b = _route([_step("a", when={"is": True, "q": COLD})])
    assert route_hash(a) == route_hash(b)


def test_the_hash_survives_a_round_trip_through_yaml() -> None:
    route = _shipped()
    again = RouteDef.model_validate(yaml.safe_load(yaml.safe_dump(route.model_dump(mode="json"))))
    assert route_hash(again) == route_hash(route)
    reordered = yaml.safe_dump(route.model_dump(mode="json"), sort_keys=True)
    assert route_hash(RouteDef.model_validate(yaml.safe_load(reordered))) == route_hash(route)


def test_the_hash_changes_with_one_instruction_character() -> None:
    steps = [_step("a")]
    changed = [{**_step("a"), "instruction": "Do a!"}]
    assert route_hash(_route(steps)) != route_hash(_route(changed))


def test_the_hash_changes_with_the_version_and_a_default_made_explicit_does_not() -> None:
    base = _route([_step("a")])
    assert route_hash(base) == route_hash(_route([_step("a", after=[], gate=False)]))
    bumped = base.model_copy(update={"version": 2})
    assert route_hash(bumped) != route_hash(base)


def test_a_route_with_no_subtype_hashes_as_before_and_a_subtype_moves_the_hash() -> None:
    base = _route([_step("a")])
    without = base.model_dump(mode="json")
    del without["applies_to"]["subtype"]
    canonical = json.dumps(without, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert route_hash(base) == hashlib.sha256(canonical.encode()).hexdigest()
    narrowed = base.model_copy(
        update={"applies_to": base.applies_to.model_copy(update={"subtype": "rfi.design"})}
    )
    assert route_hash(narrowed) != route_hash(base)


def test_the_hash_of_the_shipped_route_is_frozen() -> None:
    # the format freeze: a change of the grammar or of the canonical form moves this value
    assert (
        route_hash(_shipped()) == "c1a469a67457ee1de86d4914f388e51c18f9024f66ec7ae0119e7e6c869b1900"
    )
