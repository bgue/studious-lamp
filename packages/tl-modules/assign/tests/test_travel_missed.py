"""On the way, on site, missed and reassigned from (P2-RT2A S5, ADR-0070 decision 3).

The clock is moved by ``at`` (and pinned for recorded steps). The crew is ``rob`` (the foreman),
``ria`` and, where a member must hold ``controller``, ``con2``; ``uma`` offers.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from test_crew_assignee import (  # pyright: ignore[reportMissingImports]
    END,
    LATE,
    MADE_UP,
    TODAY,
    Clock,
    _barred,
    _crew,
    _member,
    _offer,
    _on,
    _says,
    _seen,
    at,
)
from tl_adapters.db import create_schema, open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core import sitetime
from tl_core.auth.errors import ForbiddenError
from tl_core.constraints.commands import ClearConstraint, RaiseConstraint
from tl_core.constraints.handlers import handle_clear_constraint, handle_raise_constraint
from tl_core.services.errors import GuardFailedError, RecordNotFoundError
from tl_core.settings.service import set_setting
from tl_mod_assign import crew_set, views
from tl_mod_assign import errors as ae
from tl_mod_assign.cli import assignment_lines
from tl_mod_assign.testing import RtWorld
from tl_mod_assign.walk_world import READERS, WalkWorld
from tl_mod_route import errors as e
from tl_mod_route.handlers import step
from tl_testkit.quality.punch_world import SCOPE

__all__ = ["at"]  # the clock fixture of the crew tests

WAY, SITE, MISSED = "MarkOnTheWay", "MarkOnSite", "MarkMissed"
LAST, AFTER = END, "2026-03-15"


@pytest.fixture
def clock(at: Clock, monkeypatch: pytest.MonkeyPatch) -> Clock:
    """``at``, with the clock a recorded step reads pinned to the same moment."""

    def move(day: str) -> None:
        at(day)
        now = datetime.fromisoformat(f"{day}T12:00:00").replace(tzinfo=UTC)
        monkeypatch.setattr(step, "utcnow", lambda: now)

    move(TODAY)
    return move


def _missed(world: RtWorld, who: str, assignment: str) -> Any:
    return world.call(who, MISSED, assignment_id=assignment, reason="nobody came")


def _accepted(world: RtWorld, crew: str, traveler: str, *keys: str) -> str:
    offered = _offer(world, crew, traveler, *keys)
    _on(world, "rob", "AcceptAssignment", offered)
    return offered


def _work(world: RtWorld, assignee: str, kind: str = "person", **more: Any) -> str:
    """An offer of plain work only."""
    made = world.call(
        "uma",
        "OfferAssignment",
        assignee_kind=kind,
        assignee_id=assignee,
        window_start="2026-03-12",
        window_end=END,
        lines=[{"kind": "work", "text": "Sweep"}],
        **more,
    )
    return str(made.stream_id)


def _key(world: RtWorld, record: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


def _again(world: RtWorld, traveler: str, source: str | None = None) -> str:
    """An offer of ``formwork`` to ``ian``, replacing ``source``."""
    made = world.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:ian",
        window_start="2026-03-12",
        window_end=END,
        lines=[{"kind": "step", "traveler_id": traveler, "step_key": "formwork"}],
        reassigned_from=source,
    )
    return str(made.stream_id)


def _state(world: RtWorld, assignment: str) -> str:
    return world.state_of(assignment, "Offered")


def _row(world: RtWorld, assignment: str) -> dict[str, Any]:
    return world.rows("SELECT * FROM cur_assign_assignment WHERE id = :i", i=assignment)[0]


def _record(world: RtWorld, who: str, traveler: str, assignment: str) -> None:
    world.step(who, traveler, "formwork", assignment_id=assignment)


def _confirm_step(world: RtWorld, who: str, traveler: str) -> Any:
    return world.call(
        who,
        "ConfirmStep",
        traveler_id=traveler,
        step_key="formwork",
        attempt=1,
        seen_fact_event_ids=world.fact_ids(traveler, "formwork"),
    )


def _detail(world: RtWorld, assignment: str, who: cf.Viewer) -> views.AssignmentDetail:
    with open_uow(world.db, readonly=True) as uow:
        found = views.assignment_detail(uow.conn(), SCOPE, _key(world, assignment), viewer=who)
    assert found is not None
    return found


def _constraint(world: RtWorld, handler: Any, cmd: Any) -> str:
    with open_uow(world.db) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), cmd.actor)
        with cf.use_viewer(viewer):
            return str(handler(uow, cmd).stream_id)


# --- who reports ----------------------------------------------------------------------------------


@pytest.mark.parametrize("command", [WAY, SITE])
def test_a_member_today_reports_and_nobody_else(world: RtWorld, clock: Clock, command: str) -> None:
    crew = _crew(world)
    assignment = _accepted(world, crew, world.traveler())
    _member(world, "EndCrewMember", crew, "ria")
    clock("2026-03-11")
    for who in ("ria", "ian", "con", "uma"):
        _says(
            world,
            ForbiddenError,
            ae.MSG_NOT_ASSIGNEE,
            lambda w=who: _on(world, w, command, assignment),
        )
    _on(world, "rob", command, assignment)  # On site straight from Accepted too
    state, column = ("On the way", "on_the_way_at") if command == WAY else ("On site", "on_site_at")
    assert _state(world, assignment) == state
    assert str(_row(world, assignment)[column]).startswith("2026-03-11")


def test_the_moves_between_way_site_and_done(world: RtWorld, clock: Clock) -> None:
    offered = _offer(world, "user:rob", world.traveler(), kind="person")

    def no(command: str) -> None:
        _says(world, ae.AssignStateError, ae.MSG_STATE, lambda: _on(world, "rob", command, offered))

    no(WAY)
    no(SITE)
    _on(world, "rob", "AcceptAssignment", offered)
    _on(world, "rob", WAY, offered)
    no(WAY)
    _on(world, "rob", SITE, offered)
    no(WAY)
    no(SITE)


def test_an_open_start_constraint_holds_on_the_way(world: RtWorld, clock: Clock) -> None:
    assignment = _accepted(world, _crew(world), world.traveler())
    raised = _constraint(
        world,
        handle_raise_constraint,
        RaiseConstraint(
            actor="user:ada", source="test", scope=SCOPE, subject=assignment, phase="start",
            severity="blocking", category="other", owner="user:ada",
        ),
    )  # fmt: skip
    key = _key(world, raised)
    _says(
        world,
        GuardFailedError,
        f"cannot on_the_way {_key(world, assignment)}: no_open_blocking_constraints: "
        f"open blocking constraints for phase start: {key}",
        lambda: _on(world, "rob", WAY, assignment),
    )
    assert _state(world, assignment) == "Accepted"
    _constraint(
        world,
        handle_clear_constraint,
        ClearConstraint(
            actor="user:ada", source="test", scope=SCOPE, constraint=raised, reason="done"
        ),
    )
    _on(world, "rob", WAY, assignment)
    assert _state(world, assignment) == "On the way"


# --- work under way -------------------------------------------------------------------------------


@pytest.mark.parametrize("command", [WAY, SITE])
def test_work_on_the_way_and_on_site_is_recorded_and_done(
    world: RtWorld, clock: Clock, command: str
) -> None:
    traveler = world.traveler()
    assignment = _accepted(world, _crew(world), traveler)
    _on(world, "rob", command, assignment)
    _says(
        world,
        ae.AssignStateError,
        ae.MSG_LINES_NOT_RECORDED,
        lambda: _on(world, "rob", "MarkAssignmentDone", assignment),
    )
    with open_uow(world.db, readonly=True) as uow:
        rows = views.assignment_list(uow.conn(), SCOPE, viewer=READERS["system"]).rows
        assert views.acts_of(uow.conn(), SCOPE, rows, "user:ria") == {
            _key(world, assignment): ("on_site", "done") if command == WAY else ("done",)
        }
    _record(world, "ria", traveler, assignment)
    _on(world, "ria", "MarkAssignmentDone", assignment)
    assert _state(world, assignment) == "Done"


@pytest.mark.parametrize("command", [WAY, SITE])
def test_the_step_is_held_while_the_crew_travels_or_works(
    world: RtWorld, clock: Clock, command: str
) -> None:
    traveler = world.traveler()
    assignment = _accepted(world, _crew(world), traveler)
    _on(world, "rob", command, assignment)
    _says(
        world,
        ae.AssignStateError,
        ae.MSG_STEP_ON_ASSIGNMENT,
        lambda: _offer(world, "user:ian", traveler, kind="person"),
    )
    _record(world, "rob", traveler, assignment)
    _says(
        world, e.RouteStateError, ae.MSG_CONFIRM_ASSIGNMENT,
        lambda: _confirm_step(world, "con", traveler),
    )  # fmt: skip


def test_cancel_takes_on_the_way_and_not_on_site(world: RtWorld, clock: Clock) -> None:
    traveler = world.traveler()
    going = _accepted(world, _crew(world), traveler)
    _on(world, "rob", WAY, going)
    world.call("uma", "CancelAssignment", assignment_id=going, reason="moved")
    assert _state(world, going) == "Cancelled"
    there = _accepted(world, _crew(world, name="B"), traveler, "rebar")
    _on(world, "rob", SITE, there)
    _says(
        world,
        ae.AssignStateError,
        ae.MSG_STATE,
        lambda: world.call("uma", "CancelAssignment", assignment_id=there, reason="moved"),
    )


# --- missed ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("path", [(), (WAY,), (SITE,)])
def test_missed_after_the_last_day_by_the_offerer_or_a_controller(
    world: RtWorld, clock: Clock, path: tuple[str, ...]
) -> None:
    crew = _crew(world, "rob", "ria", "con2")
    assignment = _accepted(world, crew, world.traveler())
    for command in path:
        _on(world, "rob", command, assignment)
    clock(LAST)
    _says(world, ae.AssignStateError, ae.MSG_NOT_PAST, lambda: _missed(world, "uma", assignment))
    clock(AFTER)
    for who in ("ian", "walt"):
        _says(
            world, ForbiddenError, ae.MSG_NOT_DECIDER, lambda w=who: _missed(world, w, assignment)
        )
    _says(world, ForbiddenError, ae.MSG_OWN_WORK, lambda: _missed(world, "con2", assignment))
    _missed(world, "con", assignment)
    assert _state(world, assignment) == "Missed"
    assert _row(world, assignment)["missed_reason"] == "nobody came"
    _says(world, ae.AssignStateError, ae.MSG_STATE, lambda: _missed(world, "uma", assignment))
    with open_uow(world.db, readonly=True) as uow:
        assert (
            views.my_work_today(uow.conn(), SCOPE, "user:rob", END, viewer=READERS["system"]) == []
        )


def test_only_accepted_work_is_missed_and_missed_ends_the_set(world: RtWorld, clock: Clock) -> None:
    crew = _crew(world)
    offered = _offer(world, crew, world.traveler())
    clock(AFTER)
    _says(world, ae.AssignStateError, ae.MSG_STATE, lambda: _missed(world, "uma", offered))
    clock(TODAY)
    _on(world, "rob", "AcceptAssignment", offered)
    clock(AFTER)
    _missed(world, "uma", offered)
    clock(LATE)
    _member(world, "AddCrewMember", crew, "ian", from_day=LATE)
    with open_uow(world.db, readonly=True) as uow:
        assert crew_set.refused_set(uow.conn(), offered) == {"user:rob", "user:ria"}


def test_a_missed_step_is_offered_again_and_the_missed_crew_stays_barred(
    world: RtWorld, clock: Clock
) -> None:
    traveler = world.traveler()
    first = _accepted(world, _crew(world, "rob", "con2"), traveler)
    clock(AFTER)
    _missed(world, "uma", first)
    clock(TODAY)
    again = _again(world, traveler)
    _on(world, "ian", "AcceptAssignment", again)
    _record(world, "ian", traveler, again)
    _barred(world, "con2", again, traveler)


# --- reassigned from ------------------------------------------------------------------------------


def _done_work(world: RtWorld, assignment: str, who: str) -> None:
    _on(world, who, "AcceptAssignment", assignment)
    _on(world, who, "MarkAssignmentDone", assignment)


@pytest.mark.parametrize("links", [1, 2])
def test_whom_the_replaced_assignments_bar_may_not_confirm_the_new_one(
    world: RtWorld, clock: Clock, links: int
) -> None:
    first = _work(world, _crew(world, "rob", "con2"), "crew")
    _on(world, "rob", "AcceptAssignment", first)
    clock(AFTER)
    _missed(world, "uma", first)
    clock(TODAY)
    source = first
    if links == 2:
        source = _work(world, "user:walt", reassigned_from=first)
        world.call("walt", "DeclineAssignment", assignment_id=source, reason="no")
    last = _work(world, "user:ian", reassigned_from=source)
    _done_work(world, last, "ian")
    _says(
        world,
        ForbiddenError,
        ae.MSG_DOER,
        lambda: world.call("con2", "ConfirmAssignment", assignment_id=last, seen=[]),
    )
    with open_uow(world.db, readonly=True) as uow:
        assert "user:con2" not in crew_set.refused_set(uow.conn(), last)
    world.call("con", "ConfirmAssignment", assignment_id=last, seen=[])
    assert _state(world, last) == "Confirmed"


def test_the_step_guard_follows_the_chain(world: RtWorld, clock: Clock) -> None:
    """The replaced assignment holds another step, so only the chain bars its crew here."""
    traveler = world.traveler()
    first = _accepted(world, _crew(world, "rob", "con2"), traveler, "rebar")
    world.call("uma", "CancelAssignment", assignment_id=first, reason="moved")
    again = _again(world, traveler, first)
    _on(world, "ian", "AcceptAssignment", again)
    _record(world, "ian", traveler, again)
    _barred(world, "con2", again, traveler)
    _on(world, "ian", "MarkAssignmentDone", again)
    seen = _seen(world, traveler)
    _says(
        world,
        ForbiddenError,
        ae.MSG_DOER,
        lambda: world.call("con2", "ConfirmAssignment", assignment_id=again, seen=seen),
    )


def test_a_source_in_another_state_is_refused(world: RtWorld, clock: Clock) -> None:
    source = _work(world, "user:rob")

    def no() -> None:
        _says(
            world,
            ae.AssignStateError,
            ae.MSG_STATE,
            lambda: _work(world, "user:ian", reassigned_from=source),
        )

    no()  # Offered
    _on(world, "rob", "AcceptAssignment", source)
    no()
    _says(
        world,
        RecordNotFoundError,
        ae.MSG_UNKNOWN,
        lambda: _work(world, "user:ian", reassigned_from=MADE_UP),
    )


def test_a_hidden_source_answers_as_a_made_up_one_and_its_key_is_not_told(
    new_db: Any, schema_dir: Any, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = new_db()
    create_schema(db)
    walk = WalkWorld(db)
    walk.people()
    walk.editions()
    walk.build()
    walk.classify(monkeypatch)
    walk.call("dora", "CancelAssignment", assignment_id=walk.secret_assignment, reason="moved")
    for source in (walk.secret_assignment, MADE_UP):
        _says(
            walk,
            RecordNotFoundError,
            ae.MSG_UNKNOWN,
            lambda s=source: _work(walk, "user:ian", reassigned_from=s),
        )
    made = walk.call(
        "dora",
        "OfferAssignment",
        assignee_id="user:ian",
        window_start="2026-03-12",
        window_end=END,
        lines=[{"kind": "work", "text": "Sweep"}],
        reassigned_from=walk.secret_assignment,
    )
    new = str(made.stream_id)
    key = _key(walk, walk.secret_assignment)
    seen = _detail(walk, new, READERS["user"])
    assert seen.reassigned_from_key is None
    assert key not in repr(seen) and walk.secret_assignment not in repr(seen)
    assert not any("reassigned from" in line for line in assignment_lines(seen))
    told = _detail(walk, new, READERS["controller"])
    assert told.reassigned_from_key == key
    assert f"reassigned from  {key}" in assignment_lines(told)


# --- who was on the way or on site ---------------------------------------------------------------


def _zone(world: RtWorld, zone: str) -> None:
    with open_uow(world.db) as uow:
        set_setting(
            uow, key=sitetime.KEY_TIME_ZONE, layer=SCOPE, value=zone, reason="test",
            actor="user:ada", source="test",
        )  # fmt: skip


@pytest.mark.parametrize("command", [WAY, SITE])
def test_who_was_on_the_way_or_on_site_never_signs_after_a_zone_change(
    world: RtWorld, clock: Clock, command: str
) -> None:
    """Accepted on the 11th in Auckland; the zone is corrected and it is the 10th again, the last
    day of ``con2``, who reports. The window and the day of the accept hold ``con2`` no more."""
    _zone(world, "Pacific/Auckland")
    clock("2027-03-08")
    crew = _crew(world, "rob", "ria", "con2")
    clock("2027-03-10")
    traveler = world.traveler()
    offered = _offer(world, crew, traveler, "formwork", start="2027-03-12", end="2027-03-14")
    _on(world, "rob", "AcceptAssignment", offered)
    _zone(world, "America/Vancouver")
    _member(world, "EndCrewMember", crew, "con2")
    with open_uow(world.db, readonly=True) as uow:
        assert "user:con2" not in crew_set.refused_set(uow.conn(), offered)
    _on(world, "con2", command, offered)
    clock("2027-03-12")
    _record(world, "ria", traveler, offered)
    _on(world, "ria", "MarkAssignmentDone", offered)
    _barred(world, "con2", offered, traveler)


# --- rebuild --------------------------------------------------------------------------------------


def test_a_rebuild_gives_the_live_rows_and_the_reads_show_them(
    world: RtWorld, clock: Clock
) -> None:
    first = _work(world, "user:rob")
    _on(world, "rob", "AcceptAssignment", first)
    _on(world, "rob", WAY, first)
    _on(world, "rob", SITE, first)
    clock(AFTER)
    _missed(world, "uma", first)
    clock(TODAY)
    again = _work(world, "user:ian", reassigned_from=first)
    found = _detail(world, first, READERS["system"])
    assert found.on_the_way_at and found.on_site_at and found.missed_reason == "nobody came"
    lines = assignment_lines(found)
    assert "missed  nobody came" in lines
    assert any(line.startswith("on the way  2026-03-10") for line in lines)
    assert any(line.startswith("on site  2026-03-10") for line in lines)
    assert _detail(world, again, READERS["system"]).reassigned_from_key == _key(world, first)

    def table() -> list[dict[str, Any]]:
        return world.rows("SELECT * FROM cur_assign_assignment ORDER BY id")

    before = table()
    rebuild_projections(world.db)
    assert table() == before
    assert [_state(world, a) for a in (first, again)] == ["Missed", "Offered"]
