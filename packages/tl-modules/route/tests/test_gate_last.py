"""A gate as the last open step completes a scope item's traveler, and a passed gate moves the
stored credit in the verify's own unit of work (P2-QUAL G2)."""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml
from tl_adapters.db import DbTarget, open_uow, rebuild_projections
from tl_core.constraints.commands import ClearConstraint
from tl_core.services.errors import RecordNotFoundError
from tl_mod_assign.testing import PACKAGE, RtWorld
from tl_mod_assign.walk_world import MISSING_ID, WalkWorld
from tl_mod_awp.progress import engine, sources
from tl_mod_quality.handlers import inspection as inspection_handlers
from tl_mod_route import errors as e
from tl_mod_route.credit_source import TRAVELER_SOURCE
from tl_testkit.quality.insp_world import answers, coded_checklist
from tl_testkit.quality.punch_world import SCOPE

GATE = "client-hold"
PROGRESS = "IWP.ProgressRecorded"
#: The credit of each kept step; a route's weights sum to 100.
LAST = {"formwork": 15, "rebar": 20, "embeds": 5, GATE: 60}
ALONE = {GATE: 100}


@pytest.fixture(autouse=True)
def registry() -> Iterator[None]:
    saved = sources.sources()
    sources.clear_sources()
    sources.register_source(TRAVELER_SOURCE)
    yield
    sources.clear_sources()
    for source in saved:
        sources.register_source(source)


def keep(schema_dir: Path, weights: dict[str, int]) -> None:
    """The fixture route cut to the steps of ``weights``, which makes its gate the last one."""
    path = schema_dir / f"{PACKAGE}.yaml"
    data = yaml.safe_load(path.read_text("utf-8"))
    route = data["routes"][0]
    route["steps"] = [s for s in route["steps"] if s["key"] in weights]
    for step in route["steps"]:
        step["credit"] = {"weight": weights[step["key"]]}
    path.write_text(yaml.safe_dump(data, sort_keys=False), "utf-8")


def package(world: RtWorld) -> tuple[str, str]:
    """``(iwp, traveler)`` of a scope item that is in a package."""
    item = world.scope_item()
    made = world.call(
        "uma",
        "CreateIwp",
        discipline="PIP",
        title="Pour package",
        planned_start="2026-12-01",
        foreman="user:uma",
    )
    iwp = str(made.stream_id)
    world.call("uma", "AddIwpScope", iwp=iwp, items=[item])
    return iwp, world.traveler(item=item)


def confirm(world: RtWorld, traveler: str, key: str) -> None:
    world.step("rob", traveler, key)
    world.call(
        "con",
        "ConfirmStep",
        traveler_id=traveler,
        step_key=key,
        attempt=1,
        seen_fact_event_ids=world.fact_ids(traveler, key),
    )


def record(world: RtWorld, inspection: str, q1: str = "yes") -> None:
    checklist = coded_checklist(world, "pre-pour-hold", title="Pre-pour hold")
    world.call(
        "uma",
        "ScheduleInspection",
        inspection=inspection,
        checklist=checklist,
        scheduled_for="2026-12-01",
        inspector="M. Okafor",
    )
    world.call("rob", "RecordInspectionResult", inspection=inspection, answers=answers(q1=q1))


def verify(world: RtWorld, inspection: str) -> Any:
    return world.call("con", "VerifyInspection", inspection=inspection)


def stored(world: RtWorld, iwp: str) -> str | None:
    found = world.rows("SELECT earned_pct FROM cur_awp_iwp_progress WHERE iwp_id = :i", i=iwp)
    return str(found[0]["earned_pct"]) if found else None


def live(world: RtWorld, iwp: str) -> str:
    with open_uow(world.db, readonly=True) as uow:
        return engine.figure_text(engine.figure_of(uow.conn(), iwp).pct)


def status(world: RtWorld, traveler: str) -> str:
    return world.state_of(traveler, "Open")


