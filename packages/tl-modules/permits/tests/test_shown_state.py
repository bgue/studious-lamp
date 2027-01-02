"""The permits shown-state hook: an Active permit whose validity ended reads Lapsed."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_mod_permits.shown_state import shown_states
from tl_testkit.permits.permit_world import World

TICK = timedelta(microseconds=1)


def _asked(world: World, ids: list[str], now: datetime) -> dict[str, str]:
    with open_uow(world.db, readonly=True) as uow:
        return shown_states(uow.conn(), ids, now)


def _set(world: World, sql: str, **params: object) -> None:
    with open_uow(world.db) as uow:
        uow.conn().execute(text(sql), params)


def _end(world: World, permit: str) -> datetime:
    return datetime.fromisoformat(str(world.row(permit)["valid_until"]))


def test_past_and_end_instant_are_lapsed_and_future_is_left_out(world: World) -> None:
    permit = world.active()
    end = _end(world, permit)
    assert _asked(world, [permit], end - TICK) == {}
    assert _asked(world, [permit], end) == {permit: "Lapsed"}
    assert _asked(world, [permit], end + TICK) == {permit: "Lapsed"}


def test_no_end_is_lapsed(world: World) -> None:
    permit = world.active()
    _set(world, "UPDATE cur_permits_permit SET valid_until = NULL WHERE id = :i", i=permit)
    assert _asked(world, [permit], world.at) == {permit: "Lapsed"}


def test_only_stored_active_records_that_are_not_voided_are_given(world: World) -> None:
    requested = world.request()
    suspended = world.active()
    world.call("uma", "SuspendPermit", permit=suspended, reason="wind")
    voided = world.active()
    _set(world, "UPDATE cur_core_record SET voided = :yes WHERE id = :i", yes=True, i=voided)
    kept = world.active()
    later = world.at + timedelta(days=30)
    ids = [requested, suspended, voided, kept, "no-such-id"]
    assert _asked(world, ids, later) == {kept: "Lapsed"}
    assert _asked(world, [], later) == {}
