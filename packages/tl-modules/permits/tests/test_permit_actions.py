"""The permit actions hook (P2-UX1-H1): what a viewer is offered is what the guards accept.

For every state a permit can be in and each of five kinds of reader, the hook's offers equal the
commands whose state guard (``guards.NEEDS``) and access word (the command table) accept. A command
the hook leaves out is refused by the real handler for the state, so the offers are never wider
than the guards. A hidden record answers as a missing one.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import Connection, text
from tl_adapters.db import open_uow
from tl_core.actions import Level, allowed_actions
from tl_core.auth.module_roles import holder_for_actor, normalise_word
from tl_core.services.errors import RecordNotFoundError
from tl_mod_permits.actions import RULES, permit_actions
from tl_mod_permits.errors import PermitStateError
from tl_mod_permits.guards import NEEDS
from tl_mod_permits.module import COMMANDS, spec
from tl_testkit.permits.permit_world import World

#: Neither the requester of any permit here nor a person with a party role.
NEUTRAL = "user:zed"
WORDS = {c.model.__name__: normalise_word(c.access) for c in COMMANDS}
#: The five readers by what they hold: nothing, user, user and controller, admin, an agent.
#: What a reader holds, as inputs to the hook: nothing, user, user and controller, everything.
HELD: dict[str, set[Level]] = {
    "none": set(),
    "user": {"user"},
    "controller": {"user", "controller"},
    "full": {"user", "controller", "admin"},
}
#: Real accounts of the world through the core read (``allowed_actions`` with ``scoped_holds``):
#: a viewer, users, the permits controller, the
#: admin; and an agent. The held set is what each is granted in ``permits`` on the project.
REAL: dict[str, set[Level]] = {
    "vera": set(),
    "uma": {"user"},
    "rob": {"user"},
    "sue": {"user", "controller"},
    "ada": {"user", "controller", "admin"},
    "bot": set(),
}
FIELDS = {
    "RejectPermit": {"reason": "no"},
    "SuspendPermit": {"reason": "stop"},
    "HandBackPermit": {"handback_note": "done"},
    "CancelPermit": {"reason": "no"},
}


#: What the hook may offer: every guarded command but the sign-on, which the person does in person
#: (a message or the typed command; ``RULES`` has no row for it) and needs Active, never Lapsed.
OFFERED = [name for name in NEEDS if name != "SignOnPermit"]
DECIDE = {"ApprovePermit", "RejectPermit", "IssuePermit"}
PARTY = {"RevalidatePermit", "HandBackPermit"}


def expected(state: str, held: set[Level], who: str = "zed") -> list[str]:
    """What the guards accept, read from the guard table, the command words and the party rules
    (``rob`` requested every permit here), not ``RULES``."""
    return [
        name
        for name in OFFERED
        if state in NEEDS[name]
        and WORDS[name] in held
        and not (name in DECIDE and who == "rob")
        and not (name in PARTY and who != "rob" and "controller" not in held)
    ]


def offers(world: World, permit: str, held: set[Level], actor: str = NEUTRAL) -> list[str]:
    with open_uow(world.db, readonly=True) as uow:
        conn: Connection = uow.conn()
        return [o.command for o in permit_actions(conn, permit, lambda lv: lv in held, actor=actor)]


def real_offers(world: World, record: str, who: str) -> list[str]:
    actor = f"agent:{who}" if who == "bot" else f"user:{who}"
    with open_uow(world.db, readonly=True) as uow:
        found = allowed_actions(
            uow,
            record,
            actor=actor,
            holds=lambda level: level == "user" or (level == "admin" and who == "ada"),
            holder=holder_for_actor(uow.conn(), actor),
        )
    return [o.command for o in found.actions]


def at_state(world: World) -> dict[str, str]:
    """One permit for each state a permit can be shown in, keyed by the state."""
    found: dict[str, str] = {}
    found["Requested"] = world.request()
    found["Approved"] = world.approved()
    found["Active"] = world.active()
    lapsed = world.active()
    found["Suspended"] = world.active()
    world.call("sue", "SuspendPermit", permit=found["Suspended"], reason="stop")
    found["Handed back"] = world.active()
    world.call("rob", "HandBackPermit", permit=found["Handed back"], handback_note="done")
    found["Closed"] = world.active()
    world.call("rob", "HandBackPermit", permit=found["Closed"], handback_note="done")
    world.call("sue", "ClosePermit", permit=found["Closed"])
    found["Rejected"] = world.request()
    world.call("sue", "RejectPermit", permit=found["Rejected"], reason="no")
    found["Cancelled"] = world.request()
    world.call("sue", "CancelPermit", permit=found["Cancelled"], reason="no")
    found["Lapsed"] = lapsed
    return found


def test_active_and_lapsed_take_the_same_commands() -> None:
    """The hook reads the stored state; that is the shown state's twin for every command."""
    for name in OFFERED:
        assert ("Active" in NEEDS[name]) == ("Lapsed" in NEEDS[name]), name
    assert NEEDS["SignOnPermit"] == ("Active",)  # the one command that takes Active and not Lapsed


