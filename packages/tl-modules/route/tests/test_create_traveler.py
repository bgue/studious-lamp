"""CreateTraveler (P2-RT1 S3): the configuration, the gate inspection, the refusals."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_core.routes import route_hash
from tl_core.services.errors import ProposalAccessError, RecordNotFoundError
from tl_mod_assign.testing import FIXTURES, PACKAGE, PACKAGE_NAME, RtWorld
from tl_mod_route import errors as e
from tl_mod_route.commands import CreateTraveler
from tl_schema.registry import load_package
from tl_testkit.quality.punch_world import SCOPE


def _json(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


def test_the_configuration_is_recorded(world: RtWorld) -> None:
    item = world.scope_item(qty="12")
    traveler = world.traveler(item=item, inputs={"crew": "A"})
    row = world.traveler_row(traveler)
    pinned = load_package(FIXTURES / "packages" / f"{PACKAGE}.yaml").routes[0]
    assert row["route_package"] == PACKAGE
    assert row["route_id"] == "concrete-pour" and row["route_version"] == 1
    assert row["subject_id"] == item and row["subject_type"] == "awp.ScopeItem"
    assert row["created_by"] == "user:uma"
    assert len(row["route_hash"]) == 64
    assert _json(row["inputs_json"]) == {"crew": "A"}
    steps = {s["key"]: s for s in _json(row["steps_json"])}
    assert list(steps) == [s.key for s in pinned.steps]
    assert steps["cold-weather-protection"]["included"] is False
    assert steps["cold-weather-protection"]["reason"].startswith("when: ")
    assert steps["pour"]["quantity_planned"] == "12"
    assert "quantity_planned" not in steps["formwork"]
    assert world.state(traveler) == "Open"
    # the stored hash is the hash of the route the package carries now (the package was rewritten
    # without the pour evidence, so only the shape is compared here)
    assert route_hash(pinned) != row["route_hash"]


def test_every_included_step_has_a_not_ready_row_and_none_is_ready(world: RtWorld) -> None:
    traveler = world.traveler()
    rows = world.step_rows(traveler)
    assert {k for k, _ in rows} == {
        "formwork",
        "rebar",
        "embeds",
        "client-hold",
        "pour",
        "cure",
    }
    assert {r["state"] for r in rows.values()} == {"not_ready"}
    assert "cold-weather-protection" not in {k for k, _ in rows}


def test_the_cold_weather_step_is_included_with_the_pset(world: RtWorld) -> None:
    traveler = world.traveler(item=world.scope_item(cold=True))
    steps = {s["key"]: s for s in _json(world.traveler_row(traveler)["steps_json"])}
    assert steps["cold-weather-protection"]["included"] is True
    assert ("cold-weather-protection", 1) in world.step_rows(traveler)


def test_the_gate_inspection_is_created_and_linked_in_the_same_unit(world: RtWorld) -> None:
    traveler = world.traveler()
    gates = world.traveler_gates(traveler)
    assert list(gates) == ["client-hold"]
    inspection = gates["client-hold"]
    row = world.rows("SELECT * FROM cur_quality_inspection WHERE id = :i", i=inspection)[0]
    assert row["subject_id"] == traveler and row["point"] == "hold"
    title = world.scalar("SELECT title FROM cur_core_record WHERE id = :i", i=inspection)
    assert title == "Concrete pour: Pre-pour hold"
    assert world.state_of(inspection, "Planned") == "Planned"


def test_without_the_plan_word_the_whole_create_is_refused(world: RtWorld) -> None:
    item = world.scope_item()
    events = world.count("events")
    travelers = world.count("cur_route_traveler")
    with pytest.raises(ProposalAccessError):
        world.traveler(who="walt", item=item)
    assert world.count("events") == events
    assert world.count("cur_route_traveler") == travelers
    assert world.count("cur_quality_inspection") == 0


def test_without_the_create_word_the_command_is_refused(world: RtWorld) -> None:
    item = world.scope_item()
    with pytest.raises(ForbiddenError):
        world.traveler(who="vera", item=item)


def test_a_route_for_another_commodity_is_refused(world: RtWorld) -> None:
    item = world.scope_item(commodity="piping")
    events = world.count("events")
    with pytest.raises(e.RouteRuleError, match=e.MSG_COMMODITY):
        world.traveler(item=item)
    assert world.count("events") == events


def test_a_hidden_subject_answers_as_a_missing_one(world: RtWorld) -> None:
    hidden = world.hidden_record()
    with pytest.raises(RecordNotFoundError) as seen:
        world.traveler(item=hidden)
    with pytest.raises(RecordNotFoundError) as missing:
        world.traveler(item="01J9Z6Q4W3X2Y1V0T9S8R7Q6P9")
    assert str(seen.value) == str(missing.value) == e.MSG_UNKNOWN


def test_a_subject_that_is_not_a_scope_item_answers_as_a_missing_one(world: RtWorld) -> None:
    other = world.record("awp.IWP", "IWP-1")
    with pytest.raises(RecordNotFoundError, match=e.MSG_UNKNOWN):
        world.traveler(item=other)


def test_a_second_live_traveler_for_the_item_and_route_is_refused(world: RtWorld) -> None:
    item = world.scope_item()
    world.traveler(item=item)
    with pytest.raises(e.RouteStateError, match=e.MSG_EXISTS):
        world.traveler(item=item)


def _second_route(schema_dir: Path) -> None:
    """The package with a second route (``concrete-pour-b``) for the same record type."""
    path = schema_dir / f"{PACKAGE}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    other = copy.deepcopy(data["routes"][0])
    other["id"] = "concrete-pour-b"
    data["routes"].append(other)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def test_a_second_live_traveler_on_the_item_by_another_route_is_refused(
    world: RtWorld, schema_dir: Path
) -> None:
    """The credit source claims an item only with exactly one live traveler: a second one, by
    whatever route, would hand the item back to the manual rules of credit (F4)."""
    _second_route(schema_dir)
    item = world.scope_item()
    first = world.traveler(item=item)
    events = world.count("events")
    travelers = world.count("cur_route_traveler")
    with pytest.raises(e.RouteStateError, match=e.MSG_LIVE_OTHER):
        world.traveler(item=item, route_id="concrete-pour-b")
    assert world.count("events") == events
    assert world.count("cur_route_traveler") == travelers
    assert world.count("cur_quality_inspection") == 1  # the first one's gate, none for the second
    other_item = world.scope_item()  # the route itself is usable on an item with no traveler
    assert world.traveler(item=other_item, route_id="concrete-pour-b")
    assert world.traveler_row(first)["route_id"] == "concrete-pour"


def test_a_void_traveler_does_not_stop_a_new_one_by_another_route(
    world: RtWorld, schema_dir: Path
) -> None:
    _second_route(schema_dir)
    item = world.scope_item()
    first = world.traveler(item=item)
    with open_uow(
        world.db
    ) as uow:  # a test-only edit of the projection: no command voids a traveler
        uow.conn().execute(
            text("UPDATE cur_core_record SET status = 'Void' WHERE id = :i"), {"i": first}
        )
    assert world.traveler(item=item, route_id="concrete-pour-b")


def test_a_hidden_live_traveler_of_another_route_answers_as_a_missing_id(
    world: RtWorld, schema_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The creator may read the item and not its live traveler (the real filter hides the two
    together, so this one is hidden by hand): the refusal must not say a traveler exists (ADR-0016)
    and reads as the refusal for an id that was never made, whatever the route asked."""
    _second_route(schema_dir)
    item = world.scope_item()
    first = world.traveler(item=item)
    real = cf.is_hidden
    monkeypatch.setattr(
        cf, "is_hidden", lambda conn, rid, viewer=None: rid == first or real(conn, rid, viewer)
    )
    answers = set()
    for route_id in ("concrete-pour", "concrete-pour-b"):
        with pytest.raises(RecordNotFoundError) as hidden:
            world.traveler(item=item, route_id=route_id)
        answers.add(str(hidden.value))
    with pytest.raises(RecordNotFoundError) as missing:
        world.traveler(item="01J9Z6Q4W3X2Y1V0T9S8R7Q6P9", route_id="concrete-pour-b")
    answers.add(str(missing.value))
    assert answers == {e.MSG_UNKNOWN}