def rebuilt_as_live(world: RtWorld, iwp: str, traveler: str) -> None:
    before = (stored(world, iwp), live(world, iwp), status(world, traveler), world.views(traveler))
    rebuild_projections(world.db)
    after = (stored(world, iwp), live(world, iwp), status(world, traveler), world.views(traveler))
    assert after == before


@pytest.mark.parametrize("reinspected", [False, True])
@pytest.mark.parametrize("weights", [LAST, ALONE], ids=["last", "alone"])
def test_a_gate_verified_last_completes_and_credits(
    world: RtWorld, schema_dir: Path, weights: dict[str, int], reinspected: bool
) -> None:
    keep(schema_dir, weights)
    iwp, traveler = package(world)
    for key in weights:
        if key != GATE:
            confirm(world, traveler, key)
    inspection = world.gate_inspection(traveler)
    if reinspected:
        record(world, inspection, "no")
        verify(world, inspection)
        assert status(world, traveler) != "Complete"
        inspection = str(world.call("uma", "ReinspectInspection", inspection=inspection).stream_id)
    record(world, inspection)
    made = verify(world, inspection)
    assert status(world, traveler) == "Complete"
    assert stored(world, iwp) == live(world, iwp) == "100.0"
    assert [x.stream_id for x in made.events if x.event_type == PROGRESS] == [iwp]
    events = world.count("events")
    with pytest.raises(e.RouteStateError) as caught:
        world.call("con", "VoidTraveler", traveler_id=traveler, reason="no")
    assert str(caught.value) == e.MSG_TRAVELER_STATE
    assert world.count("events") == events
    rebuilt_as_live(world, iwp, traveler)


@pytest.mark.parametrize("reinspected", [False, True])
def test_a_gate_in_the_middle_moves_the_stored_figure(world: RtWorld, reinspected: bool) -> None:
    iwp, traveler = package(world)
    confirm(world, traveler, "formwork")
    inspection = world.gate_inspection(traveler)
    if reinspected:
        record(world, inspection, "no")
        verify(world, inspection)
        assert stored(world, iwp) == live(world, iwp) == "15.0"
        inspection = str(world.call("uma", "ReinspectInspection", inspection=inspection).stream_id)
    record(world, inspection)
    verify(world, inspection)
    assert status(world, traveler) == "In progress"
    assert stored(world, iwp) == live(world, iwp) == "25.0"
    rebuilt_as_live(world, iwp, traveler)


def test_a_blocked_open_traveler_refuses_the_verify_until_cleared(
    world: RtWorld, schema_dir: Path
) -> None:
    keep(schema_dir, ALONE)
    iwp, traveler = package(world)
    inspection = world.gate_inspection(traveler)
    record(world, inspection)
    constraint = world.block(traveler)
    events = world.count("events")
    with pytest.raises(e.RouteStateError) as caught:
        verify(world, inspection)
    assert str(caught.value) == e.MSG_BLOCKED
    assert world.count("events") == events
    world.core_call(
        "con",
        ClearConstraint(
            actor="user:con", source="test", scope=SCOPE, constraint=constraint, reason="done"
        ),
    )
    verify(world, inspection)
    assert status(world, traveler) == "Complete"
    assert stored(world, iwp) == "100.0"


def test_a_blocked_started_traveler_still_completes(world: RtWorld, schema_dir: Path) -> None:
    keep(schema_dir, LAST)
    iwp, traveler = package(world)
    for key in ("formwork", "rebar", "embeds"):
        confirm(world, traveler, key)
    inspection = world.gate_inspection(traveler)
    record(world, inspection)
    world.block(traveler)
    verify(world, inspection)
    assert status(world, traveler) == "Complete"


