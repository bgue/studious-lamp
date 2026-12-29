"""The inspection actions hook (P2-UX1-H1): what a viewer is offered is what the guards accept.

For every state an inspection can be in and each of five kinds of reader, the hook's offers equal
the commands whose state guard (``states_for``, the table the handlers use) and access word (the
command table) accept. A command the hook leaves out is refused by the real handler for the state.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core.actions import Level, allowed_actions
from tl_core.auth.module_roles import holder_for_actor, normalise_word
from tl_core.services.errors import RecordNotFoundError
from tl_mod_quality.actions import RULES, inspection_actions, states_for
from tl_mod_quality.errors import PunchStateError
from tl_mod_quality.module import INSP_COMMANDS, spec
from tl_mod_quality.names import INSPECTION
from tl_testkit.quality.insp_world import InspWorld, answers

#: A reader who recorded nothing: the party rules never apply to them.
NEUTRAL = "user:zed"
WORDS = {c.model.__name__: normalise_word(c.access) for c in INSP_COMMANDS}
COMMANDS = [
    "ScheduleInspection",
    "RecordInspectionResult",
    "VerifyInspection",
    "ReinspectInspection",
    "CancelInspection",
]
#: What a reader holds, as inputs to the hook: nothing, user, user and controller, everything.
HELD: dict[str, set[Level]] = {
    "none": set(),
    "user": {"user"},
    "controller": {"user", "controller"},
    "full": {"user", "controller", "admin"},
}
#: Real accounts through the core read (``allowed_actions`` with ``scoped_holds``): a viewer, users,
#: the quality controller, the admin; and an agent.
REAL: dict[str, set[Level]] = {
    "vera": set(),
    "uma": {"user"},
    "ian": {"user"},
    "sue": {"user", "controller"},
    "ada": {"user", "controller", "admin"},
    "bot": set(),
}


def expected(key: str, held: set[Level]) -> list[str]:
    """What the guards accept: the state table, the access word and, for a reinspection, a reject
    or conditional result (``handle_reinspect_inspection``). ``key``: state, then ``accepted``."""
    state = key.split(" ")[0]
    if state == "Cancelled":
        return []
    return [
        name
        for name in COMMANDS
        if state in states_for(name, INSPECTION)
        and WORDS[name] in held
        and not (name == "ReinspectInspection" and "accepted" in key)
    ]


def offers(insp: InspWorld, item: str, held: set[Level]) -> list[str]:
    with open_uow(insp.db, readonly=True) as uow:
        return [
            o.command
            for o in inspection_actions(uow.conn(), item, lambda lv: lv in held, actor=NEUTRAL)
        ]


def real_offers(insp: InspWorld, record: str, who: str) -> list[str]:
    actor = f"agent:{who}" if who == "bot" else f"user:{who}"
    with open_uow(insp.db, readonly=True) as uow:
        found = allowed_actions(
            uow,
            record,
            actor=actor,
            holds=lambda level: level == "user" or (level == "admin" and who == "ada"),
            holder=holder_for_actor(uow.conn(), actor),
        )
    return [o.command for o in found.actions]


KEYS = (
    "Planned",
    "Scheduled",
    "Done",
    "Done accepted",
    "Verified",
    "Verified accepted",
    "Cancelled",
)


def build(insp: InspWorld, key: str) -> str:
    """A fresh inspection in the state ``key`` names (a rejected result unless ``accepted``)."""
    state = key.split(" ")[0]
    if state in ("Planned", "Cancelled"):
        item = insp.plan()
        if state == "Cancelled":
            insp.call("sue", "CancelInspection", inspection=item, reason="no")
        return item
    item = insp.scheduled()
    if state == "Scheduled":
        return item
    insp.recorded(item, answers=answers() if "accepted" in key else answers(q1="no"))
    if state == "Verified":
        insp.call("sue", "VerifyInspection", inspection=item)
    return item


def at_state(insp: InspWorld) -> dict[str, str]:
    return {key: build(insp, key) for key in KEYS}


def test_the_hook_is_registered_for_inspections_and_levels_are_table_words() -> None:
    declared = {"quality.PunchItem", "quality.Inspection", "quality.Issue", "quality.Instrument"}
    assert set(spec().actions) == declared
    for rule in RULES:
        if INSPECTION in rule.record_types:
            assert rule.level == WORDS[rule.command], rule.command


def test_offers_equal_what_the_guards_accept_for_every_state_and_reader(insp: InspWorld) -> None:
    for key, item in at_state(insp).items():
        for kind, held in HELD.items():
            assert offers(insp, item, held) == expected(key, held), (key, kind)
        for who, held in REAL.items():
            want = [] if who == "bot" else expected(key, held)
            assert real_offers(insp, item, who) == want, (key, who)


def test_every_offered_command_passes_the_handlers_state_checks(insp: InspWorld) -> None:
    """The reverse direction: whatever the hook offers on a state is not refused as a state error
    (it may still be refused for who acts or a field; none of these is a state refusal)."""
    fields: dict[str, dict[str, object]] = {
        "ScheduleInspection": {
            "checklist": insp.checklist(),
            "scheduled_for": "2026-12-01",
            "inspector": "A",
        },
        "RecordInspectionResult": {"answers": answers()},
        "CancelInspection": {"reason": "no"},
    }
    for key in KEYS:
        for name in offers(insp, build(insp, key), HELD["full"]):
            item = build(insp, key)  # a fresh one: an earlier command moved the first
            try:
                insp.call("sue", name, inspection=item, **fields.get(name, {}))
            except PunchStateError as refusal:
                raise AssertionError(f"{name} offered on {key} but refused: {refusal}") from None
            except Exception:  # a non-state refusal (the party rule) is advice
                pass


def test_a_command_the_hook_leaves_out_is_refused_by_the_handler(insp: InspWorld) -> None:
    fields: dict[str, dict[str, object]] = {
        "ScheduleInspection": {"checklist": "x", "scheduled_for": "2026-12-01", "inspector": "A"},
        "RecordInspectionResult": {"answers": []},
        "CancelInspection": {"reason": "no"},
    }
    for state, item in at_state(insp).items():
        offered = offers(insp, item, HELD["full"])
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
            assert name in offers(insp, states[state], HELD["full"]), (name, state)


def test_the_hook_offers_nothing_for_another_type_a_voided_one_or_no_record(
    insp: InspWorld,
) -> None:
    voided = insp.plan()
    assert offers(insp, voided, HELD["full"]) != []
    with open_uow(insp.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET voided = :yes WHERE id = :id"),
            {"yes": True, "id": voided},
        )
    assert offers(insp, voided, HELD["full"]) == []
    punch = insp.raise_item()
    with open_uow(insp.db, readonly=True) as uow:
        assert inspection_actions(uow.conn(), punch, lambda lv: True, actor=NEUTRAL) == []
        assert inspection_actions(uow.conn(), "no-such-id", lambda lv: True, actor=NEUTRAL) == []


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
