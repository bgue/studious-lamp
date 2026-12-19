"""The notice worker: follows the ledger after its cursor and raises the notices of ``SOURCES``.

The shape of ``RulesWorker`` (``tl_core.integration.rules.engine``): ``run_once`` reads a batch of
outbox rows after the cursor ``notifier`` (``ch_cursor``) and moves the cursor past them, the clock
is injected, and the kill switch is read on every batch and every event, never once at start.
An event is handled in one unit of work together with its cursor move, so a failure leaves the
cursor behind it. An event whose handling raises is logged by its exception type and passed over
(a poison event does not stop the line), and the cursor moves on.

Before the new events, every held notice whose quiet hours are over is sent (within the caps), and
the optional ``purge`` hook (the channel module's ``purge_due``) runs with the injected clock.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime

from sqlalchemy import Connection, text

from tl_core.auth.names import actor_for
from tl_core.auth.queries import list_accounts
from tl_core.channels.notify import caps, feed
from tl_core.channels.notify.send import (
    KIND_BY_TYPE,
    NoticeEnv,
    NoticeRequest,
    held_notices,
    release,
    send_notice,
)
from tl_core.channels.notify.sources import SOURCES, Source
from tl_core.channels.resolver import AccountRef, resolve_assignee
from tl_core.integration.killswitch import kill_switch_on
from tl_core.integration.rules.engine import read_outbox
from tl_core.services.errors import RetryableTransactionError
from tl_core.uow import UnitOfWork
from tl_core.webhooks.base import UowFactory
from tl_core.webhooks.rows import OutboxRow, as_object, load_json

log = logging.getLogger(__name__)

CURSOR_NAME = "notifier"
BATCH_EVENTS = 100
Purge = Callable[[Connection, datetime], int]
Clock = Callable[[], datetime]


@dataclass
class NoticeStats:
    read: int = 0
    raised: int = 0
    released: int = 0
    purged: int = 0
    failed: int = 0
    cursor: int = 0


def get_cursor(conn: Connection) -> int:
    found = conn.execute(text("SELECT seq FROM ch_cursor WHERE name = :n"), {"n": CURSOR_NAME})
    value = found.scalar_one_or_none()
    return 0 if value is None else int(value)


def set_cursor(conn: Connection, seq: int) -> None:
    done = conn.execute(
        text("UPDATE ch_cursor SET seq = :s WHERE name = :n"), {"s": seq, "n": CURSOR_NAME}
    )
    if done.rowcount == 0:
        conn.execute(
            text("INSERT INTO ch_cursor (name, seq) VALUES (:n, :s)"), {"n": CURSOR_NAME, "s": seq}
        )


def account_refs(conn: Connection) -> list[AccountRef]:
    """The accounts the resolver chooses from (an account's status maps to ``active``)."""
    return [
        AccountRef(
            account_id=a.account_id,
            username=a.username,
            display_name=a.display_name,
            kind=a.kind,  # type: ignore[arg-type]
            active=a.status == "active",
        )
        for a in list_accounts(conn)
    ]


class NoticeWorker:
    """One instance per process; safe to run twice (the cursor and the caps are in the database)."""

    def __init__(
        self,
        open_uow: UowFactory,
        env: NoticeEnv,
        *,
        sources: Mapping[str, Source] = SOURCES,
        purge: Purge | None = None,
        batch: int = BATCH_EVENTS,
    ) -> None:
        self._open = open_uow
        self._env = env
        self._sources = sources
        self._purge = purge
        self._batch = batch

    def run_once(self, clock: Clock | None = None) -> NoticeStats:
        """Handle up to one batch: held notices first, then the events after the cursor."""
        env = self._env if clock is None else replace(self._env, clock=clock)
        with self._open() as uow:
            conn = uow.conn()
            cursor = get_cursor(conn)
            rows = read_outbox(conn, cursor, self._batch)
            stopped = caps.killed(conn) or kill_switch_on(conn)  # read on every batch
            held = [] if stopped else held_notices(conn, self._batch)
        stats = NoticeStats(read=len(rows), cursor=cursor)
        if self._purge is not None and not stopped:
            with self._open() as uow:
                stats.purged = self._purge(uow.conn(), env.clock())
        for item in held:
            with self._open() as uow:
                stats.released += 1 if release(uow, env, item) is not None else 0
        for row in rows:
            self._event(row, env, stats)
        return stats

    def run_until_idle(self, clock: Clock | None = None) -> NoticeStats:
        total = NoticeStats()
        while True:
            stats = self.run_once(clock)
            total.read += stats.read
            total.raised += stats.raised
            total.released += stats.released
            total.purged += stats.purged
            total.failed += stats.failed
            total.cursor = max(total.cursor, stats.cursor)
            if stats.read == 0:
                return total

    def _event(self, row: OutboxRow, env: NoticeEnv, stats: NoticeStats) -> None:
        source = self._sources.get(row.event_type)
        try:
            with self._open() as uow:
                if source is not None and row.stream_type == source.stream_type:
                    stats.raised += raise_notices(uow, env, source, row)
                set_cursor(uow.conn(), row.seq)
        except RetryableTransactionError:
            raise
        except Exception as exc:  # the unit of work is rolled back; the line goes on
            log.warning("a notice event was passed over: %s", type(exc).__name__)
            stats.failed += 1
            with self._open() as uow:
                set_cursor(uow.conn(), row.seq)
        stats.cursor = row.seq


_EVENT = text("SELECT payload FROM events WHERE event_id = :id")
_RECORD = text("SELECT id, key, type, scope, voided FROM cur_core_record WHERE id = :id")


def raise_notices(uow: UnitOfWork, env: NoticeEnv, source: Source, row: OutboxRow) -> int:
    """The notices of one event of ``source``: one per resolved recipient; how many were judged."""
    conn = uow.conn()
    payload = as_object(load_json(conn.execute(_EVENT, {"id": row.event_id}).scalar_one()))
    record = conn.execute(_RECORD, {"id": row.stream_id}).first()
    if record is None or record.voided or record.key is None:
        return 0
    req = NoticeRequest(
        record_id=str(record.id),
        record_key=str(record.key),
        kind_word=KIND_BY_TYPE.get(str(record.type), source.kind_word),
        scope=str(record.scope),
        klass=source.klass,
        template_id=source.template_id,
    )
    accounts = account_refs(conn)
    judged = 0
    for given in source.recipients(payload):
        found = resolve_assignee(given, accounts)
        if found.account_id is None:  # no match: the feed carries it, nothing is sent
            feed.post(
                uow,
                req.scope,
                f"{req.klass.capitalize()} notice about "
                f"{feed.ref(req.kind_word, req.record_key)} was not "
                "sent: the assignee did not match one account.",
            )
            continue
        account = next(a for a in accounts if a.account_id == found.account_id)
        send_notice(uow, env, req, actor_for(account.kind, account.username))  # type: ignore[arg-type]
        judged += 1
    return judged
