"""The traveler as a source of earned progress, and the recompute a confirmation triggers.

P2-RT1 S5; ADR-0040 d20. Credit follows confirmation: only a confirmed step earns, weighted by the
route's ``credit``. Runs on both adapters (the ``world`` fixture takes ``new_db``). The registry of
sources is process-wide: the fixture saves it and restores it.
"""

from __future__ import annotations

import copy
from collections.abc import Iterator
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core.auth.errors import ForbiddenError
from tl_core.services.commands import Command
from tl_mod_assign.testing import PACKAGE, RtWorld, write_package
from tl_mod_awp import errors
from tl_mod_awp.handlers.progress import MSG_ITEM_HAS_TRAVELER
from tl_mod_awp.progress import engine, sources
from tl_mod_route import errors as e
from tl_mod_route.credit_source import (
    SOURCE_NAME,
    TRAVELER_SOURCE,
    recompute_for_traveler,
    subject_fractions,
    traveler_fraction,
)
from tl_mod_route.module import spec
from tl_mod_route.readiness import load_row
from tl_testkit.quality.insp_world import answers, coded_checklist
from tl_testkit.quality.punch_world import SCOPE

PROGRESS = "IWP.ProgressRecorded"


@pytest.fixture(autouse=True)
def registry() -> Iterator[None]:
    """The traveler is registered for every test; the registry is put back as it was."""
    saved = sources.sources()
    sources.clear_sources()
    sources.register_source(TRAVELER_SOURCE)
    yield
    sources.clear_sources()
    for source in saved:
        sources.register_source(source)


# --- helpers -----------------------------------------------------------------------------------


def _package(world: RtWorld, *items: str) -> str:
    """A Draft IWP holding ``items``."""
    made = world.call(
        "uma",
        "CreateIwp",
        discipline="PIP",
        title="Pour package",
        planned_start="2026-12-01",
        foreman="user:uma",
    )
    iwp = str(made.stream_id)
    world.call("uma", "AddIwpScope", iwp=iwp, items=list(items))
    return iwp


def _pour(world: RtWorld, qty: str = "12", cold: bool = False) -> tuple[str, str, str]:
    """``(iwp, item, traveler)``: a scope item in a package, with a ``concrete-pour`` traveler."""
    item = world.scope_item(qty=qty, cold=cold)
    iwp = _package(world, item)
    return iwp, item, world.traveler(item=item)


def _figure(world: RtWorld, iwp: str) -> engine.Figure:
    with open_uow(world.db, readonly=True) as uow:
        return engine.figure_of(uow.conn(), iwp)


def _stored(world: RtWorld, iwp: str) -> str | None:
    found = world.rows("SELECT earned_pct FROM cur_awp_iwp_progress WHERE iwp_id = :i", i=iwp)
    return str(found[0]["earned_pct"]) if found else None


def _recorded(world: RtWorld, iwp: str) -> int:
    return int(
        world.scalar(
            "SELECT COUNT(*) FROM events WHERE stream_id = :i AND event_type = :t",
            i=iwp,
            t=PROGRESS,
        )
    )


def _ledger(world: RtWorld) -> int:
    return int(world.scalar("SELECT COUNT(*) FROM events"))


def _confirm(world: RtWorld, traveler: str, key: str, who: str = "con") -> Any:
    return world.call(
        who,
        "ConfirmStep",
        traveler_id=traveler,
        step_key=key,
        attempt=1,
        seen_fact_event_ids=world.fact_ids(traveler, key),
    )


def _do_and_confirm(world: RtWorld, traveler: str, key: str, **fact: Any) -> Any:
    world.step("rob", traveler, key, **fact)
    return _confirm(world, traveler, key)


def _gate(world: RtWorld, traveler: str, *, verify: bool) -> None:
    """Schedule the pre-pour inspection of ``traveler`` and record a passing result; verify it
    when ``verify``."""
    inspection = world.gate_inspection(traveler)
    checklist = coded_checklist(world, "pre-pour-hold", title="Pre-pour hold")
    world.call(
        "uma",
        "ScheduleInspection",
        inspection=inspection,
        checklist=checklist,
        scheduled_for="2026-12-01",
        inspector="M. Okafor",
    )
    world.call("rob", "RecordInspectionResult", inspection=inspection, answers=answers(q1="yes"))
    if verify:
        world.call("con", "VerifyInspection", inspection=inspection)


