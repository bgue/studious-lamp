"""Which act each reader may use now (P2-RT2A S10): ``views.acts_of``.

The crew is ``rob`` (the foreman) and ``ria``; ``uma`` offers, ``con`` is a controller outside the
work, ``con2`` a controller who is a member, ``ian`` a third user, ``vera`` a viewer (no
``assign.offer``). The offered window is 12 to 14 March and the clock starts at 10 March.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

import pytest
from pydantic import ValidationError
from test_crew_assignee import (  # pyright: ignore[reportMissingImports]
    END,
    LATE,
    Clock,
    _crew,
    _offer,
    _on,
    at,
)
from tl_adapters.db import open_uow
from tl_core.text import MSG_RECORD_ID
from tl_mod_assign import views
from tl_mod_assign.commands import (
    CancelAssignment,
    CounterAssignment,
    DeclineAssignment,
    MarkMissed,
    OfferAssignment,
)
from tl_mod_assign.testing import RtWorld
from tl_mod_assign.walk_world import READERS, count_statements
from tl_testkit.quality.punch_world import SCOPE

__all__ = ["at"]  # the clock fixture of the crew tests

AFTER = "2026-03-15"
WHO = ("rob", "ria", "uma", "con", "ian")
HEARS = ("accept", "decline", "counter")
REPORTS = ("on_the_way", "on_site", "done")
CANCEL = ("cancel",)


def _acts(world: RtWorld, assignment: str, who: str) -> tuple[str, ...]:
    with open_uow(world.db, readonly=True) as uow:
        rows = views.assignment_list(uow.conn(), SCOPE, viewer=READERS["system"]).rows
        row = next(r for r in rows if r.id == assignment)
        return views.acts_of(uow.conn(), SCOPE, [row], f"user:{who}").get(row.key, ())


def _is(world: RtWorld, assignment: str, **expected: tuple[str, ...]) -> None:
    """Each of ``WHO`` may do what ``expected`` says, and nothing when it does not name them."""
    found = {who: _acts(world, assignment, who) for who in WHO}
    assert found == {who: expected.get(who, ()) for who in WHO}


def _reason(world: RtWorld, who: str, command: str, assignment: str) -> None:
    world.call(who, command, assignment_id=assignment, reason="why")


def _counter(world: RtWorld, assignment: str) -> None:
    world.call(
        "rob",
        "CounterAssignment",
        assignment_id=assignment,
        window_start="2026-03-13",
        window_end=END,
        reason="later",
    )


def _assigned(world: RtWorld, kind: str) -> str:
    to = _crew(world) if kind == "crew" else "user:rob"
    return _offer(world, to, world.traveler(), kind=kind)


@pytest.mark.parametrize("kind", ["person", "crew"])
def test_each_state_shows_each_reader_their_own_acts(world: RtWorld, at: Clock, kind: str) -> None:
    member = {} if kind == "person" else {"ria": REPORTS}
    assignment = _assigned(world, kind)
    # a member who is not the foreman hears nothing
    _is(world, assignment, rob=HEARS, uma=CANCEL, con=CANCEL)

    _counter(world, assignment)
    _is(world, assignment, rob=("decline",), uma=("answer", *CANCEL), con=("answer", *CANCEL))
    world.call("uma", "AnswerCounter", assignment_id=assignment, accept=False)
    _on(world, "rob", "AcceptAssignment", assignment)

    steps = ((None, REPORTS), ("MarkOnTheWay", REPORTS[1:]), ("MarkOnSite", ("done",)))
    for command, left in steps:
        if command is not None:
            _on(world, "rob", command, assignment)
        theirs = {who: left for who in ("rob", *member)}
        ends = () if command == "MarkOnSite" else CANCEL  # work on site is not cancelled
        at(END)  # the window's last day: not missed yet
        _is(world, assignment, **theirs, uma=ends, con=ends)
        at(AFTER)
        _is(world, assignment, **theirs, uma=("missed", *ends), con=("missed", *ends))
        at("2026-03-10")


@pytest.mark.parametrize("kind", ["person", "crew"])
def test_offer_again_follows_a_declined_missed_or_cancelled_assignment(
    world: RtWorld, at: Clock, kind: str
) -> None:
    declined, cancelled = _assigned(world, kind), None
    _reason(world, "rob", "DeclineAssignment", declined)
    to = "user:rob"
    cancelled = _offer(world, to, world.traveler(), kind="person")
    _reason(world, "uma", "CancelAssignment", cancelled)
    missed = _offer(world, to, world.traveler(), kind="person")
    _on(world, "rob", "AcceptAssignment", missed)
    at(LATE)
    _reason(world, "uma", "MarkMissed", missed)

    everyone = {who: ("offer_again",) for who in WHO}  # each holds assign.offer
    for assignment in (declined, cancelled, missed):
        _is(world, assignment, **everyone)
        assert _acts(world, assignment, "vera") == ()


def test_work_without_a_traveler_is_not_offered_again_and_done_work_is_only_cancelled(
    world: RtWorld, at: Clock
) -> None:
    def work() -> str:
        return _plain(world, "user:rob")

    declined = work()
    _reason(world, "rob", "DeclineAssignment", declined)
    _is(world, declined)
    done = work()
    _on(world, "rob", "AcceptAssignment", done)
    _on(world, "rob", "MarkAssignmentDone", done)
    at(AFTER)
    _is(world, done, uma=CANCEL, con=CANCEL)
    world.call("con", "ConfirmAssignment", assignment_id=done, seen=[])
    _is(world, done)


def test_a_controller_of_the_crew_is_shown_no_answer_and_no_missed(
    world: RtWorld, at: Clock
) -> None:
    crew = _crew(world, "rob", "con2")
    countered = _offer(world, crew, world.traveler())
    _counter(world, countered)
    accepted = _offer(world, crew, world.traveler())
    _on(world, "rob", "AcceptAssignment", accepted)
    at(AFTER)
    assert _acts(world, countered, "con2") == CANCEL
    assert _acts(world, accepted, "con2") == (*REPORTS, *CANCEL)
    assert _acts(world, countered, "con") == ("answer", *CANCEL)
    assert _acts(world, accepted, "con") == ("missed", *CANCEL)


def test_an_offerer_who_may_no_longer_offer_is_shown_no_act(world: RtWorld, at: Clock) -> None:
    offered = _assigned(world, "person")
    assert _acts(world, offered, "uma") == CANCEL
    world.grant("uma", "assign", "viewer")  # the commands ask the word of who may offer
    assert _acts(world, offered, "uma") == ()


def _plain(world: RtWorld, assignee: str, kind: str = "person") -> str:
    made = world.call(
        "uma",
        "OfferAssignment",
        assignee_kind=kind,
        assignee_id=assignee,
        window_start="2026-03-12",
        window_end=END,
        lines=[{"kind": "work", "text": "Sweep"}],
    )
    return str(made.stream_id)


def _fifty(world: RtWorld, at: Clock) -> None:
    """Fifty assignments, five in each of the ten states, to ``rob`` and to two crews in turn."""
    crews = [_crew(world), _crew(world, name="Concrete B")]
    moves: tuple[tuple[str, ...], ...] = (
        (),
        ("counter",),
        ("decline",),
        ("accept",),
        ("accept", "MarkOnTheWay"),
        ("accept", "MarkOnSite"),
        ("accept", "missed"),
        ("accept", "MarkAssignmentDone"),
        ("accept", "MarkAssignmentDone", "confirm"),
        ("cancel",),
    )
    for n in range(50):
        if n % 3 == 0:
            made = _plain(world, "user:rob")
        else:
            made = _plain(world, crews[n % 3 - 1], "crew")
        for move in moves[n % 10]:
            if move == "counter":
                _counter(world, made)
            elif move == "decline":
                _reason(world, "rob", "DeclineAssignment", made)
            elif move == "accept":
                _on(world, "rob", "AcceptAssignment", made)
            elif move == "cancel":
                _reason(world, "uma", "CancelAssignment", made)
            elif move == "confirm":
                world.call("con", "ConfirmAssignment", assignment_id=made, seen=[])
            elif move == "missed":
                at(LATE)
                _reason(world, "uma", "MarkMissed", made)
                at("2026-03-10")
            else:
                _on(world, "rob", move, made)


def test_a_page_of_fifty_reads_offered_by_once_and_folds_only_what_it_needs(
    world: RtWorld, at: Clock
) -> None:
    _fifty(world, at)
    at(AFTER)

    def statements(who: str, states: tuple[str, ...] | None = None) -> list[str]:
        with open_uow(world.db, readonly=True) as uow:
            conn = uow.conn()
            rows = views.assignment_list(conn, SCOPE, viewer=READERS["system"]).rows
            assert Counter(r.state for r in rows) == Counter({s: 5 for s in views.STATES})
            if states is not None:
                rows = [r for r in rows if r.state in states]
            with count_statements(conn) as seen:
                views.acts_of(conn, SCOPE, rows, f"user:{who}")
        return seen

    def ledger(seen: list[str]) -> int:
        return sum("FROM events WHERE stream_id" in s for s in seen)

    def offered_by(seen: list[str]) -> int:
        return sum("offered_by" in s for s in seen)

    third, decider = statements("ian"), statements("con")
    print("statements for 50 rows: third user", len(third), "controller", len(decider))
    assert offered_by(third) == offered_by(decider) == 1
    assert ledger(third) == 2  # the two crews, once each
    # and for the decider the events of each of the 20 rows that await them, nothing else
    assert ledger(decider) == 22
    done = statements("con", ("Done",))  # it may be cancelled: who offered it, and no ledger read
    assert ledger(done) == 0 and offered_by(done) == 1
    quiet = statements("con", ("Confirmed", "Declined", "Cancelled", "Missed"))
    assert ledger(quiet) == 0 and offered_by(quiet) == 0


# --- record ids in free text (P2-READY S3) -------------------------------------------------------

_WINDOW = {"window_start": "2026-03-12", "window_end": "2026-03-14"}
_OFFER: dict[str, Any] = {
    "assignee_id": "user:rob",
    **_WINDOW,
    "lines": [{"kind": "work", "text": "Clean up"}],
}


@pytest.mark.parametrize(
    ("model", "field", "rest"),
    [
        (MarkMissed, "reason", {}),
        (CancelAssignment, "reason", {}),
        (DeclineAssignment, "reason", {}),
        (CounterAssignment, "reason", _WINDOW),
        (CounterAssignment, "shift", {**_WINDOW, "reason": "later"}),
        (OfferAssignment, "shift", _OFFER),
        (OfferAssignment, "place", _OFFER),
        (OfferAssignment, "location_ref", _OFFER),
        (OfferAssignment, "text", _OFFER),
    ],
)
def test_a_record_id_in_an_assignments_free_text_is_refused_by_the_model(
    model: Any, field: str, rest: dict[str, Any]
) -> None:
    base: dict[str, Any] = {"actor": "user:con", "source": "t", "scope": SCOPE, **rest}
    if model is not OfferAssignment:
        base["assignment_id"] = "x"

    def with_text(value: str) -> dict[str, Any]:
        if field == "text":
            return {**base, "lines": [{"kind": "work", "text": value}]}
        return {**base, field: value}

    ident = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    with pytest.raises(ValidationError) as caught:
        model.model_validate(with_text(f"at {ident}"))
    assert MSG_RECORD_ID in str(caught.value) and ident not in str(caught.value)
    model.model_validate(with_text("0" * 26))
