"""The life of an assignment (P2-RT1 S3): offer, accept, done, confirm, cancel, and the refusals."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality
from tl_core.auth.errors import ForbiddenError
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.errors import RecordNotFoundError
from tl_mod_assign import errors as ae
from tl_mod_assign.commands import AcceptAssignment, Line, OfferAssignment
from tl_mod_assign.handlers.life import handle_accept_assignment
from tl_mod_assign.testing import PACKAGE, RtWorld, provider
from tl_mod_route import errors as e
from tl_testkit.quality.punch_world import SCOPE


def _json(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


def _line(traveler: str, key: str) -> dict[str, Any]:
    return {"kind": "step", "traveler_id": traveler, "step_key": key}


def _offer(
    world: RtWorld, lines: list[dict[str, Any]], who: str = "uma", to: str = "rob", **more: Any
) -> str:
    fields: dict[str, Any] = {
        "assignee_id": f"user:{to}",
        "window_start": "2026-12-02",
        "window_end": "2026-12-03",
        "lines": lines,
        **more,
    }
    return str(world.call(who, "OfferAssignment", **fields).stream_id)


def test_an_assignment_goes_from_offer_to_confirmed(world: RtWorld) -> None:
    traveler = world.traveler()
    work = {"kind": "work", "text": "Clean the bay", "qty": "2", "unit": "h"}
    made = world.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:rob",
        window_start="2026-12-02",
        window_end="2026-12-03",
        shift="day",
        place="Bay 4",
        lines=[_line(traveler, "formwork"), _line(traveler, "rebar"), work],
    )
    assignment = str(made.stream_id)
    assert made.key is not None and "-ASG-" in made.key
    row = world.rows("SELECT * FROM cur_assign_assignment WHERE id = :i", i=assignment)[0]
    assert row["traveler_id"] == traveler and row["assignee_id"] == "user:rob"
    assert row["assignee_kind"] == "person" and row["offered_by"] == "user:uma"
    assert (row["window_start"], row["window_end"], row["shift"], row["place"]) == (
        "2026-12-02",
        "2026-12-03",
        "day",
        "Bay 4",
    )
    lines = world.rows(
        "SELECT * FROM cur_assign_assignment_line WHERE assignment_id = :i ORDER BY line_no",
        i=assignment,
    )
    assert [(r["kind"], r["step_key"], r["text"]) for r in lines] == [
        ("step", "formwork", None),
        ("step", "rebar", None),
        ("work", None, "Clean the bay"),
    ]
    assert world.state_of(assignment, "Offered") == "Offered"
    world.call("rob", "AcceptAssignment", assignment_id=assignment)
    assert world.state_of(assignment, "Offered") == "Accepted"
    assert world.rows("SELECT accepted_at FROM cur_assign_assignment WHERE id = :i", i=assignment)[
        0
    ]["accepted_at"]
    for key in ("formwork", "rebar"):
        world.step("rob", traveler, key, assignment_id=assignment)
    world.call("rob", "MarkAssignmentDone", assignment_id=assignment)
    assert world.state_of(assignment, "Offered") == "Done"
    seen = [
        {
            "traveler_id": traveler,
            "step_key": k,
            "attempt": 1,
            "seen_fact_event_ids": world.fact_ids(traveler, k),
        }
        for k in ("formwork", "rebar")
    ]
    world.call("con", "ConfirmAssignment", assignment_id=assignment, seen=seen)
    assert world.state_of(assignment, "Offered") == "Confirmed"


def test_an_assignment_of_work_lines_only_has_no_traveler_and_confirms_alone(
    world: RtWorld,
) -> None:
    assignment = _offer(world, [{"kind": "work", "text": "Sweep the deck"}])
    assert (
        world.rows("SELECT traveler_id FROM cur_assign_assignment WHERE id = :i", i=assignment)[0][
            "traveler_id"
        ]
        is None
    )
    world.call("rob", "AcceptAssignment", assignment_id=assignment)
    world.call("rob", "MarkAssignmentDone", assignment_id=assignment)
    world.call("con", "ConfirmAssignment", assignment_id=assignment, seen=[])
    assert world.state_of(assignment, "Offered") == "Confirmed"


def test_every_wrong_state_is_refused(world: RtWorld) -> None:
    traveler = world.traveler()
    assignment = _offer(world, [_line(traveler, "formwork")])
    with pytest.raises(ae.AssignStateError, match=ae.MSG_STATE):
        world.call("rob", "MarkAssignmentDone", assignment_id=assignment)  # not accepted yet
    with pytest.raises(ae.AssignStateError, match=ae.MSG_STATE):
        world.call("con", "ConfirmAssignment", assignment_id=assignment, seen=[])
    world.call("rob", "AcceptAssignment", assignment_id=assignment)
    with pytest.raises(ae.AssignStateError, match=ae.MSG_STATE):
        world.call("rob", "AcceptAssignment", assignment_id=assignment)  # twice
    with pytest.raises(ae.AssignStateError, match=ae.MSG_STATE):
        world.call("con", "ConfirmAssignment", assignment_id=assignment, seen=[])
    world.step("rob", traveler, "formwork", assignment_id=assignment)
    world.call("rob", "MarkAssignmentDone", assignment_id=assignment)
    with pytest.raises(ae.AssignStateError, match=ae.MSG_STATE):
        world.call("rob", "MarkAssignmentDone", assignment_id=assignment)  # twice
    with pytest.raises(ae.AssignStateError, match=ae.MSG_STATE):
        world.call("uma", "CancelAssignment", assignment_id=assignment, reason="late")  # done
    seen = [
        {
            "traveler_id": traveler,
            "step_key": "formwork",
            "attempt": 1,
            "seen_fact_event_ids": world.fact_ids(traveler, "formwork"),
        }
    ]
    world.call("con", "ConfirmAssignment", assignment_id=assignment, seen=seen)
    with pytest.raises(ae.AssignStateError, match=ae.MSG_STATE):
        world.call("con", "ConfirmAssignment", assignment_id=assignment, seen=seen)  # twice
    with pytest.raises(ae.AssignStateError, match=ae.MSG_STATE):
        world.call("uma", "CancelAssignment", assignment_id=assignment, reason="late")  # confirmed


def test_only_the_assignee_accepts_and_marks_done(world: RtWorld) -> None:
    traveler = world.traveler()
    assignment = _offer(world, [_line(traveler, "formwork")])
    for who in ("ria", "uma", "con"):
        with pytest.raises(ForbiddenError, match=ae.MSG_NOT_ASSIGNEE):
            world.call(who, "AcceptAssignment", assignment_id=assignment)
    world.call("rob", "AcceptAssignment", assignment_id=assignment)
    with pytest.raises(ForbiddenError, match=ae.MSG_NOT_ASSIGNEE):
        world.call("ria", "MarkAssignmentDone", assignment_id=assignment)


def test_done_needs_a_fact_by_the_assignee_for_every_step_line(world: RtWorld) -> None:
    traveler = world.traveler()
    assignment = _offer(world, [_line(traveler, "formwork"), _line(traveler, "rebar")])
    world.call("rob", "AcceptAssignment", assignment_id=assignment)
    with pytest.raises(ae.AssignStateError, match=ae.MSG_LINES_NOT_RECORDED):
        world.call("rob", "MarkAssignmentDone", assignment_id=assignment)
    world.step("rob", traveler, "formwork", assignment_id=assignment)
    world.step("ria", traveler, "rebar")  # another person's fact, not under the assignment
    with pytest.raises(ae.AssignStateError, match=ae.MSG_LINES_NOT_RECORDED):
        world.call("rob", "MarkAssignmentDone", assignment_id=assignment)
    world.step("rob", traveler, "rebar", assignment_id=assignment)  # a corroboration counts
    world.call("rob", "MarkAssignmentDone", assignment_id=assignment)


def test_cancel_by_the_offerer_or_a_controller_only(world: RtWorld) -> None:
    traveler = world.traveler()
    first = _offer(world, [_line(traveler, "formwork")])
    with pytest.raises(ForbiddenError, match=ae.MSG_NOT_OFFERER):
        world.call("rob", "CancelAssignment", assignment_id=first, reason="no")
    world.call("uma", "CancelAssignment", assignment_id=first, reason="Plan changed")
    assert world.state_of(first, "Offered") == "Cancelled"
    stored = world.rows("SELECT cancel_reason FROM cur_assign_assignment WHERE id = :i", i=first)[0]
    assert stored["cancel_reason"] == "Plan changed"
    second = _offer(world, [_line(traveler, "formwork")])  # the step is free again
    world.call("rob", "AcceptAssignment", assignment_id=second)
    world.call("con", "CancelAssignment", assignment_id=second, reason="Rain")  # a controller
    assert world.state_of(second, "Offered") == "Cancelled"
    with pytest.raises(ae.AssignStateError, match=ae.MSG_STATE):
        world.call("uma", "CancelAssignment", assignment_id=second, reason="again")


def test_a_step_is_on_one_open_assignment(world: RtWorld) -> None:
    traveler = world.traveler()
    _offer(world, [_line(traveler, "formwork")])
    with pytest.raises(ae.AssignStateError, match=ae.MSG_STEP_ON_ASSIGNMENT):
        _offer(world, [_line(traveler, "formwork")], to="ria")
    with pytest.raises(ae.AssignStateError, match=ae.MSG_STEP_ON_ASSIGNMENT):
        _offer(world, [_line(traveler, "rebar"), _line(traveler, "rebar")])
    _offer(world, [_line(traveler, "rebar")], to="ria")  # another step is free


def test_an_offer_naming_two_travelers_is_refused(world: RtWorld) -> None:
    one, two = world.traveler(), world.traveler()
    events = world.count("events")
    with pytest.raises(ae.AssignRuleError, match=ae.MSG_ONE_TRAVELER):
        _offer(world, [_line(one, "formwork"), _line(two, "formwork")])
    assert world.count("events") == events


def test_only_steps_that_can_still_be_done_are_offered(world: RtWorld) -> None:
    traveler = world.traveler()
    world.step("rob", traveler, "formwork")  # done
    world.call("rob", "HoldStep", traveler_id=traveler, step_key="rebar", reason="Wrong grade")
    for key in ("formwork", "rebar", "client-hold", "cold-weather-protection", "nope"):
        with pytest.raises(ae.AssignRuleError, match=ae.MSG_STEP_NOT_OFFERABLE):
            _offer(world, [_line(traveler, key)])
    _offer(world, [_line(traveler, "embeds"), _line(traveler, "cure")])  # ready and not ready


def test_the_window_runs_forward(world: RtWorld) -> None:
    with pytest.raises(ae.AssignRuleError, match=ae.MSG_WINDOW):
        _offer(
            world,
            [{"kind": "work", "text": "x"}],
            window_start="2026-12-05",
            window_end="2026-12-04",
        )
    with pytest.raises(ValidationError):
        _offer(world, [{"kind": "work", "text": "x"}], window_start="2026-13-40")


def test_lines_fit_their_kind_and_are_at_most_twenty(world: RtWorld) -> None:
    traveler = world.traveler()
    bad: list[list[dict[str, Any]]] = [
        [],
        [{"kind": "work"}],
        [{"kind": "step", "traveler_id": traveler}],
        [{"kind": "step", "traveler_id": traveler, "step_key": "formwork", "text": "x"}],
        [{"kind": "work", "text": "x", "traveler_id": traveler}],
        [{"kind": "work", "text": f"w{i}"} for i in range(21)],
    ]
    for lines in bad:
        with pytest.raises(ValidationError):
            _offer(world, lines)


def test_the_assignee_must_be_an_active_person_who_exists(world: RtWorld) -> None:
    answers: set[str] = set()
    for who in ("user:nobody", "agent:rob", "rob", "user:", "svc:test"):
        with pytest.raises(ae.AssignRuleError) as caught:
            world.call(
                "uma",
                "OfferAssignment",
                assignee_id=who,
                window_start="2026-12-02",
                window_end="2026-12-03",
                lines=[{"kind": "work", "text": "x"}],
            )
        answers.add(str(caught.value))
    assert answers == {ae.MSG_UNKNOWN_ASSIGNEE}


def test_an_assignee_who_cannot_read_the_traveler_is_an_unknown_account(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    traveler = world.traveler()
    real: Callable[..., bool] = confidentiality.is_hidden

    def hidden(conn: Any, rid: str, viewer: Any = None) -> bool:
        if viewer is not None and viewer.actor == "user:ian" and rid == traveler:
            return True
        return real(conn, rid, viewer)

    monkeypatch.setattr(confidentiality, "is_hidden", hidden)
    with pytest.raises(ae.AssignRuleError) as cannot:
        _offer(world, [_line(traveler, "formwork")], to="ian")
    with pytest.raises(ae.AssignRuleError) as unknown:
        _offer(world, [_line(traveler, "formwork")], to="nobody")
    assert str(cannot.value) == str(unknown.value) == ae.MSG_UNKNOWN_ASSIGNEE
    _offer(world, [_line(traveler, "formwork")], to="rob")  # someone who can read it


def test_a_hidden_a_missing_and_another_projects_traveler_answer_alike(world: RtWorld) -> None:
    answers = set()
    for wanted in (
        world.hidden_record(),
        "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9",
        world.record("awp.IWP", "IWP-9"),
    ):
        with pytest.raises(RecordNotFoundError) as caught:
            _offer(world, [_line(wanted, "formwork")])
        answers.add(str(caught.value))
    assert answers == {e.MSG_UNKNOWN}


def test_an_assignment_that_is_hidden_missing_or_in_another_project_answers_alike(
    world: RtWorld,
) -> None:
    traveler = world.traveler()
    assignment = _offer(world, [_line(traveler, "formwork")])
    answers = set()
    for wanted in (world.hidden_record(), "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9", traveler):
        with pytest.raises(RecordNotFoundError) as caught:
            world.call("rob", "AcceptAssignment", assignment_id=wanted)
        answers.add(str(caught.value))
    cmd = AcceptAssignment(
        actor="user:rob", source="t", scope="project:P999", assignment_id=assignment
    )
    with open_uow(world.db) as uow, pytest.raises(RecordNotFoundError) as other:
        handle_accept_assignment(uow, cmd)
    answers.add(str(other.value))
    assert answers == {ae.MSG_UNKNOWN}


@pytest.mark.parametrize("bad", ["\x1b[2Jevil\u202e", "a\nb", "a\u2028b", "\u202eabc", "\x7f"])
def test_an_offer_with_a_control_or_direction_character_in_its_location_is_refused(
    world: RtWorld, bad: str
) -> None:
    traveler = world.traveler()
    events = world.count("events")
    with pytest.raises(ValidationError) as seen:
        world.call(
            "uma",
            "OfferAssignment",
            assignee_id="user:rob",
            window_start="2026-12-02",
            window_end="2026-12-03",
            location_ref=bad,
            lines=[{"kind": "step", "traveler_id": traveler, "step_key": "formwork"}],
        )
    assert "evil" not in str(seen.value)
    assert world.count("events") == events
    assert world.count("cur_assign_assignment") == 0


def test_a_body_cannot_name_a_stamp() -> None:
    for field in ("offered_by", "accepted_by", "confirmed_by", "actor_roles", "recorded_by"):
        with pytest.raises(ValidationError):
            OfferAssignment.model_validate(
                {
                    "actor": "user:uma",
                    "source": "t",
                    "scope": SCOPE,
                    "assignee_id": "user:rob",
                    "window_start": "2026-12-02",
                    "window_end": "2026-12-03",
                    "lines": [{"kind": "work", "text": "x"}],
                    field: "user:ada",
                }
            )


def test_a_company_scope_is_refused(world: RtWorld) -> None:
    from tl_mod_assign.handlers.offer import handle_offer_assignment

    cmd = OfferAssignment(
        actor="user:uma",
        source="t",
        scope="company",
        assignee_id="user:rob",
        window_start="2026-12-02",
        window_end="2026-12-03",
        lines=[Line(kind="work", text="x")],
    )
    with open_uow(world.db) as uow, pytest.raises(ae.AssignRuleError, match=ae.MSG_SCOPE):
        handle_offer_assignment(uow, cmd)


def test_the_offer_event_carries_the_lines_and_the_offerer(world: RtWorld) -> None:
    traveler = world.traveler()
    assignment = _offer(world, [_line(traveler, "formwork")])
    payload = _json(
        world.rows(
            "SELECT payload FROM events WHERE event_type = 'Assignment.Offered' AND stream_id = :s",
            s=assignment,
        )[0]["payload"]
    )
    assert payload["offered_by"] == "user:uma" and payload["record_id"] == assignment
    assert payload["lines"] == [_line(traveler, "formwork")]


@pytest.mark.parametrize("state", ["Void", "Complete"])
def test_no_offer_on_a_traveler_that_takes_no_more_steps(world: RtWorld, state: str) -> None:
    traveler = world.traveler()
    if state == "Void":
        world.call("con", "VoidTraveler", traveler_id=traveler, reason="Wrong item")
    else:
        with open_uow(world.db) as uow:  # the state alone: its steps would not be offerable
            uow.conn().execute(
                text("UPDATE cur_core_record SET status = :s WHERE id = :i"),
                {"s": state, "i": traveler},
            )
    before = world.count("events")
    with pytest.raises(ae.AssignStateError) as caught:
        _offer(world, [{"kind": "step", "traveler_id": traveler, "step_key": "formwork"}])
    assert str(caught.value) == e.MSG_TRAVELER_STATE
    assert world.count("events") == before


def test_an_assigned_signed_step_is_confirmed_only_after_what_it_signs(
    new_db: Callable[[], DbTarget], tmp_path: Path
) -> None:
    """A route that names ``sign`` on a scope item: publish refuses it, the check does not care."""
    with provider(tmp_path) as directory:
        path = directory / f"{PACKAGE}.yaml"
        data = yaml.safe_load(path.read_text("utf-8"))
        rebar = next(s for s in data["routes"][0]["steps"] if s["key"] == "rebar")
        rebar["sign"], rebar["after"] = "awp.iwp.signoff", ["formwork"]
        path.write_text(yaml.safe_dump(data, sort_keys=False), "utf-8")
        with use_provider(DirectorySchemaProvider(directory)):
            target = new_db()
            create_schema(target)
            world = RtWorld(target)
            world.people()
            world.editions()
            world.grant("con", "awp", "superuser")
            traveler = world.traveler()
            assignment = _offer(world, [_line(traveler, "rebar")])
            world.call("rob", "AcceptAssignment", assignment_id=assignment)
            world.step("ria", traveler, "formwork")
            world.step("rob", traveler, "rebar", assignment_id=assignment)
            world.call("rob", "MarkAssignmentDone", assignment_id=assignment)
            seen = [
                {
                    "traveler_id": traveler,
                    "step_key": "rebar",
                    "attempt": 1,
                    "seen_fact_event_ids": world.fact_ids(traveler, "rebar"),
                }
            ]
            with pytest.raises(e.RouteStateError) as caught:
                world.call("con", "ConfirmAssignment", assignment_id=assignment, seen=seen)
            name = data["routes"][0]["steps"][0]["name"]
            assert str(caught.value) == e.MSG_BEFORE.format(steps=f"{name} (formwork)")
            world.call(
                "con",
                "ConfirmStep",
                traveler_id=traveler,
                step_key="formwork",
                attempt=1,
                seen_fact_event_ids=world.fact_ids(traveler, "formwork"),
            )
            world.call("con", "ConfirmAssignment", assignment_id=assignment, seen=seen)
            assert world.state_of(assignment, "Offered") == "Confirmed"
