"""ConfirmStep, RefuseStep, hold and lift, and ConfirmAssignment (P2-RT1 S3; ADR-0040 d23)."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError
from tl_adapters.db import open_uow
from tl_core import confidentiality
from tl_core.auth.errors import ForbiddenError
from tl_core.services.errors import RecordNotFoundError
from tl_mod_assign import errors as ae
from tl_mod_assign.commands import ConfirmAssignment
from tl_mod_assign.testing import RtWorld
from tl_mod_route import errors as e
from tl_mod_route.commands import ConfirmStep
from tl_mod_route.handlers.confirm import handle_confirm_step
from tl_testkit.quality.punch_world import SCOPE


def _json(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


def _confirm(
    world: RtWorld, who: str, traveler: str, key: str, attempt: int = 1, **more: Any
) -> Any:
    seen = more.pop("seen", None) or world.fact_ids(traveler, key, attempt)
    return world.call(
        who,
        "ConfirmStep",
        traveler_id=traveler,
        step_key=key,
        attempt=attempt,
        seen_fact_event_ids=seen,
        **more,
    )


def _done_formwork(world: RtWorld, recorder: str = "rob") -> str:
    traveler = world.traveler()
    world.step(recorder, traveler, "formwork")
    return traveler


# --- the confirmation --------------------------------------------------------------------------


def test_a_controller_who_did_not_do_it_confirms(world: RtWorld) -> None:
    traveler = _done_formwork(world)
    made = _confirm(world, "con", traveler, "formwork")
    assert made.events[0].event_type == "Step.Confirmed"
    row = world.step_rows(traveler)[("formwork", 1)]
    assert row["state"] == "confirmed" and row["confirmed_by"] == "user:con"
    assert world.step_state(traveler, "formwork") == "confirmed"
    assert world.state(traveler) == "In progress"


def test_the_confirmation_names_the_facts_seen_and_the_actor(world: RtWorld) -> None:
    traveler = _done_formwork(world)
    facts = world.fact_ids(traveler, "formwork")
    made = _confirm(world, "con", traveler, "formwork")
    payload = world.rows(
        "SELECT payload FROM events WHERE event_id = :i", i=made.events[0].event_id
    )
    body = _json(payload[0]["payload"])
    assert body["seen_fact_event_ids"] == facts and body["confirmed_by"] == "user:con"
    assert body["assignment_id"] is None


def test_a_body_cannot_name_who_confirmed() -> None:
    for field in ("confirmed_by", "recorded_by", "actor_roles", "proposal"):
        with pytest.raises(ValidationError):
            ConfirmStep.model_validate(
                {
                    "actor": "user:con",
                    "source": "t",
                    "scope": SCOPE,
                    "traveler_id": "x",
                    "step_key": "y",
                    "attempt": 1,
                    "seen_fact_event_ids": ["a"],
                    field: "user:ada",
                }
            )


def test_the_recorder_may_not_confirm_even_with_both_words(world: RtWorld) -> None:
    traveler = _done_formwork(world, recorder="con")
    events = world.count("events")
    with pytest.raises(ForbiddenError, match=e.MSG_DOER):
        _confirm(world, "con", traveler, "formwork")
    assert world.count("events") == events


def test_a_corroborating_recorder_may_not_confirm_either(world: RtWorld) -> None:
    traveler = _done_formwork(world)
    world.step("con2", traveler, "formwork")
    with pytest.raises(ForbiddenError, match=e.MSG_DOER):
        _confirm(world, "con2", traveler, "formwork")
    _confirm(world, "con", traveler, "formwork")  # not a doer


def test_the_doer_set_is_read_from_the_ledger_not_from_the_cache(world: RtWorld) -> None:
    from sqlalchemy import text

    traveler = _done_formwork(world, recorder="con")
    # the projection cache says nobody did it; the ledger still names con
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text(
                "UPDATE cur_route_traveler_step SET recorded_by_json = '[]' WHERE traveler_id = :t"
            ),
            {"t": traveler},
        )
    with pytest.raises(ForbiddenError, match=e.MSG_DOER):
        _confirm(world, "con", traveler, "formwork")


def test_the_assignee_of_a_line_for_the_step_may_not_confirm(world: RtWorld) -> None:
    traveler = world.traveler()
    world.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:con2",
        window_start="2026-12-02",
        window_end="2026-12-03",
        lines=[{"kind": "step", "traveler_id": traveler, "step_key": "formwork"}],
    )
    world.step("rob", traveler, "formwork")
    with pytest.raises(ForbiddenError, match=e.MSG_ASSIGNEE):
        _confirm(world, "con2", traveler, "formwork")
    with pytest.raises(e.RouteStateError, match="confirm the assignment"):
        _confirm(world, "con", traveler, "formwork")


def test_a_cancelled_assignment_still_excludes_its_assignee(world: RtWorld) -> None:
    traveler = world.traveler()
    offered = world.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:con2",
        window_start="2026-12-02",
        window_end="2026-12-03",
        lines=[{"kind": "step", "traveler_id": traveler, "step_key": "formwork"}],
    ).stream_id
    world.call("uma", "CancelAssignment", assignment_id=offered, reason="changed plan")
    world.step("rob", traveler, "formwork")
    with pytest.raises(ForbiddenError, match=e.MSG_ASSIGNEE):
        _confirm(world, "con2", traveler, "formwork")
    _confirm(world, "con", traveler, "formwork")


def test_the_word_of_each_command_is_needed_first(world: RtWorld) -> None:
    traveler = _done_formwork(world)
    with pytest.raises(ForbiddenError):
        _confirm(world, "uma", traveler, "formwork")  # a user: no route.step.confirm
    with pytest.raises(ForbiddenError):
        _confirm(world, "aco", traveler, "formwork")  # assign.confirm only


def test_a_held_step_is_not_confirmed(world: RtWorld) -> None:
    traveler = _done_formwork(world)
    world.call("rob", "HoldStep", traveler_id=traveler, step_key="formwork", reason="wrong forms")
    with pytest.raises(e.RouteStateError, match=e.MSG_HELD):
        _confirm(world, "con", traveler, "formwork")


def test_a_step_that_is_not_done_an_old_attempt_and_a_gate_are_refused(world: RtWorld) -> None:
    traveler = world.traveler()
    with pytest.raises(e.RouteStateError, match=e.MSG_NOT_DONE):
        _confirm(world, "con", traveler, "formwork", seen=["x"])
    world.step("rob", traveler, "formwork")
    with pytest.raises(e.RouteStateError, match=e.MSG_NOT_DONE):
        _confirm(world, "con", traveler, "formwork", attempt=2, seen=["x"])
    with pytest.raises(e.RouteStateError, match=e.MSG_INSPECTION_STEP):
        _confirm(world, "con", traveler, "client-hold", seen=["x"])


# --- what the confirmer saw --------------------------------------------------------------------


def _pour_with_fact(world: RtWorld) -> tuple[str, str]:
    traveler = world.ready_pour()
    first = world.step("rob", traveler, "pour", quantity="12").events[0].event_id
    return traveler, first


def test_a_newer_fact_that_disagrees_refuses_the_confirmation(world: RtWorld) -> None:
    traveler, first = _pour_with_fact(world)
    world.step("ria", traveler, "pour", quantity="11")
    events = world.count("events")
    with pytest.raises(e.RouteStateError, match=e.MSG_FACT_CHANGED):
        _confirm(world, "con", traveler, "pour", seen=[first])
    assert world.count("events") == events
    # the confirmer who saw both facts may confirm
    _confirm(world, "con", traveler, "pour", seen=world.fact_ids(traveler, "pour"))


def test_a_newer_fact_that_agrees_does_not_refuse(world: RtWorld) -> None:
    traveler, first = _pour_with_fact(world)
    world.step("ria", traveler, "pour", quantity="12.0")
    _confirm(world, "con", traveler, "pour", seen=[first])
    assert world.step_state(traveler, "pour") == "confirmed"


def test_ids_that_are_not_facts_of_the_attempt_are_a_changed_fact(world: RtWorld) -> None:
    traveler, first = _pour_with_fact(world)
    with pytest.raises(e.RouteStateError, match=e.MSG_FACT_CHANGED):
        _confirm(world, "con", traveler, "pour", seen=["01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"])
    with pytest.raises(e.RouteStateError, match=e.MSG_FACT_CHANGED):
        _confirm(world, "con", traveler, "pour", seen=[first, "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"])


def test_a_newer_fact_with_another_lot_disagrees(world: RtWorld) -> None:
    traveler = world.ready_pour()
    first = world.step("rob", traveler, "pour", quantity="12").events[0].event_id
    lot = world.record("materials.StockLot", "LOT-1")
    world.step("ria", traveler, "pour", quantity="12", evidence={"lot_ids": [lot]})
    with pytest.raises(e.RouteStateError, match=e.MSG_FACT_CHANGED):
        _confirm(world, "con", traveler, "pour", seen=[first])


# --- who the traveler is -----------------------------------------------------------------------


def test_another_projects_traveler_answers_as_missing(world: RtWorld) -> None:
    traveler = _done_formwork(world)
    cmd = ConfirmStep(
        actor="user:con",
        source="t",
        scope="project:P999",
        traveler_id=traveler,
        step_key="formwork",
        attempt=1,
        seen_fact_event_ids=world.fact_ids(traveler, "formwork"),
    )
    with open_uow(world.db) as uow, pytest.raises(RecordNotFoundError, match=e.MSG_UNKNOWN):
        handle_confirm_step(uow, cmd)


def test_a_hidden_traveler_answers_as_a_missing_one(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    traveler = _done_formwork(world)
    real: Callable[..., bool] = confidentiality.is_hidden
    monkeypatch.setattr(
        confidentiality,
        "is_hidden",
        lambda conn, rid, viewer=None: rid == traveler or real(conn, rid, viewer),
    )
    with pytest.raises(RecordNotFoundError) as hidden:
        _confirm(world, "con", traveler, "formwork", seen=["x"])
    with pytest.raises(RecordNotFoundError) as missing:
        _confirm(world, "con", "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9", "formwork", seen=["x"])
    assert str(hidden.value) == str(missing.value) == e.MSG_UNKNOWN


# --- refuse, hold and lift ---------------------------------------------------------------------


def test_a_refusal_fails_the_attempt_and_opens_the_next(world: RtWorld) -> None:
    traveler = _done_formwork(world)
    world.call(
        "con",
        "RefuseStep",
        traveler_id=traveler,
        step_key="formwork",
        attempt=1,
        reason="Out of plumb",
    )
    rows = world.step_rows(traveler)
    assert rows[("formwork", 1)]["state"] == "failed" and rows[("formwork", 1)]["refused_reason"]
    assert rows[("formwork", 2)]["state"] == "not_ready"
    assert world.views(traveler)["formwork"].attempt == 2
    assert world.step_state(traveler, "formwork") == "ready"
    # the same account may record the new attempt: it is a new attempt
    world.step("rob", traveler, "formwork")
    assert world.step_rows(traveler)[("formwork", 2)]["state"] == "done"


def test_a_refusal_has_the_same_exclusions(world: RtWorld) -> None:
    traveler = _done_formwork(world, recorder="con")
    with pytest.raises(ForbiddenError, match=e.MSG_DOER):
        world.call(
            "con", "RefuseStep", traveler_id=traveler, step_key="formwork", attempt=1, reason="x"
        )
    with pytest.raises(ForbiddenError):
        world.call(
            "rob", "RefuseStep", traveler_id=traveler, step_key="formwork", attempt=1, reason="x"
        )


def test_a_hold_is_lifted_by_a_controller_who_did_not_hold_it(world: RtWorld) -> None:
    traveler = world.traveler()
    world.step("rob", traveler, "formwork")
    world.call(
        "con", "HoldStep", traveler_id=traveler, step_key="formwork", reason="Check the forms"
    )
    assert world.step_state(traveler, "formwork") == "held"
    with pytest.raises(ForbiddenError, match=e.MSG_HOLDER):
        world.call("con", "LiftHold", traveler_id=traveler, step_key="formwork", reason="ok")
    with pytest.raises(ForbiddenError):  # a user holds no confirm word
        world.call("rob", "LiftHold", traveler_id=traveler, step_key="formwork", reason="ok")
    world.call("con2", "LiftHold", traveler_id=traveler, step_key="formwork", reason="Checked")
    assert world.step_state(traveler, "formwork") == "done"
    with pytest.raises(e.RouteStateError, match=e.MSG_NOT_HELD):
        world.call("con2", "LiftHold", traveler_id=traveler, step_key="formwork", reason="again")


def test_a_hold_on_a_step_with_no_fact_returns_it_to_not_ready_then_ready(world: RtWorld) -> None:
    traveler = world.traveler()
    world.call("rob", "HoldStep", traveler_id=traveler, step_key="rebar", reason="Wrong grade")
    world.call("con", "LiftHold", traveler_id=traveler, step_key="rebar", reason="Right grade")
    assert world.step_state(traveler, "rebar") == "ready"


def test_a_confirmed_step_cannot_be_held(world: RtWorld) -> None:
    traveler = _done_formwork(world)
    _confirm(world, "con", traveler, "formwork")
    with pytest.raises(e.RouteStateError, match=e.MSG_NOT_HOLDABLE):
        world.call("rob", "HoldStep", traveler_id=traveler, step_key="formwork", reason="late")


# --- the traveler completes --------------------------------------------------------------------


def test_the_traveler_completes_when_the_last_step_is_confirmed(world: RtWorld) -> None:
    traveler = world.traveler()
    world.verify_gate(traveler)
    for key in ("formwork", "rebar", "embeds"):
        world.step("rob", traveler, key)
        _confirm(world, "con", traveler, key)
    world.step("rob", traveler, "pour", quantity="12")
    _confirm(world, "con", traveler, "pour")
    world.step("rob", traveler, "cure")
    assert world.state(traveler) == "In progress"
    done = _confirm(world, "con", traveler, "cure")
    assert world.state(traveler) == "Complete"
    assert [ev.event_type for ev in done.events][0] == "Step.Confirmed"
    with pytest.raises(e.RouteStateError, match=e.MSG_TRAVELER_STATE):
        world.step("ria", traveler, "cure")


# --- ConfirmAssignment -------------------------------------------------------------------------


def _assignment(
    world: RtWorld, traveler: str, keys: tuple[str, ...], who: str = "rob", **fact: Any
) -> str:
    """An assignment of ``keys`` to ``who``, accepted, with every line recorded and marked done."""
    made = world.call(
        "uma",
        "OfferAssignment",
        assignee_id=f"user:{who}",
        window_start="2026-12-02",
        window_end="2026-12-03",
        lines=[{"kind": "step", "traveler_id": traveler, "step_key": k} for k in keys],
    )
    assignment = str(made.stream_id)
    world.call(who, "AcceptAssignment", assignment_id=assignment)
    for key in keys:
        world.step(who, traveler, key, assignment_id=assignment, **fact)
    world.call(who, "MarkAssignmentDone", assignment_id=assignment)
    return assignment


def _seen(world: RtWorld, traveler: str, keys: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "traveler_id": traveler,
            "step_key": k,
            "attempt": 1,
            "seen_fact_event_ids": world.fact_ids(traveler, k),
        }
        for k in keys
    ]


def test_a_controller_with_both_words_confirms_the_assignment_and_each_step(world: RtWorld) -> None:
    traveler = world.traveler()
    assignment = _assignment(world, traveler, ("formwork", "rebar"))
    made = world.call(
        "con",
        "ConfirmAssignment",
        assignment_id=assignment,
        seen=_seen(world, traveler, ("formwork", "rebar")),
    )
    assert [ev.event_type for ev in made.events][:2] == ["Step.Confirmed", "Step.Confirmed"]
    assert world.state_of(assignment, "Offered") == "Confirmed"
    rows = world.step_rows(traveler)
    assert rows[("formwork", 1)]["state"] == rows[("rebar", 1)]["state"] == "confirmed"
    assert rows[("formwork", 1)]["confirmed_by"] == "user:con"
    stored = world.rows("SELECT * FROM cur_assign_assignment WHERE id = :i", i=assignment)[0]
    assert stored["confirmed_by"] == "user:con"
    event = [ev for ev in made.events if ev.event_type == "Assignment.Confirmed"][0]
    assert event.payload["step_confirmations"] == [
        {"traveler_id": traveler, "step_key": k, "attempt": 1} for k in ("formwork", "rebar")
    ]
    assert all(
        _json(r["payload"]).get("assignment_id") == assignment
        for r in world.rows(
            "SELECT payload FROM events WHERE event_type = 'Step.Confirmed' AND stream_id = :s",
            s=traveler,
        )
    )


def test_each_word_alone_is_refused(world: RtWorld) -> None:
    traveler = world.traveler()
    assignment = _assignment(world, traveler, ("formwork",))
    seen = _seen(world, traveler, ("formwork",))
    events = world.count("events")
    with pytest.raises(ForbiddenError):  # route.step.confirm without assign.confirm
        world.call("rco", "ConfirmAssignment", assignment_id=assignment, seen=seen)
    with pytest.raises(ForbiddenError, match=ae.MSG_BOTH_WORDS):  # assign.confirm without route's
        world.call("aco", "ConfirmAssignment", assignment_id=assignment, seen=seen)
    assert world.count("events") == events
    assert world.step_rows(traveler)[("formwork", 1)]["state"] == "done"


def test_the_assignee_may_not_confirm_the_assignment(world: RtWorld) -> None:
    traveler = world.traveler()
    assignment = _assignment(world, traveler, ("formwork", "rebar"), who="con2")
    seen = _seen(world, traveler, ("formwork", "rebar"))
    with pytest.raises(ForbiddenError, match=ae.MSG_DOER):
        world.call("con2", "ConfirmAssignment", assignment_id=assignment, seen=seen)
    world.call("con", "ConfirmAssignment", assignment_id=assignment, seen=seen)


def test_a_controller_who_corroborated_one_line_may_not_confirm_the_assignment(
    world: RtWorld,
) -> None:
    traveler = world.traveler()
    assignment = _assignment(world, traveler, ("formwork", "rebar"))
    world.step("con", traveler, "rebar")  # a corroboration by a controller
    with pytest.raises(ForbiddenError, match=e.MSG_DOER):
        world.call(
            "con",
            "ConfirmAssignment",
            assignment_id=assignment,
            seen=_seen(world, traveler, ("formwork", "rebar")),
        )
    world.call(
        "con2",
        "ConfirmAssignment",
        assignment_id=assignment,
        seen=_seen(world, traveler, ("formwork", "rebar")),
    )


def test_one_failing_line_refuses_the_whole_unit(world: RtWorld) -> None:
    traveler = world.traveler()
    assignment = _assignment(world, traveler, ("formwork", "rebar"))
    world.call("rco", "HoldStep", traveler_id=traveler, step_key="rebar", reason="Check cover")
    events = world.count("events")
    with pytest.raises(e.RouteStateError, match=e.MSG_HELD):
        world.call(
            "con",
            "ConfirmAssignment",
            assignment_id=assignment,
            seen=_seen(world, traveler, ("formwork", "rebar")),
        )
    assert world.count("events") == events
    rows = world.step_rows(traveler)
    assert rows[("formwork", 1)]["state"] == "done" and rows[("rebar", 1)]["state"] == "held"
    assert world.state_of(assignment, "Offered") == "Done"


def test_the_seen_facts_must_cover_the_lines_exactly(world: RtWorld) -> None:
    traveler = world.traveler()
    assignment = _assignment(world, traveler, ("formwork", "rebar"))
    with pytest.raises(ae.AssignRuleError, match=ae.MSG_SEEN_LINES):
        world.call(
            "con",
            "ConfirmAssignment",
            assignment_id=assignment,
            seen=_seen(world, traveler, ("formwork",)),
        )
    with pytest.raises(ae.AssignRuleError, match=ae.MSG_SEEN_LINES):
        world.call("con", "ConfirmAssignment", assignment_id=assignment, seen=[])


def test_a_changed_fact_refuses_the_assignment(world: RtWorld) -> None:
    traveler = world.ready_pour()
    assignment = _assignment(world, traveler, ("pour",), quantity="12")
    seen = _seen(world, traveler, ("pour",))
    world.step("ria", traveler, "pour", quantity="11")
    events = world.count("events")
    with pytest.raises(e.RouteStateError, match=e.MSG_FACT_CHANGED):
        world.call("con", "ConfirmAssignment", assignment_id=assignment, seen=seen)
    assert world.count("events") == events
    assert world.state_of(assignment, "Offered") == "Done"


def test_an_assignment_that_is_not_done_is_not_confirmed(world: RtWorld) -> None:
    traveler = world.traveler()
    made = world.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:rob",
        window_start="2026-12-02",
        window_end="2026-12-03",
        lines=[{"kind": "step", "traveler_id": traveler, "step_key": "formwork"}],
    )
    with pytest.raises(ae.AssignStateError, match=ae.MSG_STATE):
        world.call(
            "con",
            "ConfirmAssignment",
            assignment_id=made.stream_id,
            seen=[],
        )


def test_a_body_cannot_name_who_confirmed_an_assignment() -> None:
    with pytest.raises(ValidationError):
        ConfirmAssignment(
            actor="user:con",
            source="t",
            scope=SCOPE,
            assignment_id="x",
            seen=[],
            confirmed_by="user:ada",  # type: ignore[call-arg]
        )