def _credited_cold(schema_dir: Path) -> None:
    """The fixture route with a credit on the cold weather step (formwork 10, cold weather 5): the
    weights still sum to 100, and a traveler without cold weather leaves the step out."""
    path = schema_dir / f"{PACKAGE}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    for step in data["routes"][0]["steps"]:
        if step["key"] == "formwork":
            step["credit"] = {"weight": 10}
        if step["key"] == "cold-weather-protection":
            step["credit"] = {"weight": 5}
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def _set_hours(world: RtWorld, item: str, hours: str) -> None:
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_awp_scope_item SET est_hours = :h WHERE id = :i"),
            {"h": hours, "i": item},
        )


# --- the source --------------------------------------------------------------------------------


def test_the_module_registers_the_traveler_when_its_spec_loads() -> None:
    sources.clear_sources()
    spec()
    assert [s.name for s in sources.sources()] == [SOURCE_NAME]
    spec()  # loading twice leaves one
    assert [s.name for s in sources.sources()] == [SOURCE_NAME]


def test_nothing_confirmed_earns_nothing(world: RtWorld) -> None:
    iwp, item, _ = _pour(world)
    figure = _figure(world, iwp)
    assert figure.pct == Decimal("0.0")
    assert figure.items[0].steps == ()


def test_a_confirmed_step_earns_its_weight_of_the_item(world: RtWorld) -> None:
    iwp, item, traveler = _pour(world)
    world.step("rob", traveler, "formwork")
    made = _confirm(world, traveler, "formwork")
    figure = _figure(world, iwp)
    assert figure.items[0].pct == Decimal("15.0") and figure.pct == Decimal("15.0")
    assert figure.items[0].steps == ("Formwork",)
    assert [e.event_type for e in made.events if e.event_type == PROGRESS] == [PROGRESS]
    assert _stored(world, iwp) == "15.0"


def test_a_recorded_step_that_is_not_confirmed_earns_nothing(world: RtWorld) -> None:
    iwp, item, traveler = _pour(world)
    world.step("rob", traveler, "formwork")
    assert world.step_state(traveler, "formwork") == "done"
    assert _figure(world, iwp).pct == Decimal("0.0")


def test_a_gate_earns_on_its_verify_and_not_on_a_result_alone(world: RtWorld) -> None:
    iwp, item, traveler = _pour(world)
    _gate(world, traveler, verify=False)
    assert world.step_state(traveler, "client-hold") == "done"
    assert _figure(world, iwp).pct == Decimal("0.0")
    world.call("con", "VerifyInspection", inspection=world.gate_inspection(traveler))
    figure = _figure(world, iwp)
    assert figure.pct == Decimal("10.0") and figure.items[0].steps == ("Pre-pour hold",)
    assert _stored(world, iwp) == "10.0"  # the verify records it (P2-QUAL G2)
    _do_and_confirm(world, traveler, "formwork")
    assert _stored(world, iwp) == "25.0"


def test_a_step_by_quantity_earns_the_share_confirmed(world: RtWorld) -> None:
    iwp, item, traveler = _pour(world, qty="20")
    world.verify_gate(traveler)
    _do_and_confirm(world, traveler, "pour", quantity="10")
    figure = _figure(world, iwp)
    assert figure.items[0].steps == ("Pre-pour hold", "Pour")
    assert figure.pct == Decimal("30.0")  # the gate 10, the pour 40 x 10 / 20 = 20
    assert _stored(world, iwp) == "30.0"


def test_a_quantity_above_the_plan_counts_in_full(world: RtWorld) -> None:
    iwp, item, traveler = _pour(world, qty="20")
    world.verify_gate(traveler)
    _do_and_confirm(world, traveler, "pour", quantity="25")
    assert _figure(world, iwp).pct == Decimal("50.0")  # the gate 10, the pour 40


