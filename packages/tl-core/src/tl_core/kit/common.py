"""The helpers every module used to copy, in one place (ADR-0046 decision 6)."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import Connection, text
from tl_schema.ddl_loader import statements

from tl_core import sitetime
from tl_core.ledger import Event, iso_utc
from tl_core.services.commands import Command
from tl_core.util import new_ulid, utcnow

FEED_NONE = "none"
_TOUCH_SQL = text(
    "UPDATE cur_core_record SET version = :version, last_seq = :last_seq, updated_at = :stamp, "
    "conformance = COALESCE(:conformance, conformance), "
    "effective_schema_hash = COALESCE(:hash, effective_schema_hash) WHERE id = :id"
)
_VERSION_SQL = text("SELECT version FROM cur_core_record WHERE id = :id")
_STATUS_SQL = text("SELECT status FROM cur_core_record WHERE id = :id")


def due_day(conn: Connection, scope: str) -> str:
    """The day due and overdue are counted from, as ``YYYY-MM-DD``: the calendar day on the site
    of ``scope``, never the machine's. A ``company`` list takes the company's zone: its records
    belong to no one site. Ask after the access check."""
    return sitetime.site_day(conn, scope, utcnow()).isoformat()


def ddl_for(table: str, dialect: str) -> list[str]:
    """The generated CREATE statements of ``table`` for ``dialect`` (``ValueError`` otherwise)."""
    if dialect == "sqlite" or dialect == "postgres":
        return statements(table, dialect)
    raise ValueError(f"unsupported dialect: {dialect}")


def touch_record(
    conn: Connection,
    event: Event,
    *,
    conformance: str | None = None,
    schema_hash: str | None = None,
) -> None:
    """Move the envelope row of the event's stream to the event's version."""
    params: dict[str, Any] = {
        "id": event.stream_id,
        "version": event.stream_version,
        "last_seq": event.seq,
        "stamp": iso_utc(event.recorded_at),
        "conformance": conformance,
        "hash": schema_hash,
    }
    if conn.execute(_TOUCH_SQL, params).rowcount == 0:
        raise LookupError(f"no cur_core_record row for stream {event.stream_id}")


def require_row(rowcount: int, table: str, event: Event) -> None:
    """An event that changes a row finds it: a missing one is a broken stream, not a no-op."""
    if rowcount == 0:
        raise LookupError(f"no {table} row for stream {event.stream_id}")


def json_text(value: Any) -> str:
    """Canonical JSON (``None`` is ``null``; the kit's ``json`` convert keeps it NULL instead)."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def correlated[C: Command](cmd: C) -> C:
    """``cmd`` with a correlation id, so every event of the command carries the same one."""
    if cmd.correlation_id is not None:
        return cmd
    return cmd.model_copy(update={"correlation_id": new_ulid()})


def version_of(conn: Connection, record_id: str) -> int:
    found = conn.execute(_VERSION_SQL, {"id": record_id}).scalar_one_or_none()
    if found is None:
        raise LookupError(f"no record {record_id!r}")
    return int(found)


def record_state(conn: Connection, record_id: str, initial: str) -> str:
    found = conn.execute(_STATUS_SQL, {"id": record_id}).scalar_one_or_none()
    return initial if found is None else str(found)


def silent(payload: dict[str, Any]) -> dict[str, Any]:
    """``payload`` with the feed policy of the events that make no card."""
    return {**payload, "feed_policy": FEED_NONE}