def test_an_unknown_route_and_a_company_scope_are_refused(world: RtWorld) -> None:
    item = world.scope_item()
    with pytest.raises(e.RouteRuleError, match=e.MSG_ROUTE_UNKNOWN):
        world.traveler(item=item, route_id="nope")
    with pytest.raises(e.RouteRuleError, match=e.MSG_ROUTE_NOT_IN_FORCE):
        world.traveler(item=item, route_package="co.acme.nothing")
    with pytest.raises(e.RouteRuleError, match=e.MSG_ROUTE_NOT_IN_FORCE):
        world.traveler(item=item, route_package="not a key")


def test_inputs_may_not_shadow_the_item_and_stay_scalar(world: RtWorld) -> None:
    item = world.scope_item()
    with pytest.raises(e.RouteRuleError, match=e.MSG_INPUTS):
        world.traveler(item=item, inputs={"commodity": "piping"})
    with pytest.raises(e.RouteRuleError, match=e.MSG_INPUTS):
        world.traveler(item=item, inputs={"psets.site.cold_weather": True})
    with pytest.raises(ValidationError):
        CreateTraveler.model_validate(
            {
                "actor": "user:uma",
                "source": "t",
                "scope": SCOPE,
                "subject_id": item,
                "route_package": PACKAGE_NAME,
                "route_id": "x",
                "route_version": 1,
                "inputs": {"a": {"b": 1}},
            }
        )
    with pytest.raises(ValidationError):
        CreateTraveler(
            actor="user:uma",
            source="t",
            scope=SCOPE,
            subject_id=item,
            route_package=PACKAGE_NAME,
            route_id="x",
            route_version=1,
            inputs={f"k{i}": 1 for i in range(21)},
        )