def test_a_step_without_credit_changes_nothing(world: RtWorld) -> None:
    iwp, item, traveler = _pour(world, cold=True)
    assert "cold-weather-protection" in world.views(traveler)
    assert _figure(world, iwp).pct == Decimal("0.0")
    _do_and_confirm(world, traveler, "formwork")
    assert _figure(world, iwp).pct == Decimal("15.0")  # the cold weather step is not in the 100


def test_an_excluded_step_leaves_the_denominator(world: RtWorld, schema_dir: Path) -> None:
    _credited_cold(schema_dir)
    iwp, item, traveler = _pour(world)  # not cold: the credited step is not part of the traveler
    assert "cold-weather-protection" not in world.views(traveler)
    _do_and_confirm(world, traveler, "formwork")
    assert _figure(world, iwp).items[0].pct == Decimal("10.5")  # 10 of 95, not 10 of 100
    cold_iwp, _, cold_traveler = _pour(world, cold=True)
    _do_and_confirm(world, cold_traveler, "formwork")
    assert _figure(world, cold_iwp).items[0].pct == Decimal("10.0")  # 10 of 100


def test_an_item_with_no_traveler_uses_the_rules(world: RtWorld) -> None:
    item = world.scope_item()
    iwp = _package(world, item)
    world.call("uma", "InstallScopeItem", record_id=item, expected_version=world.version(item))
    figure = _figure(world, iwp)
    assert figure.items[0].steps == ("Installed",) and figure.pct == Decimal("60.0")
    assert _stored(world, iwp) == "60.0"


def test_a_route_that_can_no_longer_be_resolved_leaves_the_item_to_the_rules(
    world: RtWorld, schema_dir: Path
) -> None:
    iwp, item, traveler = _pour(world)
    world.call("uma", "InstallScopeItem", record_id=item, expected_version=world.version(item))
    assert _figure(world, iwp).pct == Decimal("0.0")  # the traveler has it: nothing confirmed
    write_package(schema_dir, {"form": "other-form", "version": 1, "min_photos": 0})  # new hash
    assert _figure(world, iwp).pct == Decimal("60.0")  # the rules, as before


def test_manual_progress_on_an_item_with_a_traveler_is_refused(world: RtWorld) -> None:
    iwp, item, traveler = _pour(world)
    events = _ledger(world)
    with pytest.raises(errors.ProgressRuleError, match=MSG_ITEM_HAS_TRAVELER):
        world.call(
            "uma",
            "RecordManualProgress",
            iwp_id=iwp,
            steps=[{"scope_item_id": item, "step": "Material received", "done": True}],
            expected_version=world.version(iwp),
        )
    assert _ledger(world) == events


def test_manual_progress_stays_refused_when_a_second_route_is_refused(
    world: RtWorld, schema_dir: Path
) -> None:
    """F4: a second live traveler by another route is refused, so the item stays the traveler's
    and the manual rules of credit cannot be used on it."""
    path = schema_dir / f"{PACKAGE}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    other = copy.deepcopy(data["routes"][0])
    other["id"] = "concrete-pour-b"
    data["routes"].append(other)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    iwp, item, traveler = _pour(world)
    with pytest.raises(e.RouteStateError, match=e.MSG_LIVE_OTHER):
        world.traveler(item=item, route_id="concrete-pour-b")
    assert _figure(world, iwp).items[0].pct == Decimal(
        "0.0"
    )  # still the traveler's: nothing confirmed
    events = _ledger(world)
    with pytest.raises(errors.ProgressRuleError, match=MSG_ITEM_HAS_TRAVELER):
        world.call(
            "uma",
            "RecordManualProgress",
            iwp_id=iwp,
            steps=[{"scope_item_id": item, "step": "Material received", "done": True}],
            expected_version=world.version(iwp),
        )
    assert _ledger(world) == events


# --- the recompute -----------------------------------------------------------------------------


