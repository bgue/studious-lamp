"""AH1: Verify is offered exactly when the command would accept the person (run it).

VerifyInspection refuses the person who recorded the result and VerifyPunchItem the person who
cleared the item; the offer is withheld from them by the same predicate. For each reader (the
doer, another permitted person, a controller, a controller who is also the doer) the real read
offers Verify if and only if the command run as that person succeeds on a fresh record.
"""

from __future__ import annotations

import pytest
from tl_adapters.db import open_uow
from tl_core.actions import allowed_actions
from tl_core.auth.module_roles import holder_for_actor
from tl_testkit.quality.insp_world import InspWorld, answers
from tl_testkit.quality.punch_world import World

#: (doer, reader): the doer records or clears, the reader looks and then tries to verify.
CASES = [
    ("rob", "rob"),  # the doer (a controller)
    ("rob", "ian"),  # another permitted person, not a controller
    ("rob", "sue"),  # a controller
    ("sue", "sue"),  # a controller who did the work
    ("rob", "vera"),  # a viewer
]


def _offered(db, record: str, reader: str) -> set[str]:  # type: ignore[no-untyped-def]
    actor = f"user:{reader}"
    with open_uow(db, readonly=True) as uow:
        found = allowed_actions(
            uow,
            record,
            actor=actor,
            holds=lambda level: level == "user",
            holder=holder_for_actor(uow.conn(), actor),
        )
    return {o.command for o in found.actions}


def _runs(call, reader: str, command: str, **fields: str) -> bool:  # type: ignore[no-untyped-def]
    try:
        call(reader, command, **fields)
    except Exception:
        return False
    return True


@pytest.mark.parametrize(("doer", "reader"), CASES)
def test_verify_inspection_is_offered_exactly_when_it_is_accepted(
    insp: InspWorld, doer: str, reader: str
) -> None:
    item = insp.scheduled()
    insp.recorded(item, who=doer, answers=answers())
    offered = "VerifyInspection" in _offered(insp.db, item, reader)
    assert offered == _runs(insp.call, reader, "VerifyInspection", inspection=item)
    assert offered == (reader == "sue" and doer != "sue"), (doer, reader)


@pytest.mark.parametrize(("doer", "reader"), CASES)
def test_verify_punch_item_is_offered_exactly_when_it_is_accepted(
    world: World, doer: str, reader: str
) -> None:
    item = world.raise_item()
    world.call(doer, "ClearPunchItem", punch_item=item, note="done")
    offered = "VerifyPunchItem" in _offered(world.db, item, reader)
    assert offered == _runs(world.call, reader, "VerifyPunchItem", punch_item=item)
    assert offered == (reader in ("sue", "rob") and doer != reader), (doer, reader)


def test_the_same_predicate_serves_the_handlers_and_the_hook() -> None:
    from tl_mod_quality import actions, parties
    from tl_mod_quality.handlers import inspection, punch

    for module in (actions, inspection, punch):
        assert module.may_verify is parties.may_verify
    assert parties.may_verify("a", "b") and not parties.may_verify("a", "a")
