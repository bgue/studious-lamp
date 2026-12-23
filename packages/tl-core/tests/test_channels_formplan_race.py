"""Bursts of guesses at one form plan and bursts of wrong tries on one day (P2-SITEFORMS-S5 fix).

The cap of three wrong guesses per plan and the ten wrong tries per binding and day must hold when
messages arrive at the same moment on two or more connections (Postgres, READ COMMITTED): the try
is charged by one conditional update BEFORE the code is checked, and the day count is
``try_count + 1`` in the database. Each concurrent test runs on Postgres only (a SQLite file has
one writer at a time); the sequential tests run on both adapters.
"""

from __future__ import annotations

import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402
from tl_adapters.db import make_engine, open_uow  # noqa: E402
from tl_core.channels.formplan import FormOutcome, code, handle_yes, lock, store  # noqa: E402
from tl_core.channels.grammar import Parsed  # noqa: E402
from tl_core.channels.notify.templates import (  # noqa: E402
    FORM_EXPIRED,
    FORM_VOID,
    FORM_WRONG,
)
from tl_testkit.channels.formplan_world import (  # noqa: E402, I001
    FormField,
    chat,
    clock,
    db,
    form_field,
    sms,
)

__all__ = ["chat", "clock", "db", "form_field", "sms"]
BURST = 8


def only_postgres(adapter_name: str) -> None:
    if adapter_name != "postgres":
        pytest.skip("a concurrent burst needs two writers: Postgres")


def sent_run(uow: Any, ctx: Any, plan: store.FormPlan) -> FormOutcome:
    return FormOutcome("sent", key="K-1")


def burst(field: FormField, codes: list[str]) -> list[str]:
    """One ``YES <code>`` per code, all at once, each on its own connection: the reply texts."""
    start = threading.Barrier(len(codes))

    def one(item: tuple[int, str]) -> str:
        index, supplied = item

        def call(uow: Any, ctx: Any, parsed: Parsed) -> Any:
            return handle_yes(uow, ctx, parsed, sent_run)

        start.wait(timeout=20)
        sent = field.direct(
            call,
            "uma",
            Parsed("yes", supplied),
            message_id=f"burst-{index}",
            replay_id=f"fake-sms:burst-{index}",
        )
        return str(sent.template_id)

    with ThreadPoolExecutor(len(codes)) as pool:
        return list(pool.map(one, enumerate(codes)))


# --- the plan's three tries --------------------------------------------------------------------