def test_the_gate_of_a_voided_traveler_is_still_verified(world: RtWorld, schema_dir: Path) -> None:
    keep(schema_dir, ALONE)
    iwp, traveler = package(world)
    inspection = world.gate_inspection(traveler)
    record(world, inspection)
    world.call("con", "VoidTraveler", traveler_id=traveler, reason="wrong")
    verify(world, inspection)
    assert status(world, traveler) == "Void"
    assert stored(world, iwp) == live(world, iwp)


def test_an_inspection_that_is_no_gate_touches_no_traveler(world: RtWorld) -> None:
    iwp, traveler = package(world)
    made = world.call("uma", "PlanInspection", title="Check", subject_id=traveler, point="hold")
    record(world, str(made.stream_id))
    done = verify(world, str(made.stream_id))
    assert {x.stream_id for x in done.events} == {made.stream_id}
    assert stored(world, iwp) is None


def test_a_hidden_item_answers_as_missing_and_moves_nothing(
    db: DbTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    walk = WalkWorld(db)
    walk.people()
    walk.editions()
    walk.build()
    inspection = walk.gate_inspection(walk.secret_traveler)
    record(walk, inspection)
    walk.classify(monkeypatch)
    events = walk.count("events")
    answered = []
    for target in (inspection, MISSING_ID):
        with pytest.raises(RecordNotFoundError) as caught:
            walk.call("con", "VerifyInspection", inspection=target)
        answered.append(str(caught.value))
    assert answered[0] == answered[1]
    assert walk.count("events") == events


def test_the_stored_figure_is_exact(world: RtWorld) -> None:
    iwp, traveler = package(world)
    inspection = world.gate_inspection(traveler)
    record(world, inspection)
    verify(world, inspection)
    assert Decimal(stored(world, iwp) or "0") == Decimal("10.0")


def test_a_gate_verified_before_this_heals_by_a_rework_of_a_plain_step(
    world: RtWorld, schema_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A ledger from before G2: the verify moved neither the traveler nor the stored figure."""
    keep(schema_dir, LAST)
    iwp, traveler = package(world)
    for key in ("formwork", "rebar", "embeds"):
        confirm(world, traveler, key)
    inspection = world.gate_inspection(traveler)
    record(world, inspection)
    with monkeypatch.context() as patched:
        patched.setattr(inspection_handlers, "pass_gate", lambda *_: [])
        verify(world, inspection)
    assert (status(world, traveler), stored(world, iwp), live(world, iwp)) == (
        "In progress",
        "40.0",
        "100.0",
    )
    rebuild_projections(world.db)  # replays events: it heals neither
    assert (status(world, traveler), stored(world, iwp)) == ("In progress", "40.0")
    world.call("con", "AddStep", traveler_id=traveler, step_key="embeds", cause_ref=inspection)
    world.step("rob", traveler, "embeds")
    world.call(
        "con",
        "ConfirmStep",
        traveler_id=traveler,
        step_key="embeds",
        attempt=2,
        seen_fact_event_ids=world.fact_ids(traveler, "embeds", 2),
    )
    assert status(world, traveler) == "Complete"
    assert stored(world, iwp) == live(world, iwp) == "100.0"


def test_a_held_last_gate_is_not_passed_and_earns_after_the_lift(
    world: RtWorld, schema_dir: Path
) -> None:
    keep(schema_dir, LAST)
    iwp, traveler = package(world)
    for key in LAST:
        if key != GATE:
            confirm(world, traveler, key)
    inspection = world.gate_inspection(traveler)
    record(world, inspection)
    world.call("con", "HoldStep", traveler_id=traveler, step_key=GATE, reason="wait")
    events = world.count("events")
    with pytest.raises(e.RouteStateError) as caught:
        verify(world, inspection)
    assert str(caught.value) == e.MSG_HELD
    assert world.count("events") == events
    world.call("con2", "LiftHold", traveler_id=traveler, step_key=GATE, reason="ok")
    verify(world, inspection)
    assert status(world, traveler) == "Complete"
    assert stored(world, iwp) == live(world, iwp) and stored(world, iwp) is not None