def test_the_hook_is_registered_and_every_level_is_the_table_word() -> None:
    assert set(spec().actions) == {"permits.Permit"}
    for rule in RULES:
        assert rule.level == WORDS[rule.command], rule.command
    assert [r.command for r in RULES] == OFFERED


def test_offers_equal_what_the_guards_accept_for_every_state_and_reader(world: World) -> None:
    permits = at_state(world)
    lapsed = permits.pop("Lapsed")
    for state, permit in permits.items():
        for kind, held in HELD.items():
            assert offers(world, permit, held) == expected(state, held), (state, kind)
    world.at += timedelta(days=2)  # the shift ends: the Active permit is shown Lapsed
    assert offers(world, lapsed, HELD["full"]) == expected("Lapsed", HELD["full"])
    assert offers(world, lapsed, HELD["user"]) == ["SuspendPermit"]  # not a party
    assert offers(world, lapsed, HELD["user"], actor="user:rob") == [  # the requester is
        "RevalidatePermit",
        "SuspendPermit",
        "HandBackPermit",
    ]


def test_real_readers_are_offered_what_their_roles_and_the_state_allow(world: World) -> None:
    for state, permit in at_state(world).items():
        if state == "Lapsed":
            continue
        for who, held in REAL.items():
            want = [] if who == "bot" else expected(state, held, who)
            assert real_offers(world, permit, who) == want, (state, who)


def test_a_command_the_hook_leaves_out_is_refused_by_the_handler(world: World) -> None:
    for state, permit in at_state(world).items():
        if state == "Lapsed":
            continue
        for name in OFFERED:
            if name in offers(world, permit, HELD["full"]):
                continue
            with pytest.raises(PermitStateError):
                world.call("sue", name, permit=permit, **_fields(name))


def _fields(name: str) -> dict[str, object]:
    if name == "IssuePermit":
        return {"precautions": []}
    return dict(FIELDS.get(name, {}))


def test_the_hook_offers_nothing_for_another_type_a_voided_permit_or_no_record(
    world: World,
) -> None:
    voided = world.request()
    assert offers(world, voided, HELD["full"]) != []
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET voided = :yes WHERE id = :id"),
            {"yes": True, "id": voided},
        )
    assert offers(world, voided, HELD["full"]) == []
    other = world.hidden_record()
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        assert permit_actions(conn, other, lambda lv: True, actor=NEUTRAL) == []  # not a permit
        assert permit_actions(conn, "no-such-id", lambda lv: True, actor=NEUTRAL) == []


def test_the_core_answers_a_hidden_record_as_a_missing_one_and_an_agent_nothing(
    world: World,
) -> None:
    permit = world.request()
    hidden = world.hidden_record()
    with open_uow(world.db, readonly=True) as uow:
        with pytest.raises(RecordNotFoundError) as missing:
            allowed_actions(uow, "no-such-id", actor="user:sue", holds=lambda lv: True)
        with pytest.raises(RecordNotFoundError) as seen:
            allowed_actions(uow, hidden, actor="user:sue", holds=lambda lv: True)
        assert str(seen.value).replace(hidden, "X") == str(missing.value).replace("no-such-id", "X")
        agent = allowed_actions(uow, permit, actor="agent:bot", holds=lambda lv: True)
        assert agent.actions == []
        person = allowed_actions(uow, permit, actor="user:sue", holds=lambda lv: True)
        assert [a.command for a in person.actions] == [
            "ApprovePermit",
            "RejectPermit",
            "CancelPermit",
        ]