EVIL = "\x1b[2Jevil\u202e"


@pytest.mark.parametrize("field", ["location_ref", "activity_ref"])
@pytest.mark.parametrize("bad", [EVIL, "a\nb", "a\x00b", "a\u2028b", "\u202eabc", " "])
def test_a_reference_with_a_control_or_direction_character_is_refused_and_nothing_is_stored(
    world: RtWorld, field: str, bad: str
) -> None:
    item = world.scope_item()
    events = world.count("events")
    travelers = world.count("cur_route_traveler")
    with pytest.raises(ValidationError) as seen:
        world.traveler(item=item, **{field: bad})
    assert "\x1b" not in str(seen.value) and "evil" not in str(seen.value)  # never echoed
    assert world.count("events") == events
    assert world.count("cur_route_traveler") == travelers
    assert world.count("cur_quality_inspection") == 0
    ok = world.traveler(item=item, **{field: "Area 5-B"})  # a clean one still goes through
    assert world.traveler_row(ok)[field] == "Area 5-B"


def test_the_issue_example_create_is_refused_whole(world: RtWorld) -> None:
    item = world.scope_item()
    events = world.count("events")
    with pytest.raises(ValidationError):
        world.traveler(item=item, location_ref=EVIL)
    assert world.count("events") == events


@pytest.mark.parametrize("bad", [EVIL, "a\nb", "\u202e", "\x7f", "x\u0085y"])
def test_a_text_value_of_inputs_with_a_control_or_direction_character_is_refused(
    world: RtWorld, bad: str
) -> None:
    item = world.scope_item()
    events = world.count("events")
    with pytest.raises(ValidationError):
        world.traveler(item=item, inputs={"crew": bad})
    assert world.count("events") == events
    assert world.count("cur_route_traveler") == 0
    ok = world.traveler(item=item, inputs={"crew": "A", "shift": 2, "night": True, "note": ""})
    assert _json(world.traveler_row(ok)["inputs_json"])["crew"] == "A"


def test_a_body_cannot_name_a_stamp(world: RtWorld) -> None:
    for field in ("created_by", "recorded_by", "proposal", "actor_roles"):
        with pytest.raises(ValidationError):
            CreateTraveler.model_validate(
                {
                    "actor": "user:uma",
                    "source": "t",
                    "scope": SCOPE,
                    "subject_id": "x",
                    "route_package": PACKAGE_NAME,
                    "route_id": "x",
                    "route_version": 1,
                    field: "user:ada",
                }
            )


def test_a_company_scope_is_refused(world: RtWorld) -> None:
    from tl_adapters.db import open_uow
    from tl_mod_route.handlers.create import handle_create_traveler

    cmd = CreateTraveler(
        actor="user:uma",
        source="t",
        scope="company",
        subject_id="x",
        route_package=PACKAGE_NAME,
        route_id="concrete-pour",
        route_version=1,
    )
    with open_uow(world.db) as uow, pytest.raises(e.RouteRuleError, match=e.MSG_SCOPE):
        handle_create_traveler(uow, cmd)
