"""P2-READY-S6: ``KitCase.actors``, a cleared person for a command the uncleared lead may not run.

The toy module is the scaffold register whose ``TagScaffoldGreen`` (a controller's word) is
refused, after its own checks, to a person who does not read restricted records."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import replace
from typing import Any

import pytest
from tl_adapters.db import DbTarget
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_mod_scaffold import module as scaffold
from tl_testkit.kit.conformance import (
    KitCase,
    _installed,  # pyright: ignore[reportPrivateUsage]
    check,
)
from tl_testkit.kit.world import CLEARED, LEAD
from tl_testkit.scaffold.case import CASE

NewDb = Callable[[], DbTarget]
GUARDED = "TagScaffoldGreen"
NAMED = replace(CASE, actors={GUARDED: CLEARED})
REFUSED = "only a cleared person may tag"


@pytest.fixture
def ran(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[tuple[str, str]]]:
    """The toy guard; yields ``(command, actor)`` of every run that reached a handler, and
    ``("own refusal", actor)`` where the guarded command's real handler refused."""
    seen: list[tuple[str, str]] = []

    def watched(row: Any) -> Any:
        def handler(uow: Any, cmd: Any) -> Any:
            seen.append((row.model.__name__, cmd.actor))
            guarded = row.model.__name__ == GUARDED
            try:
                result = row.handler(uow, cmd)
            except Exception:
                if guarded:
                    seen.append(("own refusal", cmd.actor))
                raise
            if guarded and not cf.viewer_for_actor(uow.conn(), cmd.actor).level:
                raise ForbiddenError(REFUSED)  # the unit of work rolls back
            return result

        return replace(row, handler=handler)

    monkeypatch.setattr(scaffold, "COMMANDS", tuple(watched(r) for r in scaffold.COMMANDS))
    yield seen


@pytest.mark.parametrize("rule", ["commands_work", "offers", "not_found", "hidden_left_out"])
def test_the_named_actor_runs_the_command(
    new_db: NewDb, ran: list[tuple[str, str]], rule: str
) -> None:
    check(NAMED, rule, new_db())


def test_a_module_that_names_nothing_is_refused(new_db: NewDb, ran: list[tuple[str, str]]) -> None:
    with pytest.raises(AssertionError, match=REFUSED):
        check(CASE, "commands_work", new_db())


def test_an_entry_the_lead_does_not_need_fails(new_db: NewDb) -> None:
    """Without the toy guard the lead runs the command: the entry would only hide the lead."""
    with pytest.raises(AssertionError, match=f"actors names {GUARDED}, which lead is not"):
        check(NAMED, "commands_work", new_db())


def test_only_the_named_command_runs_as_the_cleared_actor(
    new_db: NewDb, ran: list[tuple[str, str]]
) -> None:
    check(NAMED, "commands_work", new_db())
    # the lead tries it once and is refused
    assert [a for c, a in ran if c == GUARDED].count(f"user:{LEAD}") == 1
    assert {a for c, a in ran if c == GUARDED} == {f"user:{LEAD}", f"user:{CLEARED}"}
    assert {a for c, a in ran if c == "DesignScaffold"} == {f"user:{LEAD}"}


def test_a_hidden_target_is_asked_as_the_lead(new_db: NewDb, ran: list[tuple[str, str]]) -> None:
    check(NAMED, "not_found", new_db())
    assert {a for c, a in ran if c == "own refusal"} == {f"user:{LEAD}"}


def test_the_lead_stays_uncleared_and_the_cleared_actor_is_made_only_when_named(
    new_db: NewDb,
) -> None:
    held = (
        "SELECT count(*) FROM events WHERE event_type LIKE '%Role%' AND payload LIKE '%superuser%'"
    )
    counts: list[int] = []
    for case in (CASE, NAMED):
        with _installed(case, new_db(), ledger=True, partial=False) as s:
            record_id = s.make()
            assert s.world.hide(record_id)
            assert not s.world.readable(record_id, LEAD)
            assert s.world.readable(record_id, CLEARED)
            counts.append(int(s.world.scalar(held)))
    assert counts[1] == counts[0] + 2  # the two projects


@pytest.mark.parametrize(
    "actors", [{"NoSuchCommand": CLEARED}, {GUARDED: "worker"}], ids=["command", "person"]
)
def test_a_stray_actor_entry_fails(new_db: NewDb, actors: dict[str, str]) -> None:
    case: KitCase = replace(CASE, actors=actors)
    with pytest.raises(AssertionError, match="actors names"):
        check(case, "commands_work", new_db())
