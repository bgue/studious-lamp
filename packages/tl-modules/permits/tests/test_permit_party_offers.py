"""AH1: an offer to a person is made exactly when the command would accept them (run it).

For each of the five party-guarded permit commands (approve, reject, issue: not your own request;
revalidate, hand back: the requester or a controller) and each reader (the requester, another
permitted person, a controller, a controller who is also the requester, a viewer), the real read
(``allowed_actions`` as the entry points call it) offers the command if and only if the command
run as that person succeeds on a fresh permit in the right state.
"""

from __future__ import annotations

import pytest
from tl_adapters.db import open_uow
from tl_core.actions import allowed_actions
from tl_core.auth.module_roles import holder_for_actor
from tl_testkit.permits.permit_world import World

FIELDS: dict[str, dict[str, object]] = {
    "RejectPermit": {"reason": "no"},
    "HandBackPermit": {"handback_note": "done"},
}
#: (requester, reader): the requester asks, the reader looks and then tries.
CASES = [
    ("rob", "rob"),  # the party
    ("rob", "uma"),  # another permitted person
    ("rob", "sue"),  # a controller
    ("sue", "sue"),  # a controller who requested it
    ("rob", "vera"),  # a viewer
]


def _fresh(world: World, command: str, requester: str) -> str:
    permit = world.request(who=requester)
    if command in ("ApprovePermit", "RejectPermit"):
        return permit
    other = "pam" if requester == "sue" else "sue"
    world.call(other, "ApprovePermit", permit=permit)
    if command == "IssuePermit":
        return permit
    world.issue(permit, who="pam")
    return permit


def _offered(world: World, permit: str, reader: str) -> set[str]:
    actor = f"user:{reader}"
    with open_uow(world.db, readonly=True) as uow:
        found = allowed_actions(
            uow,
            permit,
            actor=actor,
            holds=lambda level: level == "user",
            holder=holder_for_actor(uow.conn(), actor),
        )
    return {o.command for o in found.actions}


def _accepted(world: World, reader: str, command: str, permit: str) -> bool:
    fields = FIELDS.get(command, {})
    if command == "IssuePermit":
        fields = {"precautions": ["jha_attached"]}
    try:
        world.call(reader, command, permit=permit, **fields)
    except Exception:
        return False
    return True


@pytest.mark.parametrize("command", ["ApprovePermit", "RejectPermit", "IssuePermit"])
@pytest.mark.parametrize(("requester", "reader"), CASES)
def test_decisions_are_offered_exactly_to_those_the_command_accepts(
    world: World, command: str, requester: str, reader: str
) -> None:
    permit = _fresh(world, command, requester)
    offered = command in _offered(world, permit, reader)
    assert offered == _accepted(world, reader, command, permit), (command, requester, reader)
    assert offered == (reader == "sue" and requester != "sue"), (command, requester, reader)


@pytest.mark.parametrize("command", ["RevalidatePermit", "HandBackPermit"])
@pytest.mark.parametrize(("requester", "reader"), CASES)
def test_party_commands_are_offered_exactly_to_those_the_command_accepts(
    world: World, command: str, requester: str, reader: str
) -> None:
    permit = _fresh(world, command, requester)
    offered = command in _offered(world, permit, reader)
    assert offered == _accepted(world, reader, command, permit), (command, requester, reader)
    assert offered == (reader in ("rob", "sue")), (command, requester, reader)


def test_the_same_predicate_serves_the_handler_and_the_hook() -> None:
    from tl_mod_permits import actions, parties
    from tl_mod_permits.handlers import permit

    for name in ("may_decide", "is_party"):
        assert getattr(actions, name) is getattr(parties, name) is getattr(permit, name)
    assert parties.may_decide("a", "b") and not parties.may_decide("a", "a")
    assert parties.is_party("a", "a", False) and parties.is_party("a", "b", True)
    assert not parties.is_party("a", "b", False)


def test_a_hidden_record_is_not_found_as_before(world: World) -> None:
    from tl_core.services.errors import RecordNotFoundError

    hidden = world.hidden_record()
    with open_uow(world.db, readonly=True) as uow:
        with pytest.raises(RecordNotFoundError):
            allowed_actions(uow, hidden, actor="user:rob", holds=lambda lv: True)
