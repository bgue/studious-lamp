"""The inspection actions hook (P2-UX1-H1): what a viewer is offered is what the guards accept.

For every state an inspection can be in and each of five kinds of reader, the hook's offers equal
the commands whose state guard (``states_for``, the table the handlers use) and access word (the
command table) accept. A command the hook leaves out is refused by the real handler for the state.
"""

from __future__ import annotations

import pytest
from insp_world import InspWorld, answers
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core.actions import Level, allowed_actions
from tl_core.auth.module_roles import normalise_word
from tl_core.services.errors import RecordNotFoundError
from tl_mod_quality.actions import RULES, inspection_actions, states_for
from tl_mod_quality.errors import PunchStateError
from tl_mod_quality.module import INSP_COMMANDS, spec
from tl_mod_quality.names import INSPECTION

WORDS = {c.model.__name__: normalise_word(c.access) for c in INSP_COMMANDS}
COMMANDS = [
    "ScheduleInspection",
    "RecordInspectionResult",
    "VerifyInspection",
    "ReinspectInspection",
    "CancelInspection",
]
READERS: dict[str, set[Level]] = {
    "none": set(),
    "user": {"user"},
    "controller": {"user", "controller"},
    "admin": {"admin"},
    "all": {"user", "controller", "admin"},
}


def expected(state: str, held: set[Level]) -> list[str]:
    return [
        name for name in COMMANDS if state in states_for(name, INSPECTION) and WORDS[name] in held
    ]


def offers(insp: InspWorld, item: str, held: set[Level]) -> list[str]:
    with open_uow(insp.db, readonly=True) as uow:
        return [o.command for o in inspection_actions(uow.conn(), item, lambda lv: lv in held)]


def at_state(insp: InspWorld) -> dict[str, str]:
    found = {"Planned": insp.plan()}
    found["Scheduled"] = insp.scheduled()
    found["Done"] = insp.scheduled()
    insp.recorded(found["Done"], answers=answers())
    found["Verified"] = insp.scheduled()
    insp.recorded(found["Verified"], answers=answers())
    insp.call("sue", "VerifyInspection", inspection=found["Verified"])
    found["Cancelled"] = insp.plan()
    insp.call("sue", "CancelInspection", inspection=found["Cancelled"], reason="no")
    return found


def test_the_hook_is_registered_for_inspections_and_levels_are_table_words() -> None:
    assert set(spec().actions) == {"quality.PunchItem", "quality.Inspection"}
    for rule in RULES:
        if INSPECTION in rule.record_types:
            assert rule.level == WORDS[rule.command], rule.command


def test_offers_equal_what_the_guards_accept_for_every_state_and_reader(insp: InspWorld) -> None:
    for state, item in at_state(insp).items():
        for kind, held in READERS.items():
            want = [] if state == "Cancelled" else expected(state, held)
            assert offers(insp, item, held) == want, (state, kind)


def test_a_command_the_hook_leaves_out_is_refused_by_the_handler(insp: InspWorld) -> None:
    fields: dict[str, dict[str, object]] = {
        "ScheduleInspection": {"checklist": "x", "scheduled_for": "2026-12-01", "inspector": "A"},
        "RecordInspectionResult": {"answers": []},
        "CancelInspection": {"reason": "no"},
    }
    for state, item in at_state(insp).items():
        offered = offers(insp, item, READERS["all"])
        for name in COMMANDS:
            if name in offered:
                continue
            with pytest.raises(PunchStateError):
                insp.call("sue", name, inspection=item, **fields.get(name, {}))
        assert state != "Cancelled" or offered == []


def test_the_screen_state_table_is_inside_the_offers(insp: InspWorld) -> None:
    """No capability is lost: every command the inspection screen offers in a state is offered."""
    states = at_state(insp)
    for name in COMMANDS:
        for state in states_for(name, INSPECTION):
            assert name in offers(insp, states[state], READERS["all"]), (name, state)


def test_the_hook_offers_nothing_for_another_type_a_voided_one_or_no_record(
    insp: InspWorld,
) -> None:
    voided = insp.plan()
    assert offers(insp, voided, READERS["all"]) != []
    with open_uow(insp.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET voided = :yes WHERE id = :id"),
            {"yes": True, "id": voided},
        )
    assert offers(insp, voided, READERS["all"]) == []
    punch = insp.raise_item()
    with open_uow(insp.db, readonly=True) as uow:
        assert inspection_actions(uow.conn(), punch, lambda lv: True) == []
        assert inspection_actions(uow.conn(), "no-such-id", lambda lv: True) == []


def test_hidden_reads_as_missing_and_an_agent_is_offered_nothing(insp: InspWorld) -> None:
    item = insp.plan()
    hidden = insp.hidden_record()
    with open_uow(insp.db, readonly=True) as uow:
        with pytest.raises(RecordNotFoundError) as missing:
            allowed_actions(uow, "no-such-id", actor="user:sue", holds=lambda lv: True)
        with pytest.raises(RecordNotFoundError) as seen:
            allowed_actions(uow, hidden, actor="user:sue", holds=lambda lv: True)
        assert str(seen.value).replace(hidden, "X") == str(missing.value).replace("no-such-id", "X")
        assert allowed_actions(uow, item, actor="agent:bot", holds=lambda lv: True).actions == []
        person = allowed_actions(uow, item, actor="user:sue", holds=lambda lv: True)
        assert [a.command for a in person.actions] == ["ScheduleInspection", "CancelInspection"]
