"""A route gate takes only the checklist its step names by code (P2-QUAL G3), on a first
inspection and on a reinspection of a scope item's traveler."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow, rebuild_projections
from tl_mod_assign.testing import RtWorld
from tl_mod_quality.errors import InspectionRuleError
from tl_mod_quality.handlers import inspection as inspection_handlers
from tl_mod_route import errors as e
from tl_testkit.quality.insp_world import QUESTIONS, answers, coded_checklist

CODE = "pre-pour-hold"
REFUSED = inspection_handlers.MSG_GATE_CHECKLIST + CODE


def plain(world: RtWorld, code: str | None = None) -> str:
    """A new Published checklist, with ``code`` or none."""
    more = {} if code is None else {"code": code}
    made = world.call("uma", "CreateChecklist", title="Other", questions=QUESTIONS, **more)
    world.call("con", "PublishChecklist", checklist=str(made.stream_id))
    return str(made.stream_id)


def schedule(world: RtWorld, inspection: str, checklist: str) -> None:
    world.call(
        "uma",
        "ScheduleInspection",
        inspection=inspection,
        checklist=checklist,
        scheduled_for="2026-12-01",
        inspector="M. Okafor",
    )


def refused(world: RtWorld, inspection: str, checklist: str) -> None:
    events = world.scalar("SELECT COUNT(*) FROM events")
    with pytest.raises(InspectionRuleError) as caught:
        schedule(world, inspection, checklist)
    assert str(caught.value) == REFUSED
    assert world.scalar("SELECT COUNT(*) FROM events") == events


def finish(world: RtWorld, inspection: str, q1: str = "yes") -> None:
    world.call("rob", "RecordInspectionResult", inspection=inspection, answers=answers(q1=q1))
    world.call("con", "VerifyInspection", inspection=inspection)


def reinspection_of(world: RtWorld, inspection: str) -> str:
    return str(world.call("uma", "ReinspectInspection", inspection=inspection).stream_id)


def pinned(world: RtWorld, inspection: str) -> str:
    return str(
        world.scalar("SELECT checklist_id FROM cur_quality_inspection WHERE id = :i", i=inspection)
    )


@pytest.mark.parametrize("depth", [0, 1, 2], ids=["first", "reinspection", "second"])
def test_a_gate_takes_only_the_named_code(world: RtWorld, depth: int) -> None:
    traveler = world.traveler()
    inspection = world.gate_inspection(traveler)
    for _ in range(depth):
        schedule(world, inspection, coded_checklist(world, CODE, title="Hold"))
        finish(world, inspection, q1="no")
        inspection = reinspection_of(world, inspection)
    refused(world, inspection, plain(world, "weld-visual"))
    refused(world, inspection, plain(world))
    named = coded_checklist(world, CODE, title="Hold")
    schedule(world, inspection, named)
    assert pinned(world, inspection) == named


def test_a_gate_takes_a_later_revision_of_the_named_checklist(world: RtWorld) -> None:
    inspection = world.gate_inspection(world.traveler())
    first = coded_checklist(world, CODE, title="Hold")
    second = str(world.call("con", "ReviseChecklist", checklist=first).stream_id)
    world.call("con", "PublishChecklist", checklist=second)
    schedule(world, inspection, second)
    assert pinned(world, inspection) == second


def test_an_inspection_that_is_no_gate_takes_any_checklist(world: RtWorld) -> None:
    item = world.scope_item()
    world.traveler(item=item)
    made = world.call("uma", "PlanInspection", title="Walk", subject_id=item, point="hold")
    schedule(world, str(made.stream_id), plain(world))


def test_the_gate_of_a_voided_traveler_takes_any_checklist(world: RtWorld) -> None:
    traveler = world.traveler()
    inspection = world.gate_inspection(traveler)
    world.call("con", "VoidTraveler", traveler_id=traveler, reason="wrong route")
    schedule(world, inspection, plain(world))


def test_a_route_that_cannot_be_read_refuses_the_schedule(world: RtWorld) -> None:
    traveler = world.traveler()
    inspection = world.gate_inspection(traveler)
    named = coded_checklist(world, CODE, title="Hold")
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_route_traveler SET route_hash = 'moved' WHERE id = :i"),
            {"i": traveler},
        )
    events = world.scalar("SELECT COUNT(*) FROM events")
    with pytest.raises(e.RouteRuleError) as caught:
        schedule(world, inspection, named)
    assert str(caught.value) == e.MSG_ROUTE_CHANGED
    assert world.scalar("SELECT COUNT(*) FROM events") == events


@pytest.mark.parametrize("revised", [True, False], ids=["revise", "create"])
def test_a_planned_gate_of_a_ledger_without_codes_is_not_stuck(
    world: RtWorld, revised: bool
) -> None:
    old = plain(world)
    traveler = world.traveler()
    inspection = world.gate_inspection(traveler)
    rebuild_projections(world.db)
    refused(world, inspection, old)
    if revised:
        new = str(world.call("con", "ReviseChecklist", checklist=old).stream_id)
        world.call("uma", "EditChecklist", checklist=new, code=CODE)
        world.call("con", "PublishChecklist", checklist=new)
    else:
        new = plain(world, CODE)
    schedule(world, inspection, new)
    finish(world, inspection)
    assert world.step_state(traveler, "client-hold") == "confirmed"


def test_an_inspection_scheduled_before_the_rule_still_finishes(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    traveler = world.traveler()
    inspection = world.gate_inspection(traveler)
    old: Any = plain(world)
    with monkeypatch.context() as patch:
        patch.setattr(inspection_handlers, "gate_checklist", lambda *a: None)
        schedule(world, inspection, old)
    rebuild_projections(world.db)
    finish(world, inspection)
    assert world.step_state(traveler, "client-hold") == "confirmed"
