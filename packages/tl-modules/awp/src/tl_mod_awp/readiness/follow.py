"""The readiness follower: ``tl awp worker`` reads ``outbox_events`` after its own cursor and
hands each event to ``hooks.on_event`` in its own unit of work.

The cursor is a ``rule_cursor`` row named ``awp.readiness`` (that table is ``(name, last_seq)``);
when the table is absent the position is kept in memory. A new follower starts at the head of the
outbox and first queues an evaluation for the IWPs in Constraint check or Ready (bounded per
scope by ``hooks.FALLBACK_CAP``), so nothing before it started is missed.

A date passes without an event, so each poll also asks, once per site day of a project, for the
IWPs in Constraint check or Ready whose saved evaluation is for an earlier day (or that have
none): at most ``hooks.FALLBACK_CAP`` a scope per poll, in id order, until all were asked. The
position is in memory; after a restart the saved evaluation days say what is still to ask.
One read-only unit of work finds the projects with something to ask; only those are written to.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import date
from typing import Final
from zoneinfo import ZoneInfo

from sqlalchemy import Connection, text
from tl_core import sitetime
from tl_core.ledger import Event
from tl_core.settings.instants import to_us
from tl_core.settings.layers import project_of_scope
from tl_core.settings.registry import get_definition
from tl_core.settings.resolver import load_snapshot, resolve_from
from tl_core.uow import UnitOfWork
from tl_core.util import utcnow
from tl_core.webhooks.rows import OUTBOX_COLUMNS, OutboxRow

from tl_mod_awp.common import has_table
from tl_mod_awp.names import IWP, IWP_CHECK, IWP_READY, READINESS_TABLE
from tl_mod_awp.readiness import hooks
from tl_mod_awp.readiness.engine import Checks, request

log = logging.getLogger(__name__)

CURSOR_NAME: Final = "awp.readiness"
CURSOR_TABLE: Final = "rule_cursor"
BATCH: Final = 100
POISON_AFTER: Final = 3
_HEAD = text("SELECT COALESCE(MAX(seq), 0) FROM outbox_events")
_READ = text(f"SELECT {OUTBOX_COLUMNS} FROM outbox_events WHERE seq > :after ORDER BY seq LIMIT :n")
_GET = text(f"SELECT last_seq FROM {CURSOR_TABLE} WHERE name = :n")
_PUT = text(f"UPDATE {CURSOR_TABLE} SET last_seq = :seq WHERE name = :n AND last_seq < :seq")
_NEW = text(f"INSERT INTO {CURSOR_TABLE} (name, last_seq) VALUES (:n, :seq)")
_SCOPES = text(
    "SELECT DISTINCT scope FROM cur_core_record WHERE type = :type AND voided = :no "
    "AND status IN (:check, :ready)"
)
#: per scope, the earliest saved evaluation day of its IWPs to ask about ('' for none saved)
_OLDEST = text(
    "SELECT r.scope, MIN(COALESCE(g.today, '')) AS oldest FROM cur_core_record r "
    f"LEFT JOIN {READINESS_TABLE} g ON g.iwp_id = r.id "
    "WHERE r.type = :type AND r.voided = :no AND r.status IN (:check, :ready) "
    "GROUP BY r.scope ORDER BY r.scope"
)
_STALE = text(
    "SELECT r.id FROM cur_core_record r "
    f"LEFT JOIN {READINESS_TABLE} g ON g.iwp_id = r.id "
    "WHERE r.scope = :scope AND r.type = :type AND r.voided = :no "
    "AND r.status IN (:check, :ready) AND r.id > :after "
    "AND (g.today IS NULL OR g.today < :day) ORDER BY r.id LIMIT :limit"
)


def event_of(row: OutboxRow) -> Event:
    """The ledger ``Event`` shape ``on_event`` reads (ids and payload; no hash chain)."""
    return Event(
        event_type=row.event_type,
        schema_version=row.schema_version,
        payload=dict(row.data),
        seq=row.seq,
        event_id=row.event_id,
        stream_id=row.stream_id,
        stream_type=row.stream_type,
        stream_version=row.stream_version,
        scope=row.scope,
        actor=row.actor,
        recorded_at=row.recorded_at,  # type: ignore[arg-type]
        effective_at=row.recorded_at,  # type: ignore[arg-type]
        correlation_id=row.correlation_id,
        causation_id=None,
        source=row.source,
        prev_hash=None,
        hash="",
    )


class Follower:
    def __init__(
        self,
        open_uow: Callable[..., AbstractContextManager[UnitOfWork]],
        checks: Checks | None = None,
        batch: int = BATCH,
    ) -> None:
        self._open = open_uow
        self._checks = checks
        self._batch = batch
        self._seq: int | None = None
        self._failed: tuple[int, int] = (0, 0)  # (seq, consecutive failures)
        #: per scope: the site day, the last id asked, and whether that day is finished
        self._days: dict[str, tuple[date, str, bool]] = {}

    def _read(self, conn: Connection) -> int | None:
        if not has_table(conn, CURSOR_TABLE):
            return self._seq
        row = conn.execute(_GET, {"n": CURSOR_NAME}).first()
        return None if row is None else int(row.last_seq)

    def _write(self, conn: Connection, seq: int) -> None:
        """Store the cursor row; the in-memory position moves after the unit of work commits."""
        if not has_table(conn, CURSOR_TABLE):
            return
        if conn.execute(_GET, {"n": CURSOR_NAME}).first() is None:
            conn.execute(_NEW, {"n": CURSOR_NAME, "seq": seq})
        else:
            conn.execute(_PUT, {"n": CURSOR_NAME, "seq": seq})

    def _start(self) -> None:
        position: int | None = None
        with self._open() as uow:
            conn = uow.conn()
            if self._read(conn) is None:
                head = int(conn.execute(_HEAD).scalar_one())
                params = {"type": IWP, "no": False, "check": IWP_CHECK, "ready": IWP_READY}
                for scope in [str(r.scope) for r in conn.execute(_SCOPES, params)]:
                    request(uow, hooks.fallback_ids(conn, scope), reason="follower start")
                self._write(conn, head)
                position = head
            else:
                position = self._read(conn)
        self._seq = position

    def _ask_day(self, scope: str) -> int:
        """The next batch of ``scope``'s IWPs not yet evaluated for its site day."""
        with self._open() as uow:
            conn = uow.conn()
            if not has_table(conn, READINESS_TABLE):
                return 0
            day = sitetime.site_day(conn, scope, utcnow())
            seen, after, finished = self._days.get(scope, (day, "", False))
            if seen != day:
                after, finished = "", False
            if finished:
                return 0
            params = {
                "scope": scope,
                "type": IWP,
                "no": False,
                "check": IWP_CHECK,
                "ready": IWP_READY,
                "after": after,
                "day": day.isoformat(),
                "limit": hooks.FALLBACK_CAP,
            }
            ids = [str(r.id) for r in conn.execute(_STALE, params)]
            queued = request(uow, ids, reason="new site day")
        # the unit of work committed
        last = ids[-1] if ids else after
        self._days[scope] = (day, last, len(ids) < hooks.FALLBACK_CAP)
        return queued

    def _turned(self) -> list[str]:
        """The scopes with an IWP still to ask about for their site day. Reads only, in a number
        of statements that does not grow with the projects (the zones are read in one go)."""
        params = {"type": IWP, "no": False, "check": IWP_CHECK, "ready": IWP_READY}
        turned: list[str] = []
        with self._open(readonly=True) as uow:
            conn = uow.conn()
            if not has_table(conn, READINESS_TABLE):
                return turned
            oldest = [(str(r.scope), str(r.oldest)) for r in conn.execute(_OLDEST, params)]
            zone = get_definition(sitetime.KEY_TIME_ZONE)
            settings = load_snapshot(conn, [zone.key])
        now = utcnow()
        for scope, stored in oldest:
            try:  # the rule of ``sitetime.site_day``, over settings read once
                name = resolve_from(
                    zone, settings, project=project_of_scope(scope), at_us=to_us(now)
                ).value
                day = now.astimezone(ZoneInfo(str(name))).date()
            except Exception:  # one project's failure does not stop the others
                log.exception("readiness follower could not find the day in %s", scope)
                continue
            seen, _, finished = self._days.get(scope, (day, "", False))
            if seen == day and finished:
                continue
            if stored >= day.isoformat():
                self._days[scope] = (day, "", True)
                continue
            turned.append(scope)
        return turned

    def _day_turned(self) -> int:
        queued = 0
        for scope in self._turned():
            try:
                queued += self._ask_day(scope)
            except Exception:  # one project's failure does not stop the others
                log.exception("readiness follower could not ask for the day in %s", scope)
        return queued

    def poll(self) -> int:
        """Handle one batch of new events, then the day of each project; the number of
        evaluations queued."""
        if self._seq is None:
            self._start()
        with self._open(readonly=True) as uow:
            rows = [
                OutboxRow.from_mapping(r)
                for r in uow.conn()
                .execute(_READ, {"after": self._seq, "n": self._batch})
                .mappings()
            ]
        queued = 0
        for row in rows:
            try:
                with self._open() as uow:
                    queued += hooks.on_event(uow, event_of(row), self._checks)
                    self._write(uow.conn(), row.seq)
                self._seq = row.seq  # the unit of work committed
            except Exception:
                seq, n = self._failed
                n = n + 1 if seq == row.seq else 1
                self._failed = (row.seq, n)
                log.exception(
                    "readiness follower failed on seq %s (%s of %s)", row.seq, n, POISON_AFTER
                )
                if n >= POISON_AFTER:
                    try:
                        with self._open() as uow:
                            self._write(uow.conn(), row.seq)
                        self._seq = row.seq
                        self._failed = (0, 0)
                    except Exception:
                        log.exception("readiness follower could not skip seq %s", row.seq)
                break  # the cursor stays; the next poll retries (request is idempotent)
        return queued + self._day_turned()


__all__ = ["BATCH", "CURSOR_NAME", "Follower", "event_of"]
