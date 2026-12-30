"""Who may record, confirm, refuse or waive a step that is on an assignment (P2-RT2A S1)."""

from __future__ import annotations

from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_core.auth.errors import ForbiddenError
from tl_mod_assign import errors as ae
from tl_mod_assign.step_guard import guard
from tl_mod_assign.testing import RtWorld
from tl_mod_route import errors as e
from tl_mod_route.step_guards import CONFIRM, RECORD, StepAsk

CONFIRM_THE_ASSIGNMENT = "this step is on an assignment; confirm the assignment"
ASSIGNEE = "the person a step was assigned to may not confirm it"
DOER = "the person who did a step may not confirm it"
MISMATCH = "that assignment does not give this person this step"


def _offer(world: RtWorld, traveler: str, to: str = "rob", key: str = "formwork") -> str:
    made = world.call(
        "uma",
        "OfferAssignment",
        assignee_id=f"user:{to}",
        window_start="2026-12-02",
        window_end="2026-12-03",
        lines=[{"kind": "step", "traveler_id": traveler, "step_key": key}],
    )
    return str(made.stream_id)


def _act(world: RtWorld, who: str, command: str, traveler: str, **more: Any) -> None:
    fields: dict[str, Any] = {"traveler_id": traveler, "step_key": "formwork", "attempt": 1}
    world.call(who, command, **fields, **more)


def _confirm(world: RtWorld, who: str, traveler: str) -> None:
    seen = world.fact_ids(traveler, "formwork")
    _act(world, who, "ConfirmStep", traveler, seen_fact_event_ids=seen)


def _refused(world: RtWorld, traveler: str, error: type[Exception], text: str, who: str) -> None:
    events = world.count("events")
    with pytest.raises(error) as caught:
        _confirm(world, who, traveler)
    assert str(caught.value) == text
    assert world.count("events") == events


def _done(world: RtWorld, traveler: str, assignment: str) -> None:
    world.call("rob", "AcceptAssignment", assignment_id=assignment)
    world.step("rob", traveler, "formwork", assignment_id=assignment)
    world.call("rob", "MarkAssignmentDone", assignment_id=assignment)


def _seen(world: RtWorld, traveler: str) -> list[dict[str, Any]]:
    return [
        {
            "traveler_id": traveler,
            "step_key": "formwork",
            "attempt": 1,
            "seen_fact_event_ids": world.fact_ids(traveler, "formwork"),
        }
    ]


def test_a_step_on_an_open_assignment_is_confirmed_with_the_assignment(world: RtWorld) -> None:
    traveler = world.traveler()
    assignment = _offer(world, traveler)
    world.step("ria", traveler, "formwork")
    _refused(world, traveler, e.RouteStateError, CONFIRM_THE_ASSIGNMENT, "con")  # Offered
    world.call("rob", "AcceptAssignment", assignment_id=assignment)
    _refused(world, traveler, e.RouteStateError, CONFIRM_THE_ASSIGNMENT, "con")  # Accepted
    world.step("rob", traveler, "formwork", assignment_id=assignment)
    world.call("rob", "MarkAssignmentDone", assignment_id=assignment)
    _refused(world, traveler, e.RouteStateError, CONFIRM_THE_ASSIGNMENT, "con")  # Done
    world.call("con", "ConfirmAssignment", assignment_id=assignment, seen=_seen(world, traveler))
    assert world.step_state(traveler, "formwork") == "confirmed"


def test_only_the_assignment_being_confirmed_is_passed_over(world: RtWorld) -> None:
    traveler = world.traveler()
    own = _offer(world, traveler)
    with open_uow(world.db, readonly=True) as uow:
        for confirming, stopped in ((own, False), ("another", True), (None, True)):
            item = StepAsk("project:P1", traveler, "formwork", confirming)
            found = guard(uow.conn(), "user:con", CONFIRM, [item])
            assert [r.text for r in found.values()] == [CONFIRM_THE_ASSIGNMENT] * stopped