def test_a_confirm_moves_the_stored_figure_in_the_same_unit(world: RtWorld) -> None:
    iwp, item, traveler = _pour(world)
    assert _stored(world, iwp) is None
    world.step("rob", traveler, "formwork")
    assert _stored(world, iwp) is None  # a fact is not a confirmation
    made = _confirm(world, traveler, "formwork")
    assert [e.event_type for e in made.events] == ["Step.Confirmed", PROGRESS]
    assert made.events[1].stream_id == iwp
    with open_uow(world.db, readonly=True) as uow:
        assert str(engine.earned_fraction(uow.conn(), iwp).pct) == _stored(world, iwp) == "15.0"
    _do_and_confirm(world, traveler, "rebar")
    assert _stored(world, iwp) == "35.0"


def test_a_recompute_that_moves_nothing_writes_no_progress_event(world: RtWorld) -> None:
    iwp, item, traveler = _pour(world)
    _do_and_confirm(world, traveler, "formwork")
    before = _recorded(world, iwp)
    cmd = Command(actor="user:con", source="test", scope=SCOPE)
    with open_uow(world.db) as uow:
        assert recompute_for_traveler(uow, cmd, traveler) == []
    assert _recorded(world, iwp) == before


def _assignment(world: RtWorld, traveler: str, keys: tuple[str, ...]) -> tuple[str, list[Any]]:
    made = world.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:rob",
        window_start="2026-12-02",
        window_end="2026-12-03",
        lines=[{"kind": "step", "traveler_id": traveler, "step_key": k} for k in keys],
    )
    assignment = str(made.stream_id)
    world.call("rob", "AcceptAssignment", assignment_id=assignment)
    for key in keys:
        world.step("rob", traveler, key, assignment_id=assignment)
    world.call("rob", "MarkAssignmentDone", assignment_id=assignment)
    seen = [
        {
            "traveler_id": traveler,
            "step_key": k,
            "attempt": 1,
            "seen_fact_event_ids": world.fact_ids(traveler, k),
        }
        for k in keys
    ]
    return assignment, seen


def test_an_assignment_confirm_recomputes_once_to_the_final_figure(world: RtWorld) -> None:
    iwp, item, traveler = _pour(world)
    assignment, seen = _assignment(world, traveler, ("formwork", "rebar", "embeds"))
    before = _recorded(world, iwp)
    made = world.call("con", "ConfirmAssignment", assignment_id=assignment, seen=seen)
    assert _recorded(world, iwp) == before + 1
    assert [e.event_type for e in made.events].count(PROGRESS) == 1
    assert _stored(world, iwp) == "40.0"  # 15 + 20 + 5


def test_a_refusal_a_hold_and_a_refused_confirmation_leave_the_figure_alone(
    world: RtWorld,
) -> None:
    iwp, item, traveler = _pour(world)
    _do_and_confirm(world, traveler, "formwork")
    world.step("con", traveler, "rebar")  # a controller did this one
    world.step("rob", traveler, "embeds")
    stored, recorded, ledger = _stored(world, iwp), _recorded(world, iwp), _ledger(world)
    with pytest.raises(ForbiddenError, match=e.MSG_DOER):  # the doer confirming their own work
        _confirm(world, traveler, "rebar", who="con")
    assert _ledger(world) == ledger  # a refused command writes nothing
    refused = world.call(
        "con2", "RefuseStep", traveler_id=traveler, step_key="rebar", attempt=1, reason="cover"
    )
    held = world.call("rob", "HoldStep", traveler_id=traveler, step_key="embeds", reason="wait")
    assert PROGRESS not in [e.event_type for e in (*refused.events, *held.events)]
    assert _stored(world, iwp) == stored == "15.0"
    assert _recorded(world, iwp) == recorded


def test_a_scope_item_in_no_package_triggers_no_write(world: RtWorld) -> None:
    item = world.scope_item()
    traveler = world.traveler(item=item)
    world.step("rob", traveler, "formwork")
    made = _confirm(world, traveler, "formwork")
    assert [e.event_type for e in made.events] == ["Step.Confirmed"]
    assert world.scalar("SELECT COUNT(*) FROM events WHERE event_type = :t", t=PROGRESS) == 0


# --- exactness ---------------------------------------------------------------------------------


