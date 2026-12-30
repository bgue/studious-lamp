"""The author of a check sheet is a doer of the step it is evidence for (ADR-0090 d6)."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_mod_assign.testing import RtWorld
from tl_mod_route import errors as e
from tl_testkit.forms.forms_world import World as Forms

UNREADABLE = "this step has evidence you may not read, so you cannot confirm or waive it"


def _sheet(world: RtWorld, author: str = "con") -> str:
    forms = Forms(world.db)
    return str(forms.submit(author, forms.template()).stream_id)


def _recorded(world: RtWorld, sheet: str) -> str:
    """A traveler whose ``formwork`` rob recorded with the sheet."""
    traveler = world.traveler()
    world.step("rob", traveler, "formwork", evidence={"submission_id": sheet})
    return traveler


def _act(world: RtWorld, who: str, name: str, traveler: str, attempt: int = 1) -> Any:
    more: dict[str, Any] = (
        {"seen_fact_event_ids": world.fact_ids(traveler, "formwork", attempt)}
        if name == "ConfirmStep"
        else {"reason": "Again"}
    )
    return world.call(who, name, traveler_id=traveler, step_key="formwork", attempt=attempt, **more)


def _refused(world: RtWorld, run: Any, message: str) -> None:
    events = world.count("events")
    with pytest.raises(ForbiddenError) as seen:
        run()
    assert str(seen.value) == message and world.count("events") == events


@pytest.mark.parametrize("name", ["ConfirmStep", "RefuseStep", "WaiveStep"])
def test_the_author_of_a_sheet_may_not_act_on_the_step(world: RtWorld, name: str) -> None:
    traveler = _recorded(world, _sheet(world))
    _refused(world, lambda: _act(world, "con", name, traveler), e.MSG_DOER)
    _act(world, "con2", name, traveler)


def test_a_waiver_counts_the_authors_of_earlier_attempts(world: RtWorld) -> None:
    traveler = _recorded(world, _sheet(world))
    _act(world, "con2", "RefuseStep", traveler)
    _refused(world, lambda: _act(world, "con", "WaiveStep", traveler, 2), e.MSG_DOER)
    _act(world, "con2", "WaiveStep", traveler, 2)


def _restrict(world: RtWorld, sheet: str) -> None:
    """No template of the sheet is restricted: a projection write."""
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_forms_submission SET answer_class = 'privileged' WHERE id = :i"),
            {"i": sheet},
        )
        viewer = cf.viewer_for_actor(uow.conn(), "user:con2")
        assert cf.is_hidden(uow.conn(), sheet, viewer)


def test_evidence_the_actor_may_not_read_refuses_the_confirm_and_the_waiver(world: RtWorld) -> None:
    sheet = _sheet(world, "ada")
    traveler = _recorded(world, sheet)
    _restrict(world, sheet)
    for name in ("ConfirmStep", "WaiveStep"):
        _refused(world, lambda name=name: _act(world, "con2", name, traveler), UNREADABLE)
    _act(world, "con2", "RefuseStep", traveler)  # a refusal stays free
    # the waiver passes over the refused attempt too
    _refused(world, lambda: _act(world, "con2", "WaiveStep", traveler, 2), UNREADABLE)


def test_the_assignment_confirm_refuses_the_same_ways(world: RtWorld) -> None:
    sheet = _sheet(world)
    traveler = world.traveler()
    made = world.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:rob",
        window_start="2026-12-02",
        window_end="2026-12-03",
        lines=[{"kind": "step", "traveler_id": traveler, "step_key": "formwork"}],
    )
    assignment = str(made.stream_id)
    world.call("rob", "AcceptAssignment", assignment_id=assignment)
    world.step(
        "rob",
        traveler,
        "formwork",
        assignment_id=assignment,
        evidence={"submission_id": sheet},
    )
    world.call("rob", "MarkAssignmentDone", assignment_id=assignment)
    seen = [
        {
            "traveler_id": traveler,
            "step_key": "formwork",
            "attempt": 1,
            "seen_fact_event_ids": world.fact_ids(traveler, "formwork"),
        }
    ]

    def confirm(who: str) -> Any:
        return world.call(who, "ConfirmAssignment", assignment_id=assignment, seen=seen)

    _refused(world, lambda: confirm("con"), e.MSG_DOER)
    _restrict(world, sheet)
    _refused(world, lambda: confirm("con2"), UNREADABLE)