def test_after_a_cancel_an_outsider_confirms_the_step(world: RtWorld) -> None:
    traveler = world.traveler()
    assignment = _offer(world, traveler)
    world.step("ria", traveler, "formwork")
    world.call("uma", "CancelAssignment", assignment_id=assignment, reason="changed plan")
    _confirm(world, "con", traveler)
    assert world.step_state(traveler, "formwork") == "confirmed"


def test_an_assignee_who_recorded_nothing_never_confirms_refuses_or_waives(
    world: RtWorld,
) -> None:
    traveler = world.traveler()
    assignment = _offer(world, traveler, to="con2")
    world.call("con2", "AcceptAssignment", assignment_id=assignment)
    world.step("rob", traveler, "formwork")
    # the set rule comes ahead of the open line
    _refused(world, traveler, ForbiddenError, ASSIGNEE, "con2")
    world.call("uma", "CancelAssignment", assignment_id=assignment, reason="changed plan")
    events = world.count("events")
    _refused(world, traveler, ForbiddenError, ASSIGNEE, "con2")
    with pytest.raises(ForbiddenError) as refused:
        _act(world, "con2", "RefuseStep", traveler, reason="no")
    assert str(refused.value) == ASSIGNEE
    with pytest.raises(ForbiddenError) as waived:
        _act(world, "con2", "WaiveStep", traveler, reason="no")
    assert str(waived.value) == DOER
    assert world.count("events") == events


@pytest.mark.parametrize("act", ["RefuseStep", "WaiveStep"])
def test_an_outsider_may_refuse_or_waive_under_an_open_assignment(world: RtWorld, act: str) -> None:
    traveler = world.traveler()
    _done(world, traveler, _offer(world, traveler))
    _act(world, "con", act, traveler, reason="not as drawn")


def test_refused_done_work_is_cancelled_and_offered_again(world: RtWorld) -> None:
    traveler = world.traveler()
    assignment = _offer(world, traveler)
    _done(world, traveler, assignment)
    _act(world, "con", "RefuseStep", traveler, reason="not as drawn")
    with pytest.raises(ForbiddenError, match=ae.MSG_NOT_OFFERER):
        world.call("rob", "CancelAssignment", assignment_id=assignment, reason="no")
    world.call("uma", "CancelAssignment", assignment_id=assignment, reason="refused")
    assert world.state_of(assignment, "Offered") == "Cancelled"
    _offer(world, traveler, to="ria")


def test_a_hidden_or_unknown_cited_assignment_answers_as_before(world: RtWorld) -> None:
    traveler = world.traveler()
    for wanted in (world.hidden_record(), "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"):
        with pytest.raises(e.RouteRuleError) as caught:
            world.step("rob", traveler, "formwork", assignment_id=wanted)
        assert str(caught.value) == MISMATCH


def test_the_cited_assignment_must_give_this_person_this_step(world: RtWorld) -> None:
    traveler = world.traveler()
    assignment = _offer(world, traveler)

    def refused(who: str, key: str) -> None:
        with pytest.raises(e.RouteRuleError) as caught:
            world.step(who, traveler, key, assignment_id=assignment)
        assert str(caught.value) == MISMATCH

    refused("rob", "formwork")  # not accepted
    world.call("rob", "AcceptAssignment", assignment_id=assignment)
    refused("ria", "formwork")  # not the assignee
    refused("rob", "rebar")  # no line of this step
    with open_uow(world.db, readonly=True) as uow:  # not in this scope
        item = StepAsk("project:P999", traveler, "formwork", assignment)
        assert list(guard(uow.conn(), "user:rob", RECORD, [item])) == [item]
    world.step("rob", traveler, "formwork", assignment_id=assignment)
    world.call("rob", "MarkAssignmentDone", assignment_id=assignment)
    refused("rob", "formwork")  # done, no longer accepted
    assert ae.MSG_CONFIRM_ASSIGNMENT == CONFIRM_THE_ASSIGNMENT
