"""Every check sheet cited in an attempt must stand when the step is confirmed (P2-READY S9)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from sqlalchemy import event, text
from tl_adapters.db import open_uow
from tl_core.auth.errors import ForbiddenError
from tl_mod_assign.testing import RtWorld
from tl_mod_route import errors as e
from tl_mod_route.handlers.common import attempt_facts, facts_of
from tl_mod_route.handlers.confirm import require_sheet_stands
from tl_testkit.forms.forms_world import World as Forms
from tl_testkit.forms.forms_world import answer

ENDED: list[tuple[str, dict[str, str]]] = [
    ("ReturnFormSubmission", {"note": "redo"}),
    ("VoidFormSubmission", {"reason": "wrong"}),
]
RETURN, VOID = ENDED


def _sheet(world: RtWorld) -> str:
    forms = Forms(world.db)
    return str(forms.submit("uma", forms.template()).stream_id)


def _record(world: RtWorld, traveler: str, sheet: str | None, who: str) -> None:
    more: dict[str, Any] = {} if sheet is None else {"evidence": {"submission_id": sheet}}
    world.step(who, traveler, "formwork", **more)


def _two(world: RtWorld) -> tuple[str, str, str]:
    """``formwork`` recorded by rob with one sheet, then by ria with another."""
    traveler, first, second = world.traveler(), _sheet(world), _sheet(world)
    _record(world, traveler, first, "rob")
    _record(world, traveler, second, "ria")
    return traveler, first, second


def _end(world: RtWorld, sheet: str, command: str, words: dict[str, str]) -> None:
    Forms(world.db).call("ada", command, submission_id=sheet, **words)


def _send_again(world: RtWorld, sheet: str) -> None:
    forms = Forms(world.db)
    given = forms.scalar("SELECT answers_json FROM cur_forms_submission WHERE id = :i", i=sheet)
    answers = json.loads(given) if isinstance(given, str) else given
    forms.call(
        "uma",
        "SubmitForm",
        draft_id=sheet,
        answers=[answer(a["q"], a["value"]) for a in answers],
    )
    assert forms.state(sheet) == "Submitted"


def _confirm(world: RtWorld, traveler: str, attempt: int = 1) -> None:
    world.call(
        "con",
        "ConfirmStep",
        traveler_id=traveler,
        step_key="formwork",
        attempt=attempt,
        seen_fact_event_ids=world.fact_ids(traveler, "formwork", attempt),
    )
    assert world.step_state(traveler, "formwork") == "confirmed"


def _not_confirmed(world: RtWorld, traveler: str) -> None:
    events = world.count("events")
    with pytest.raises(e.RouteStateError) as caught:
        _confirm(world, traveler)
    assert str(caught.value) == e.MSG_SHEET_ENDED
    assert world.count("events") == events
    assert world.step_state(traveler, "formwork") == "done"


@pytest.mark.parametrize(("command", "words"), ENDED)
def test_an_ended_first_sheet_is_not_confirmed_though_the_second_stands(
    world: RtWorld, command: str, words: dict[str, str]
) -> None:
    traveler, first, _ = _two(world)
    _end(world, first, command, words)
    _not_confirmed(world, traveler)


def test_a_sheet_sent_again_and_cited_again_stands(world: RtWorld) -> None:
    traveler, first, _ = _two(world)
    _end(world, first, *RETURN)
    _send_again(world, first)
    _record(world, traveler, first, "uma")
    _confirm(world, traveler)


def test_a_sheet_sent_again_without_a_new_fact_is_not_confirmed(world: RtWorld) -> None:
    traveler, first, _ = _two(world)
    _end(world, first, *RETURN)
    _send_again(world, first)
    _not_confirmed(world, traveler)


def test_a_later_fact_without_that_sheet_does_not_make_it_stand(world: RtWorld) -> None:
    traveler, first, _ = _two(world)
    _end(world, first, *RETURN)
    _send_again(world, first)
    _record(world, traveler, None, "uma")
    _not_confirmed(world, traveler)


def test_a_sheet_that_was_returned_before_it_was_cited_is_not_confirmed(world: RtWorld) -> None:
    traveler, first = world.traveler(), _sheet(world)
    _end(world, first, *RETURN)
    _record(world, traveler, first, "rob")
    _record(world, traveler, _sheet(world), "ria")
    _not_confirmed(world, traveler)


def test_two_standing_sheets_are_confirmed(world: RtWorld) -> None:
    traveler, first, _ = _two(world)
    Forms(world.db).call("ada", "AcceptFormSubmission", submission_id=first, note="Fine")
    _confirm(world, traveler)


def test_one_recorder_is_as_before(world: RtWorld) -> None:
    traveler, sheet = world.traveler(), _sheet(world)
    _record(world, traveler, sheet, "rob")
    _end(world, sheet, *VOID)
    _not_confirmed(world, traveler)
    other = world.traveler()
    _record(world, other, _sheet(world), "rob")
    _confirm(world, other)


@pytest.mark.parametrize(("name", "state"), [("RefuseStep", "not_ready"), ("WaiveStep", "waived")])
def test_a_refusal_and_a_waiver_ask_no_sheet(world: RtWorld, name: str, state: str) -> None:
    traveler, first, _ = _two(world)
    _end(world, first, *VOID)
    world.call("con", name, traveler_id=traveler, step_key="formwork", attempt=1, reason="n/a")
    assert world.step_rows(traveler)[("formwork", 1)]["state"] != "done"
    assert state != "waived" or world.step_state(traveler, "formwork") == state


def test_a_dead_sheet_of_a_refused_attempt_does_not_stop_the_next(world: RtWorld) -> None:
    traveler, first, _ = _two(world)
    _end(world, first, *VOID)
    world.call(
        "con", "RefuseStep", traveler_id=traveler, step_key="formwork", attempt=1, reason="again"
    )
    _record(world, traveler, _sheet(world), "rob")
    _confirm(world, traveler, attempt=2)


def test_a_signer_who_may_not_read_one_sheet_is_not_told_its_state(world: RtWorld) -> None:
    traveler, first, _ = _two(world)
    _end(world, first, *VOID)
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_forms_submission SET answer_class = 'privileged' WHERE id = :i"),
            {"i": first},
        )
    events = world.count("events")
    with pytest.raises(ForbiddenError) as caught:
        _confirm(world, traveler)
    assert str(caught.value) == e.MSG_EVIDENCE_HIDDEN
    assert world.count("events") == events


@pytest.mark.parametrize("sheets", [1, 3])
def test_the_sheets_are_asked_in_two_statements(world: RtWorld, sheets: int) -> None:
    traveler = world.traveler()
    for who in ("rob", "ria", "uma")[:sheets]:
        _record(world, traveler, _sheet(world), who)
    statements: list[str] = []
    with open_uow(world.db) as uow:
        facts = attempt_facts(facts_of(uow.conn(), traveler), "formwork", 1)
        event.listen(uow.conn(), "before_cursor_execute", lambda *args: statements.append(args[2]))
        require_sheet_stands(uow.conn(), facts)
    assert len(facts) == sheets and len(statements) == 2