def test_three_items_of_different_hours_sum_exactly_and_round_once(
    world: RtWorld, schema_dir: Path
) -> None:
    _credited_cold(schema_dir)
    first = world.scope_item()  # the traveler's item: 10 of 95 confirmed
    second = world.scope_item()  # no traveler: installed, 60 by the rules
    third = world.scope_item()  # no traveler: nothing earned
    for item, hours in ((first, "10.0"), (second, "20.0"), (third, "30.0")):
        _set_hours(world, item, hours)
    iwp = _package(world, first, second, third)
    traveler = world.traveler(item=first)
    world.call("uma", "InstallScopeItem", record_id=second, expected_version=world.version(second))
    _do_and_confirm(world, traveler, "formwork")
    exact = (10 * Fraction(1000, 95) + 20 * 60 + 30 * 0) / Fraction(60)
    figure = _figure(world, iwp)
    assert figure.pct == engine.round_half_up(exact) == Decimal("21.8")
    assert {i.item_id: i.pct for i in figure.items}[first] == Decimal("10.5")
    assert _stored(world, iwp) == "21.8"


# --- many subjects, and the scope items a subject feeds (P2-REGISTER S7a) ------------------------


class Holders:
    """A source that claims nothing and says which scope item each subject feeds."""

    name = "test.holders"

    def __init__(self, fed: dict[str, list[str]]) -> None:
        self.fed = fed

    def item_fraction(self, conn: Any, item: engine.ScopeItemRow) -> sources.SourceFigure | None:
        return None

    def holders(self, conn: Any, record_id: str) -> list[str]:
        return self.fed.get(record_id, [])


def _fractions(world: RtWorld, *ids: str) -> dict[str, Fraction]:
    with open_uow(world.db, readonly=True) as uow:
        return subject_fractions(uow.conn(), ids)


def _one(world: RtWorld, traveler: str) -> Fraction:
    with open_uow(world.db, readonly=True) as uow:
        row = load_row(uow.conn(), traveler)
        assert row is not None
        found = traveler_fraction(uow.conn(), row)
    assert found is not None
    return found.fraction


def test_the_fractions_of_many_subjects_are_those_of_their_travelers(world: RtWorld) -> None:
    items = [world.scope_item(), world.scope_item(), world.scope_item()]
    first, second = world.traveler(item=items[0]), world.traveler(item=items[1])
    bare = items[2]
    _do_and_confirm(world, first, "formwork")
    _gate(world, first, verify=True)
    world.step("rob", second, "formwork")
    found = _fractions(world, *items, items[0], "nothing")
    assert found == {items[0]: _one(world, first), items[1]: Fraction(0)}
    assert found[items[0]] == Fraction(1, 4) and bare not in found
    # more ids than one statement may carry
    assert _fractions(world, *(f"x{n}" for n in range(70_000)), items[0]) == {
        items[0]: Fraction(1, 4)
    }


def test_a_voided_a_second_or_an_unresolved_traveler_gives_no_fraction(world: RtWorld) -> None:
    item = world.scope_item()
    traveler = world.traveler(item=item)
    assert _fractions(world, item) == {item: Fraction(0)}
    other = world.traveler()
    move = text("UPDATE cur_route_traveler SET subject_id = :s WHERE id = :i")
    with open_uow(world.db) as uow:  # no command makes a second live traveler
        uow.conn().execute(move, {"s": item, "i": other})
    assert _fractions(world, item) == {}
    with open_uow(world.db) as uow:
        uow.conn().execute(move, {"s": "gone", "i": other})
    assert _fractions(world, item) == {item: Fraction(0)}
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_route_traveler SET route_hash = 'x' WHERE id = :i"), {"i": traveler}
        )
    assert _fractions(world, item) == {}
    world.call("con", "VoidTraveler", traveler_id=traveler, reason="wrong")
    assert _fractions(world, item) == {}


def test_a_subject_is_counted_in_the_packages_of_the_items_it_feeds(world: RtWorld) -> None:
    fed_iwp, fed, _ = _pour(world)
    own_iwp, own, traveler = _pour(world)
    sources.register_source(Holders({own: [fed, fed, own]}))
    cmd = Command(actor="user:uma", source="test", scope=SCOPE)
    with open_uow(world.db) as uow:
        made = recompute_for_traveler(uow, cmd, traveler)
    assert [e.stream_id for e in made] == [own_iwp, fed_iwp]  # each once, the first write of each
