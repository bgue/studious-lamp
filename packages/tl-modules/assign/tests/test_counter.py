"""Decline, counter and the answer to a counter (P2-RT2A S4, ADR-0070 decision 3).

The clock is moved by ``at``. The crew is ``rob`` (the foreman) and ``ria`` unless a test says
otherwise; ``uma`` offers, ``con`` is a controller outside the crew.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from test_crew_assignee import (  # pyright: ignore[reportMissingImports]
    ASSIGNEE,
    END,
    LATE,
    MADE_UP,
    START,
    TODAY,
    Clock,
    _barred,
    _confirm,
    _crew,
    _member,
    _offer,
    _on,
    _says,
    at,
)
from tl_adapters.db import create_schema, open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core import sitetime
from tl_core.auth.errors import ForbiddenError
from tl_core.services.errors import RecordNotFoundError
from tl_core.settings.service import lock_setting, set_setting
from tl_mod_assign import crew_set, views
from tl_mod_assign import errors as ae
from tl_mod_assign.cli import assignment_lines
from tl_mod_assign.handlers import life
from tl_mod_assign.testing import RtWorld
from tl_mod_assign.walk_world import WalkWorld
from tl_mod_route import errors as e
from tl_mod_route.handlers import step
from tl_testkit.clock import pinned_clock
from tl_testkit.quality.punch_world import SCOPE

__all__ = ["at"]  # the clock fixture of the crew tests

DECLINE, COUNTER, ANSWER = "DeclineAssignment", "CounterAssignment", "AnswerCounter"
NEW_START, NEW_END = "2026-03-20", "2026-03-22"


def _decline(world: RtWorld, who: str, assignment: str) -> Any:
    return world.call(who, DECLINE, assignment_id=assignment, reason="no crane")


def _counter(
    world: RtWorld,
    who: str,
    assignment: str,
    start: str = NEW_START,
    end: str = NEW_END,
    **more: Any,
) -> Any:
    fields = {"window_start": start, "window_end": end, "reason": "later", **more}
    return world.call(who, COUNTER, assignment_id=assignment, **fields)


def _answer(world: RtWorld, who: str, assignment: str, accept: bool = True) -> Any:
    return world.call(who, ANSWER, assignment_id=assignment, accept=accept)


def _person(world: RtWorld, traveler: str, *keys: str, **more: Any) -> str:
    return _offer(world, "user:rob", traveler, *keys, kind="person", **more)


def _state(world: RtWorld, assignment: str) -> str:
    return world.state_of(assignment, "Offered")


def _row(world: RtWorld, assignment: str) -> dict[str, Any]:
    return world.rows("SELECT * FROM cur_assign_assignment WHERE id = :i", i=assignment)[0]


def _payload(world: RtWorld, assignment: str, kind: str) -> dict[str, Any]:
    found = world.rows(
        "SELECT payload FROM events WHERE stream_id = :i AND event_type = :k",
        i=assignment,
        k=kind,
    )[-1]["payload"]
    return dict(json.loads(found) if isinstance(found, str) else found)


def _set(world: RtWorld, assignment: str) -> frozenset[str]:
    with open_uow(world.db, readonly=True) as uow:
        return crew_set.refused_set(uow.conn(), assignment)


def _zone_moves(world: RtWorld) -> None:
    with open_uow(world.db) as uow:
        set_setting(
            uow, key=sitetime.KEY_TIME_ZONE, layer=SCOPE, value="Pacific/Auckland",
            reason="wrong zone", actor="user:ada", source="test",
        )  # fmt: skip


def _fact_and_confirm(world: RtWorld, who: str, traveler: str) -> Any:
    ids = world.fact_ids(traveler, "formwork")
    return world.call(
        who,
        "ConfirmStep",
        traveler_id=traveler,
        step_key="formwork",
        attempt=1,
        seen_fact_event_ids=ids,
    )


# --- who declines and counters --------------------------------------------------------------------


@pytest.mark.parametrize("command", [DECLINE, COUNTER])
def test_the_person_or_the_foreman_today_and_nobody_else(
    world: RtWorld, at: Clock, command: str
) -> None:
    act = _decline if command == DECLINE else _counter
    traveler = world.traveler()
    person = _person(world, traveler)
    for who in ("ria", "con"):
        _says(world, ForbiddenError, ae.MSG_NOT_ASSIGNEE, lambda w=who: act(world, w, person))
    act(world, "rob", person)
    crew = _offer(world, _crew(world), traveler, "rebar")
    _says(world, ForbiddenError, ae.MSG_NOT_FOREMAN, lambda: act(world, "ria", crew))
    _says(world, ForbiddenError, ae.MSG_NOT_ASSIGNEE, lambda: act(world, "ian", crew))
    act(world, "rob", crew)
    done = "Declined" if command == DECLINE else "Countered"
    assert [_state(world, a) for a in (person, crew)] == [done, done]
    said = _payload(world, crew, f"Assignment.{done}")
    assert said["declined_by" if command == DECLINE else "countered_by"] == "user:rob"
    assert said["at"].startswith(TODAY) and said["feed_policy"] == "none"


def test_the_moves(world: RtWorld, at: Clock) -> None:
    traveler = world.traveler()
    first = _person(world, traveler)

    def no(run: Any) -> None:
        _says(world, ae.AssignStateError, ae.MSG_STATE, run)

    no(lambda: _answer(world, "uma", first))  # Offered
    _counter(world, "rob", first)
    no(lambda: _counter(world, "rob", first))  # one counter at a time
    no(lambda: _on(world, "rob", "AcceptAssignment", first))
    no(lambda: _on(world, "rob", "MarkAssignmentDone", first))
    _decline(world, "rob", first)  # from Countered
    assert _state(world, first) == "Declined"
    assert _row(world, first)["decline_reason"] == "no crane"
    for run in (
        lambda: _decline(world, "rob", first),
        lambda: _counter(world, "rob", first),
        lambda: _on(world, "rob", "AcceptAssignment", first),
        lambda: _answer(world, "uma", first),
        lambda: world.call("uma", "CancelAssignment", assignment_id=first, reason="x"),
    ):
        no(run)
    second = _person(world, traveler)
    _on(world, "rob", "AcceptAssignment", second)
    no(lambda: _counter(world, "rob", second))
    no(lambda: _decline(world, "rob", second))
    third = _person(world, traveler, "rebar")
    _counter(world, "rob", third)
    world.call("uma", "CancelAssignment", assignment_id=third, reason="off")
    assert _state(world, third) == "Cancelled"


def test_a_counter_cannot_end_before_it_starts(world: RtWorld, at: Clock) -> None:
    offered = _person(world, world.traveler())
    _says(
        world,
        ae.AssignRuleError,
        ae.MSG_WINDOW,
        lambda: _counter(world, "rob", offered, NEW_END, NEW_START),
    )


# --- the answer -----------------------------------------------------------------------------------


@pytest.mark.parametrize(("counter_shift", "kept"), [(None, "day"), ("night", "night")])
def test_accept_takes_the_new_window_and_reject_keeps_the_old(
    world: RtWorld, at: Clock, counter_shift: str | None, kept: str
) -> None:
    traveler = world.traveler()
    made = world.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:rob",
        window_start=START,
        window_end=END,
        shift="day",
        lines=[{"kind": "step", "traveler_id": traveler, "step_key": "formwork"}],
    )
    offered = str(made.stream_id)
    before = _row(world, offered)
    more = {} if counter_shift is None else {"shift": counter_shift}
    counter_columns = ("counter_start", "counter_end", "counter_shift", "counter_reason")

    _counter(world, "rob", offered, **more)
    row = _row(world, offered)
    assert [row[c] for c in counter_columns] == [NEW_START, NEW_END, counter_shift, "later"]
    assert (row["window_start"], row["window_end"]) == (START, END)  # nothing changes yet

    _answer(world, "uma", offered, accept=False)
    row = _row(world, offered)
    assert _state(world, offered) == "Offered"
    assert [row[c] for c in counter_columns] == [None] * 4
    for column in ("window_start", "window_end", "shift", "accepted_at"):
        assert row[column] == before[column]
    said = _payload(world, offered, "Assignment.CounterAnswered")
    assert (said["accept"], said["answered_by"]) == (False, "user:uma")
    assert (said["window_start"], said["window_end"], said["shift"]) == (START, END, "day")

    _counter(world, "rob", offered, **more)
    _answer(world, "con", offered)  # a controller who did not offer it
    row = _row(world, offered)
    assert _state(world, offered) == "Accepted"
    assert (row["window_start"], row["window_end"], row["shift"]) == (NEW_START, NEW_END, kept)
    assert str(row["accepted_at"]).startswith(TODAY)
    assert [row[c] for c in counter_columns] == [None] * 4
    said = _payload(world, offered, "Assignment.CounterAnswered")
    assert (said["window_start"], said["window_end"], said["shift"]) == (NEW_START, NEW_END, kept)


@pytest.mark.parametrize("accept", [True, False])
def test_only_the_offerer_or_a_controller_outside_the_work_answers(
    world: RtWorld, at: Clock, accept: bool
) -> None:
    world.grant("rob", "assign", "superuser")  # the assignee holds controller
    traveler = world.traveler()
    person = _person(world, traveler)
    _counter(world, "rob", person)
    decider, own = ae.MSG_NOT_DECIDER, ae.MSG_OWN_WORK
    _says(world, ForbiddenError, decider, lambda: _answer(world, "ian", person, accept))
    _says(world, ForbiddenError, own, lambda: _answer(world, "rob", person, accept))
    crew = _offer(world, _crew(world, "rob", "con2"), traveler, "rebar")
    _counter(world, "rob", crew)
    _says(world, ForbiddenError, own, lambda: _answer(world, "con2", crew, accept))  # a member
    _answer(world, "con", person, accept)
    _answer(world, "uma", crew, accept)


@pytest.mark.parametrize("accept", [True, False])
def test_a_member_on_the_proposed_days_only_does_not_answer(
    world: RtWorld, at: Clock, accept: bool
) -> None:
    traveler = world.traveler()
    crew = _crew(world, "rob")
    offered = _offer(world, crew, traveler, "formwork")
    _member(
        world, "AddCrewMember", crew, "con", from_day=NEW_START
    )  # a controller who joins after the offered window
    _counter(world, "rob", offered)
    assert "user:con" not in _set(world, offered)
    _says(world, ForbiddenError, ae.MSG_OWN_WORK, lambda: _answer(world, "con", offered, accept))
    _answer(world, "uma", offered, accept)


@pytest.mark.parametrize("accept", [True, False])
@pytest.mark.parametrize(("first", "last"), [(None, TODAY), ("2026-03-16", "2026-03-18")])
def test_a_member_today_or_between_the_windows_does_not_answer(
    world: RtWorld, at: Clock, first: str | None, last: str, accept: bool
) -> None:
    """Accepting would bar them: the set then starts on the day of the answer."""
    crew = _crew(world, "rob") if first else _crew(world, "rob", "con")
    if first:
        _member(world, "AddCrewMember", crew, "con", from_day=first)
    _member(world, "EndCrewMember", crew, "con", to_day=last)
    offered = _offer(world, crew, world.traveler())
    _counter(world, "rob", offered)
    _says(world, ForbiddenError, ae.MSG_OWN_WORK, lambda: _answer(world, "con", offered, accept))


def test_an_answer_to_another_proposal_than_the_one_that_stands_is_refused(
    world: RtWorld, at: Clock
) -> None:
    offered = _person(world, world.traveler())
    _counter(world, "rob", offered)
    old = {"accept": True, "window_start": NEW_START, "window_end": NEW_END}
    _answer(world, "con", offered, accept=False)
    _counter(world, "rob", offered, "2026-06-01", "2026-06-30")
    _says(
        world, ae.AssignStateError, ae.MSG_STATE,
        lambda: world.call("uma", ANSWER, assignment_id=offered, **old),
    )  # fmt: skip
    world.call(
        "uma",
        ANSWER,
        assignment_id=offered,
        accept=True,
        window_start="2026-06-01",
        window_end="2026-06-30",
    )
    assert _state(world, offered) == "Accepted"


def test_an_offerer_who_is_the_assignee_does_not_answer(world: RtWorld, at: Clock) -> None:
    mine = _offer(world, "user:uma", world.traveler(), kind="person")
    _counter(world, "uma", mine)
    _says(world, ForbiddenError, ae.MSG_OWN_WORK, lambda: _answer(world, "uma", mine))


def test_accept_reads_the_assignee_again_on_the_countered_window(
    new_db: Any, schema_dir: Any, at: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = new_db()
    create_schema(db)
    walk = WalkWorld(db)
    walk.people()
    walk.editions()
    walk.build()
    walk.classify(monkeypatch)
    walk.call("dora", "CancelAssignment", assignment_id=walk.secret_assignment, reason="free")
    traveler = walk.secret_traveler

    def refused(assignment: str) -> None:
        _says(
            walk,
            ae.AssignRuleError,
            ae.MSG_UNKNOWN_ASSIGNEE,
            lambda: _answer(walk, "dora", assignment),
        )
        assert _state(walk, assignment) == "Countered"

    # a member who joins only on the new window and may not read the work
    crew = _crew(walk, "ada", foreman="ada", name="A")
    _member(walk, "AddCrewMember", crew, "rob", from_day=NEW_START)
    offered = _offer(walk, crew, traveler, who="dora")  # not in on the old window
    _counter(walk, "ada", offered)
    refused(offered)
    _answer(walk, "dora", offered, accept=False)
    _counter(walk, "ada", offered, START, END)
    _answer(walk, "dora", offered)
    # a person who could read the work when it was countered and no longer can
    open_one = walk.open_traveler_on_new_item()
    person = _offer(walk, "user:rob", open_one, kind="person", who="dora")
    _counter(walk, "rob", person)
    item = walk.scalar("SELECT subject_id FROM cur_route_traveler WHERE id = :i", i=open_one)
    walk.set_class(str(item), "restricted")
    refused(person)


# --- the refused set ------------------------------------------------------------------------------


def test_after_an_accepted_counter_both_windows_count(world: RtWorld, at: Clock) -> None:
    crew = _crew(world, "rob", "ria", "con2", "con")
    _member(world, "EndCrewMember", crew, "con2", to_day="2026-03-13")  # old window
    _member(world, "EndCrewMember", crew, "con", to_day=TODAY)
    _member(world, "AddCrewMember", crew, "ian", from_day="2026-03-21")  # new window
    offered = _offer(world, crew, world.traveler())
    _counter(world, "rob", offered)
    at(LATE)  # the accept day: after con2 left
    _answer(world, "uma", offered)
    assert _set(world, offered) == {"user:rob", "user:ria", "user:con2", "user:ian"}


@pytest.mark.parametrize("cancelled", [False, True])
def test_who_was_in_the_crew_on_the_offered_days_never_signs_after_a_counter(
    world: RtWorld, at: Clock, cancelled: bool
) -> None:
    """``con2`` may have worked under the offer before the other window was agreed."""
    traveler = world.traveler()
    crew = _crew(world, "rob", "ria", "con2")
    offered = _offer(world, crew, traveler, "formwork")
    at(START)
    _member(world, "EndCrewMember", crew, "con2")
    at(LATE)
    _counter(world, "rob", offered, LATE, NEW_END)
    _answer(world, "uma", offered)
    world.step("ria", traveler, "formwork", assignment_id=offered)
    world.call("ria", "MarkAssignmentDone", assignment_id=offered)
    if cancelled:
        world.call("uma", "CancelAssignment", assignment_id=offered, reason="other crew")
        _says(world, ForbiddenError, ASSIGNEE, lambda: _fact_and_confirm(world, "con2", traveler))
    else:
        _barred(world, "con2", offered, traveler)
        _says(
            world, ForbiddenError, ae.MSG_DOER,
            lambda: _confirm(world, "con2", offered, traveler),
        )  # fmt: skip


@pytest.mark.parametrize("cancelled", [False, True])
def test_who_was_in_the_crew_on_the_day_the_work_was_done_never_signs(
    world: RtWorld, at: Clock, monkeypatch: pytest.MonkeyPatch, cancelled: bool
) -> None:
    """Work recorded late names a day before the offer, when ``con2`` was still in the crew."""
    traveler = world.traveler()
    crew = _crew(world, "rob", "ria", "con2")
    at("2026-03-11")
    _member(world, "EndCrewMember", crew, "con2")
    at(START)
    offered = _offer(world, crew, traveler, "formwork")
    world.call("rob", "AcceptAssignment", assignment_id=offered)
    assert "user:con2" not in _set(world, offered)
    done = datetime(2026, 3, 11, 16, tzinfo=UTC)
    monkeypatch.setattr(step, "utcnow", lambda: done + timedelta(days=1))
    world.step("ria", traveler, "formwork", assignment_id=offered, done_at=done)
    world.call("ria", "MarkAssignmentDone", assignment_id=offered)
    assert _set(world, offered) == {"user:rob", "user:ria", "user:con2"}
    if cancelled:
        world.call("uma", "CancelAssignment", assignment_id=offered, reason="other crew")
        _says(world, ForbiddenError, ASSIGNEE, lambda: _fact_and_confirm(world, "con2", traveler))
    else:
        _barred(world, "con2", offered, traveler)


def test_an_answer_names_both_days_of_the_proposal_or_none(world: RtWorld, at: Clock) -> None:
    offered = _person(world, world.traveler())
    _counter(world, "rob", offered)
    for field in ({"window_start": NEW_START}, {"window_end": NEW_END}):
        with pytest.raises(ValueError, match="come together"):
            world.call("uma", ANSWER, assignment_id=offered, accept=True, **field)
    assert _state(world, offered) == "Countered"


def test_a_countered_window_earlier_than_the_offered_one_keeps_the_offered_days(
    world: RtWorld, at: Clock
) -> None:
    crew = _crew(world)
    offered = _offer(world, crew, world.traveler(), start=NEW_START, end=NEW_END)
    _counter(world, "rob", offered, START, END)
    _answer(world, "uma", offered)
    _member(world, "AddCrewMember", crew, "ian", from_day=NEW_START)
    assert _set(world, offered) == {"user:rob", "user:ria", "user:ian"}


def test_who_countered_counts_as_who_accepted_and_the_answer_day_holds(
    world: RtWorld, at: Clock
) -> None:
    crew = _crew(world, "rob", "ria", "con2")
    traveler = world.traveler()
    offered = _offer(world, crew, traveler)
    _counter(world, "rob", offered)
    _member(world, "SetForeman", crew, "ria")
    _member(world, "EndCrewMember", crew, "rob")  # gone before the answer day and the window
    at("2026-03-11")
    _member(world, "EndCrewMember", crew, "con2")  # in on the answer day
    _answer(world, "con", offered)
    assert _set(world, offered) == {"user:rob", "user:ria", "user:con2"}  # not the answerer
    _zone_moves(world)  # the answer day stays the day it was on the site then
    assert "user:con2" in _set(world, offered)


@pytest.mark.parametrize("bars", [True, False])
def test_a_declined_offer_follows_the_withdrawn_switch(
    world: RtWorld, at: Clock, monkeypatch: pytest.MonkeyPatch, bars: bool
) -> None:
    monkeypatch.setattr(crew_set, "WITHDRAWN_OFFER_BARS", bars)
    traveler = world.traveler()
    offered = _offer(world, _crew(world, "rob", "con2"), traveler)
    _decline(world, "rob", offered)
    assert _set(world, offered) == ({"user:rob", "user:con2"} if bars else set())
    world.step("ian", traveler, "formwork")
    if bars:
        _says(world, ForbiddenError, ASSIGNEE, lambda: _fact_and_confirm(world, "con2", traveler))
    else:
        _fact_and_confirm(world, "con2", traveler)


@pytest.mark.parametrize("day", [TODAY, LATE])
def test_the_set_stops_growing_after_the_day_it_was_declined(
    world: RtWorld, at: Clock, day: str
) -> None:
    crew = _crew(world)
    offered = _offer(world, crew, world.traveler())
    at(day)
    _decline(world, "rob", offered)
    assert max(END, day) < "2026-03-17"
    _member(world, "AddCrewMember", crew, "con2", from_day="2026-03-17")
    _member(world, "AddCrewMember", crew, "ian", from_day="2026-03-25")
    at("2026-03-25")  # an open assignment's set would run to today
    assert _set(world, offered) == {"user:rob", "user:ria"}


def test_the_decline_day_is_the_site_day_of_then(world: RtWorld, at: Clock) -> None:
    crew = _crew(world)
    offered = _offer(world, crew, world.traveler(), start="2026-03-05", end="2026-03-06")
    _decline(world, "rob", offered)
    _member(world, "AddCrewMember", crew, "con2", from_day="2026-03-11")
    _zone_moves(world)
    assert "user:con2" not in _set(world, offered)


# --- the open states ------------------------------------------------------------------------------


def test_a_countered_step_stays_taken_and_a_declined_one_is_free(world: RtWorld, at: Clock) -> None:
    traveler = world.traveler()
    offered = _person(world, traveler, start=TODAY)
    _counter(world, "rob", offered)

    def today() -> list[str]:
        with open_uow(world.db, readonly=True) as uow:
            viewer = cf.viewer_for_actor(uow.conn(), "user:rob")
            found = views.my_work_today(uow.conn(), SCOPE, "user:rob", TODAY, viewer=viewer)
        return [d.row.state for d in found]

    def detail() -> views.AssignmentDetail:
        key = str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=offered))
        with open_uow(world.db, readonly=True) as uow:
            viewer = cf.viewer_for_actor(uow.conn(), "user:uma")
            found = views.assignment_detail(uow.conn(), SCOPE, key, viewer=viewer)
        assert found is not None
        return found

    assert today() == ["Countered"]
    said = detail()
    assert (said.counter_start, said.counter_end, said.counter_shift, said.counter_reason) == (
        NEW_START, NEW_END, None, "later"
    )  # fmt: skip
    assert f"counter  {NEW_START} to {NEW_END}" in assignment_lines(said)
    assert not any(line.startswith("declined") for line in assignment_lines(said))
    taken, open_line = ae.MSG_STEP_ON_ASSIGNMENT, ae.MSG_CONFIRM_ASSIGNMENT
    _says(world, ae.AssignStateError, taken, lambda: _person(world, traveler))
    world.step("ian", traveler, "formwork")
    _says(world, e.RouteStateError, open_line, lambda: _fact_and_confirm(world, "con", traveler))
    _says(
        world,
        e.RouteRuleError,
        e.MSG_ASSIGNMENT_MISMATCH,
        lambda: world.step("rob", traveler, "formwork", assignment_id=offered),
    )
    _decline(world, "rob", offered)
    assert today() == []
    assert "declined  no crane" in assignment_lines(detail())
    _fact_and_confirm(world, "con", traveler)
    again = _person(world, traveler, "rebar")
    _decline(world, "rob", again)
    _person(world, traveler, "rebar")


# --- the day an event names -----------------------------------------------------------------------


def _lock_company_zone(world: RtWorld) -> None:
    with open_uow(world.db) as uow:
        lock_setting(
            uow, key=sitetime.KEY_TIME_ZONE, locked=True, bounds=None, reason="one zone",
            actor="user:ada", source="test",
        )  # fmt: skip


def _zones(world: RtWorld) -> None:
    """The project's site in Vancouver; the company's zone, which it does not yet impose, in
    Auckland. Both are set now, so both are in force on the (later) days of the test."""
    for layer, zone in ((SCOPE, "America/Vancouver"), ("company", "Pacific/Auckland")):
        with open_uow(world.db) as uow:
            set_setting(
                uow, key=sitetime.KEY_TIME_ZONE, layer=layer, value=zone, reason="test",
                actor="user:ada", source="test",
            )  # fmt: skip


@pytest.fixture
def march() -> Iterator[None]:
    """One instant for every record of the ledger, before the days the test counts."""
    with pinned_clock(datetime(2027, 3, 1, 12, tzinfo=UTC)):
        yield


@pytest.mark.usefixtures("march")  # set up before ``world``, which writes the first records
@pytest.mark.parametrize("named", [True, False])
def test_a_later_lock_of_the_company_zone_lets_no_member_out(
    world: RtWorld, at: Clock, monkeypatch: pytest.MonkeyPatch, named: bool
) -> None:
    """Noon UTC of the 10th is the 10th in Vancouver and the 11th in Auckland. An event without
    ``day`` is still folded, in the zone of then, and a lock (which has no date) moves it."""
    if not named:
        moment = life._moment  # pyright: ignore[reportPrivateUsage]
        monkeypatch.setattr(life, "_moment", lambda u, c: {"at": moment(u, c)["at"]})
    _zones(world)
    at("2027-03-10")
    noon = datetime(2027, 3, 10, 12, tzinfo=UTC)
    monkeypatch.setattr(step, "utcnow", lambda: noon)  # the work is done that day too
    crew = _crew(world, "rob", "ria", "con2")
    _member(world, "EndCrewMember", crew, "con2")  # the last day is the day of the accept
    traveler = world.traveler()
    assignment = _offer(world, crew, traveler, start="2027-03-12", end="2027-03-14")
    _on(world, "rob", "AcceptAssignment", assignment)
    world.step("ria", traveler, "formwork", assignment_id=assignment)
    _on(world, "ria", "MarkAssignmentDone", assignment)
    accepted = _payload(world, assignment, "Assignment.Accepted")
    assert accepted.get("day") == ("2027-03-10" if named else None)
    assert "user:con2" in _set(world, assignment)
    _lock_company_zone(world)
    if not named:
        assert "user:con2" not in _set(world, assignment)
        return
    _says(world, ForbiddenError, ASSIGNEE, lambda: _fact_and_confirm(world, "con2", traveler))
    seen = [
        {
            "traveler_id": traveler,
            "step_key": "formwork",
            "attempt": 1,
            "seen_fact_event_ids": world.fact_ids(traveler, "formwork"),
        }
    ]
    _says(
        world,
        ForbiddenError,
        ae.MSG_DOER,
        lambda: world.call("con2", "ConfirmAssignment", assignment_id=assignment, seen=seen),
    )


def test_every_dated_act_names_its_site_day(world: RtWorld, at: Clock) -> None:
    _zones(world)
    at("2027-03-10")
    traveler = world.traveler()
    declined = _person(world, traveler)
    _decline(world, "rob", declined)
    answered = _person(world, traveler)
    _counter(world, "rob", answered)
    _answer(world, "uma", answered)
    world.step("rob", traveler, "formwork", assignment_id=answered)
    _on(world, "rob", "MarkAssignmentDone", answered)
    world.call("uma", "CancelAssignment", assignment_id=answered, reason="x")
    for assignment, kind in (
        (declined, "Declined"),
        (answered, "CounterAnswered"),
        (answered, "Done"),
        (answered, "Cancelled"),
    ):
        said = _payload(world, assignment, f"Assignment.{kind}")
        assert (said["day"], said["at"][:10]) == ("2027-03-10", "2027-03-10"), kind


# --- hidden, rebuild ------------------------------------------------------------------------------


def test_a_hidden_assignment_answers_as_a_made_up_id(
    new_db: Any, schema_dir: Any, at: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = new_db()
    create_schema(db)
    walk = WalkWorld(db)
    walk.people()
    walk.editions()
    walk.build()
    walk.classify(monkeypatch)
    for target in (walk.secret_assignment, MADE_UP):
        for run in (_decline, _counter, _answer):
            for who in ("rob", "con"):
                _says(
                    walk,
                    RecordNotFoundError,
                    ae.MSG_UNKNOWN,
                    lambda r=run, w=who, t=target: r(walk, w, t),
                )


def test_a_rebuild_gives_the_live_rows(world: RtWorld, at: Clock) -> None:
    traveler = world.traveler()
    declined = _person(world, traveler)
    _decline(world, "rob", declined)
    countered = _person(world, traveler)
    _counter(world, "rob", countered, shift="night")
    rejected = _person(world, traveler, "rebar")
    _counter(world, "rob", rejected)
    _answer(world, "uma", rejected, accept=False)
    taken = _person(world, traveler, "embeds")
    _counter(world, "rob", taken)
    _answer(world, "uma", taken)

    def table() -> list[dict[str, Any]]:
        return world.rows("SELECT * FROM cur_assign_assignment ORDER BY id")

    states = [_state(world, a) for a in (declined, countered, rejected, taken)]
    assert states == ["Declined", "Countered", "Offered", "Accepted"]
    before = table()
    rebuild_projections(world.db)
    assert table() == before
    assert [_state(world, a) for a in (declined, countered, rejected, taken)] == states
