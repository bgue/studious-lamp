"""The plan row of ``ch_session``: one live plan, claimed once, by the version it was read at."""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from sqlalchemy import text  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.stopwork import store  # noqa: E402
from tl_testkit.channels.stopwork_world import (  # noqa: E402, I001
    Field,
    chat,
    clock,
    db,
    field,
    sms,
)

__all__ = ["chat", "clock", "db", "field", "sms"]


def test_a_stale_read_cannot_claim_a_plan_that_was_replaced(field: Field) -> None:
    binding = field.binding("uma")
    now = field.lab.clock.now
    with open_uow(field.lab.db) as uow:
        store.save(uow.conn(), binding, ["P1"], now)
        old = store.live_plan(uow.conn(), binding, now)
        store.save(uow.conn(), binding, ["P2"], now)  # a second HALT, same instant
        assert old is not None
        assert store.claim(uow.conn(), binding, old, now) is False  # not the plan it read
        new = store.live_plan(uow.conn(), binding, now)
        assert new is not None and new.permits == ("P2",)
        store.set_echo_ref(uow.conn(), binding, old, "stale-ref")  # a stale ref changes nothing
        again = store.live_plan(uow.conn(), binding, now)
        assert again is not None and again.echo_ref is None
        assert store.claim(uow.conn(), binding, new, now) is True
        assert store.claim(uow.conn(), binding, new, now) is False  # once
        assert store.live_plan(uow.conn(), binding, now) is None


def test_a_plan_is_live_for_ten_minutes_to_the_second_and_a_replacement_renews_it(
    field: Field,
) -> None:
    binding = field.binding("uma")
    now = field.lab.clock.now
    with open_uow(field.lab.db) as uow:
        store.save(uow.conn(), binding, ["P1"], now)
        edge = now + timedelta(minutes=10)
        assert store.live_plan(uow.conn(), binding, edge - timedelta(seconds=1)) is not None
        assert store.live_plan(uow.conn(), binding, edge) is None
        assert store.claim(uow.conn(), binding, store.Plan(("P1",), None, "x"), now) is False


def test_a_row_without_a_plan_or_with_a_damaged_or_foreign_one_is_no_plan(field: Field) -> None:
    binding = field.binding("uma")
    now = field.lab.clock.now
    far = "2999-01-01T00:00:00Z"
    cases = [
        None,  # a focus-only row
        '{"kind": "relay", "permits": ["P1"]}',  # another kind
        '{"kind": "halt", "permits": []}',  # nothing to confirm
        '{"kind": "halt", "permits": "P1"}',  # a damaged plan
        '["halt"]',
        '"halt"',
    ]
    for plan in cases:
        with open_uow(field.lab.db) as uow:
            conn = uow.conn()
            conn.execute(text("DELETE FROM ch_session"))
            conn.execute(
                text(
                    "INSERT INTO ch_session (binding_id, plan_json, nonce, attempts, used, "
                    "expires_at) VALUES (:b, :p, 'n', 0, :no, :far)"
                ),
                {"b": binding, "p": plan, "no": False, "far": far},
            )
            assert store.live_plan(conn, binding, now) is None, plan


def test_a_used_plan_is_no_plan_and_a_new_halt_makes_a_fresh_one(field: Field) -> None:
    binding = field.binding("uma")
    now = field.lab.clock.now
    with open_uow(field.lab.db) as uow:
        store.save(uow.conn(), binding, ["P1"], now)
        plan = store.live_plan(uow.conn(), binding, now)
        assert plan is not None and store.claim(uow.conn(), binding, plan, now)
        assert store.live_plan(uow.conn(), binding, now) is None
        store.save(uow.conn(), binding, ["P1"], now)
        again = store.live_plan(uow.conn(), binding, now)
        assert again is not None and again.nonce != plan.nonce