def test_a_burst_of_wrong_guesses_is_charged_at_most_three_times(
    adapter_name: str, form_field: FormField, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Through the whole handler, one unit per message (the Postgres adapter also holds its ledger
    lock per unit, so this is the end-to-end check; the plain-connection test below is the one
    that does not lean on that lock)."""
    only_postgres(adapter_name)
    review = form_field.review()
    checked: list[str] = []
    real = code.check

    def check(supplied: str, expected: str) -> bool:
        checked.append(supplied)
        return real(supplied, expected)

    monkeypatch.setattr(code, "check", check)
    replies = burst(form_field, [form_field.wrong_code(review)] * BURST)
    assert len(checked) <= store.MAX_ATTEMPTS  # no fourth guess was ever looked at
    assert replies.count(FORM_EXPIRED) == BURST - store.MAX_ATTEMPTS
    assert replies.count(FORM_VOID) == 1 and replies.count(FORM_WRONG) == 2
    assert form_field.attempts("uma") == store.MAX_ATTEMPTS and form_field.form_plan("uma") is None
    assert form_field.tries_today("uma") == store.MAX_ATTEMPTS
    assert form_field.run.calls == []


def test_a_right_guess_in_a_burst_of_wrong_ones_still_confirms_once(
    adapter_name: str, form_field: FormField
) -> None:
    only_postgres(adapter_name)
    review = form_field.review()
    bad = form_field.wrong_code(review)
    replies = burst(form_field, [bad, bad] + [review.typed] * 4)
    sent = [r for r in replies if r not in (FORM_WRONG, FORM_EXPIRED)]
    assert len(sent) == 1, replies  # exactly one confirm, whichever way the burst fell
    assert form_field.plan_row(form_field.binding("uma")).used
    misses = replies.count(FORM_WRONG)  # the wrong guesses that were charged before the claim
    assert form_field.attempts("uma") == misses  # the right guess gave its try back
    assert form_field.tries_today("uma") == misses


def test_plain_connections_charge_a_plan_at_most_three_times(
    adapter_name: str, form_field: FormField
) -> None:
    """Two or more plain READ COMMITTED connections (no ledger lock), all of which read the plan as
    live BEFORE any charges: the conditional update lets three through and answers the rest
    ``None``. A right guess that charges and refunds leaves the count where it was."""
    only_postgres(adapter_name)
    plan = form_field.review().plan
    engine = make_engine(form_field.lab.db)
    ready = threading.Barrier(BURST)

    def one(_: int) -> int | None:
        with engine.begin() as conn:
            seen = store.live(conn, plan.binding_id, form_field.lab.clock.now)
            assert seen is not None
            ready.wait(timeout=20)  # every connection has read the plan live
            return store.charge(conn, seen)

    try:
        with ThreadPoolExecutor(BURST) as pool:
            got = list(pool.map(one, range(BURST)))
        assert sorted(g for g in got if g is not None) == [1, 2, 3]
        assert got.count(None) == BURST - store.MAX_ATTEMPTS
        assert form_field.attempts("uma") == store.MAX_ATTEMPTS
        with engine.begin() as conn:  # a right guess: charge and refund in one transaction
            store.release(conn, plan)
        fresh = form_field.form_plan("uma")
        assert fresh is not None and form_field.attempts("uma") == 0
        waiting = threading.Event()

        def right() -> None:
            with engine.begin() as conn:
                assert store.charge(conn, fresh) == 1
                waiting.set()
                time.sleep(0.5)  # the lock is held while the wrong guesser waits behind it
                store.refund(conn, fresh)

        def wrong() -> int | None:
            waiting.wait(timeout=20)
            with engine.begin() as conn:
                return store.charge(conn, fresh)

        with ThreadPoolExecutor(2) as pool:
            done = pool.submit(right)
            late = pool.submit(wrong)
            done.result()
        assert late.result() == 1  # it saw the refunded count, not the right guess's charge
    finally:
        engine.dispose()


# --- the day count ------------------------------------------------------------------------------


def count_in_threads(db: Any, binding_id: str, n: int, now: datetime) -> list[int]:
    """``n`` plain READ COMMITTED connections count one wrong try each at the same moment."""
    engine = make_engine(db)
    start = threading.Barrier(n)

    def one(_: int) -> int:
        with engine.begin() as conn:
            start.wait(timeout=20)
            return lock.count_wrong(conn, binding_id, now)

    try:
        with ThreadPoolExecutor(n) as pool:
            return list(pool.map(one, range(n)))
    finally:
        engine.dispose()


def test_parallel_wrong_tries_lose_no_increment_and_lock_once(
    adapter_name: str, form_field: FormField
) -> None:
    only_postgres(adapter_name)
    binding = form_field.binding("uma")
    now = form_field.lab.clock.now
    seen = count_in_threads(form_field.lab.db, binding, 12, now)
    assert sorted(seen) == list(range(1, 13))  # no lost increment, no unique-index collision
    rows = form_field.lab.rows(
        "SELECT try_count, locked_at FROM ch_form_try WHERE binding_id = :b", b=binding
    )
    assert len(rows) == 1 and rows[0].try_count == 12 and rows[0].locked_at is not None
    with open_uow(form_field.lab.db, readonly=True) as uow:
        assert lock.locked(uow.conn(), binding, "user:uma", now)


def test_two_first_of_day_writers_both_count(adapter_name: str, form_field: FormField) -> None:
    only_postgres(adapter_name)
    binding = form_field.binding("rob")
    now = form_field.lab.clock.now
    assert sorted(count_in_threads(form_field.lab.db, binding, 2, now)) == [1, 2]


def test_parallel_tries_on_a_new_day_start_the_count_again(
    adapter_name: str, form_field: FormField
) -> None:
    only_postgres(adapter_name)
    binding = form_field.binding("uma")
    now = form_field.lab.clock.now
    for _ in range(10):
        with open_uow(form_field.lab.db) as uow:
            lock.count_wrong(uow.conn(), binding, now - timedelta(days=1))
    assert form_field.tries_today("uma") == 10
    assert sorted(count_in_threads(form_field.lab.db, binding, 6, now)) == [1, 2, 3, 4, 5, 6]
    rows = form_field.lab.rows("SELECT locked_at FROM ch_form_try WHERE binding_id = :b", b=binding)
    assert rows[0].locked_at is None  # yesterday's lock did not carry over


# --- sequential, both adapters ------------------------------------------------------------------


def test_the_count_is_one_row_per_binding_and_the_tenth_sets_the_lock(
    form_field: FormField,
) -> None:
    binding = form_field.binding("uma")
    start = datetime(2026, 12, 21, 23, 59, tzinfo=UTC)
    with open_uow(form_field.lab.db) as uow:
        got = [lock.count_wrong(uow.conn(), binding, start) for _ in range(11)]
        assert got == list(range(1, 12))
        row = (
            uow.conn()
            .execute(
                text("SELECT locked_at FROM ch_form_try WHERE binding_id = :b"), {"b": binding}
            )
            .first()
        )
        assert row is not None and row.locked_at is not None
        before = row.locked_at
        lock.count_wrong(uow.conn(), binding, start + timedelta(seconds=30))
        again = (
            uow.conn()
            .execute(
                text("SELECT locked_at FROM ch_form_try WHERE binding_id = :b"), {"b": binding}
            )
            .first()
        )
        assert again is not None and again.locked_at == before  # set once, not moved
        assert lock.count_wrong(uow.conn(), binding, start + timedelta(minutes=2)) == 1  # next day


def test_charge_refund_and_void_keep_the_cap(form_field: FormField) -> None:
    review = form_field.review()
    plan = review.plan
    with open_uow(form_field.lab.db) as uow:
        conn = uow.conn()
        assert [store.charge(conn, plan) for _ in range(3)] == [1, 2, 3]
        assert store.charge(conn, plan) is None  # at the cap: nothing more is charged
        store.refund(conn, plan)
        assert store.charge(conn, plan) == 3
        store.void(conn, plan)
        assert store.charge(conn, plan) is None  # voided: used
        assert store.live(conn, plan.binding_id, form_field.lab.clock.now) is None


def test_a_charge_on_a_replaced_plan_charges_nothing(form_field: FormField) -> None:
    old = form_field.review().plan
    form_field.review()  # a new nonce replaces it
    with open_uow(form_field.lab.db) as uow:
        assert store.charge(uow.conn(), old) is None
    assert form_field.attempts("uma") == 0


def test_the_try_is_charged_before_the_code_is_checked(
    form_field: FormField, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The order is the guarantee: a guess is looked at only once its try is charged, and a right
    guess gives it back. (A spy on the three calls; the burst tests above need Postgres.)"""
    order: list[str] = []
    for owner, name in ((store, "charge"), (store, "refund"), (code, "check")):
        real = getattr(owner, name)

        def spy(*args: Any, _real: Any = real, _name: str = name) -> Any:
            order.append(_name)
            return _real(*args)

        monkeypatch.setattr(owner, name, spy)
    review = form_field.review()
    form_field.direct(handle(form_field), "uma", Parsed("yes", form_field.wrong_code(review)))
    assert order == ["charge", "check"]
    order.clear()
    form_field.direct(handle(form_field), "uma", Parsed("yes", review.typed))
    assert order == ["charge", "check", "refund"]
    assert form_field.attempts("uma") == 1  # the wrong one stays, the right one was given back


def handle(field: FormField) -> Any:
    def call(uow: Any, ctx: Any, parsed: Parsed) -> Any:
        return handle_yes(uow, ctx, parsed, sent_run)

    return call
