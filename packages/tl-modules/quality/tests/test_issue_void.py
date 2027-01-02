"""``VoidIssue`` (P2-QUAL Q3a; ADR-0051 d10)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from test_issue_commands import finish, raise_issue, row, schema_dir, traveler_of, world
from tl_adapters.db import open_uow, rebuild_projections
from tl_core.auth.errors import ForbiddenError
from tl_core.text import MSG_RECORD_ID
from tl_core.typed_ids import TypedIdError
from tl_core.util import new_ulid
from tl_mod_assign.testing import RtWorld, now
from tl_mod_quality.actions import issue_actions
from tl_mod_quality.errors import PunchStateError, StaleVersionError
from tl_mod_quality.handlers import issue as handlers
from tl_testkit.quality.insp_world import QUESTIONS, answers

__all__ = ["schema_dir", "world"]  # fixtures


def void(world: RtWorld, issue: str, who: str = "con", **more: Any) -> Any:
    return world.call(who, "VoidIssue", issue=issue, reason="raised twice", **more)


def refused(run: Callable[[], Any], error: type[Exception], message: str) -> None:
    with pytest.raises(error) as caught:
        run()
    assert str(caught.value) == message


def test_a_void_voids_the_issue_and_its_traveler_and_nothing_else(world: RtWorld) -> None:
    ncr = raise_issue(world, about_id=world.scope_item())
    car = raise_issue(world, "car", about_id=ncr)
    traveler = traveler_of(world, ncr)
    gates = world.rows("SELECT * FROM cur_quality_inspection ORDER BY id")
    made = void(world, ncr)
    types = [e.event_type for e in made.events]
    assert types[0] == "Issue.Voided" and "Traveler.Voided" in types
    assert "Record.Voided" not in types
    assert made.events[0].payload == {
        "record_id": ncr,
        "reason": "raised twice",
        "voided_by": "user:con",
    }
    assert row(world, ncr)["issue_status"] == "Void"
    assert (row(world, ncr)["stage"], row(world, ncr)["closed_on"]) == (None, None)
    assert world.state(traveler) == "Void"
    assert row(world, car)["issue_status"] == "Open"
    assert world.rows("SELECT * FROM cur_quality_inspection ORDER BY id") == gates
    assert not world.scalar("SELECT voided FROM cur_core_record WHERE id = :i", i=ncr)
    events = world.count("events")
    for act in (
        lambda: world.step("rob", traveler, "fix", done_at=now()),
        lambda: world.call(
            "con", "WaiveStep", traveler_id=traveler, step_key="fix", attempt=1, reason="no"
        ),
        lambda: world.call("con", "AddStep", traveler_id=traveler, step_key="fix", cause_ref=car),
    ):
        with pytest.raises(Exception):  # noqa: B017, PT011 - the route's own texts
            act()
    assert world.count("events") == events


@pytest.mark.parametrize("end", ["Closed", "Void"])
def test_an_issue_that_is_not_open_is_not_voided(world: RtWorld, end: str) -> None:
    ncr = raise_issue(world)
    if end == "Closed":
        finish(world, ncr)
    else:
        void(world, ncr)
    events = world.count("events")
    refused(lambda: void(world, ncr), PunchStateError, handlers.MSG_NOT_OPEN)
    assert world.count("events") == events


def test_the_word_and_the_version_are_asked(world: RtWorld) -> None:
    ncr = raise_issue(world)
    events = world.count("events")
    for who in ("uma", "walt"):
        with pytest.raises(ForbiddenError):
            void(world, ncr, who=who)
    with pytest.raises(StaleVersionError):
        void(world, ncr, expected_version=99)
    with pytest.raises(ValueError):
        world.call("con", "VoidIssue", issue=ncr)
    assert world.count("events") == events
    assert row(world, ncr)["issue_status"] == "Open"


def test_void_is_offered_to_a_controller_on_an_open_issue(world: RtWorld) -> None:
    ncr = raise_issue(world)

    def offered(*levels: str) -> list[str]:
        with open_uow(world.db, readonly=True) as uow:
            found = issue_actions(uow.conn(), ncr, lambda level: level in levels)
        return [o.command for o in found]

    assert offered("user", "controller") == ["EditIssue", "VoidIssue"]
    assert offered("user") == ["EditIssue"]
    assert offered() == []
    void(world, ncr)
    assert offered("user", "controller") == []


def test_a_rebuild_of_the_voided_issue_is_what_was_live(world: RtWorld, schema_dir: Path) -> None:
    ncr = raise_issue(world, about_id=world.scope_item())
    void(world, ncr)

    def snapshot() -> list[list[dict[str, Any]]]:
        return [
            world.rows("SELECT * FROM cur_quality_issue ORDER BY id"),
            world.rows("SELECT * FROM cur_core_subject ORDER BY id"),
        ]

    live = snapshot()
    rebuild_projections(world.db, types=["quality_issue"])
    assert snapshot() == live
    rebuild_projections(world.db)
    assert snapshot() == live


def _record_and_verify(world: RtWorld, inspection: str, result: str) -> None:
    checklist = str(
        world.call("uma", "CreateChecklist", title="Verify", questions=QUESTIONS).stream_id
    )
    world.call("con", "PublishChecklist", checklist=checklist)
    world.call(
        "uma",
        "ScheduleInspection",
        inspection=inspection,
        checklist=checklist,
        scheduled_for="2026-12-01",
        inspector="M. Okafor",
    )
    given = answers(q1=result)
    world.call("rob", "RecordInspectionResult", inspection=inspection, answers=given)
    world.call("con", "VerifyInspection", inspection=inspection)


@pytest.mark.parametrize("again", [False, True])
def test_a_gate_verified_after_the_void_gives_the_issue_no_stage(
    world: RtWorld, again: bool
) -> None:
    ncr = raise_issue(world, about_id=world.scope_item())
    (gate,) = world.traveler_gates(traveler_of(world, ncr)).values()
    void(world, ncr)
    _record_and_verify(world, gate, "no" if again else "yes")
    if again:
        second = world.call("uma", "ReinspectInspection", inspection=gate).stream_id
        _record_and_verify(world, str(second), "yes")

    def stored() -> tuple[str, str | None]:
        made = row(world, ncr)
        return made["issue_status"], made["stage"]

    assert stored() == ("Void", None)
    live = row(world, ncr)
    rebuild_projections(world.db, types=["quality_issue"])
    assert row(world, ncr) == live


def test_a_void_reason_holds_no_record_id(world: RtWorld) -> None:
    ncr = raise_issue(world)  # its traveler's events are hidden with what they name
    said = []
    for ident in (world.scope_item(), new_ulid()):
        before = world.count("events")
        with pytest.raises(TypedIdError) as caught:
            world.call("con", "VoidIssue", issue=ncr, reason=f"dup of {ident}")
        said.append(str(caught.value))
        assert world.count("events") == before
    assert said == [f"reason: {MSG_RECORD_ID}"] * 2
    assert row(world, ncr)["issue_status"] == "Open"
