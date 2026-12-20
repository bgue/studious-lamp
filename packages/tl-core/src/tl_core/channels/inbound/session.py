"""The conversation state of a binding: the record in focus (``ch_session``; ADR-0037 d1, d10).

A bare reply ("done") is about the record of the last notice, or of the last key the person typed,
for ``channel.reply_max_hours``. Older than that, the reply gets one refusal line. The focus is the
latest of two things: the ``record_id`` of the session row (set when the person types a key) and
the record of the last notice sent to the binding (read from ``ch_notice``, which the notifier
writes; ``notify/send.py`` is not edited to touch the session). A row that holds a stop-work plan
(S6b) owns its ``expires_at``: setting the focus then moves nothing but ``record_id``, so a focus
can never lengthen the life of a plan. Expired rows are pruned on every receive.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import Connection, text

from tl_core.channels.notify.caps import as_time
from tl_core.webhooks.base import iso_z

_PRUNE = text("DELETE FROM ch_session WHERE expires_at <= :now")
_ROW = text("SELECT record_id, plan_json, expires_at FROM ch_session WHERE binding_id = :b")
_LAST_NOTICE = text(
    "SELECT record_id, created_at FROM ch_notice WHERE binding_id = :b AND record_id <> '' "
    "AND state IN ('sent', 'delivered') ORDER BY created_at DESC LIMIT 1"
)


@dataclass(frozen=True)
class Focus:
    """The record a bare reply is about; ``stale`` when the last one is older than the window."""

    record_id: str | None
    stale: bool = False


def prune(conn: Connection, now: datetime) -> None:
    conn.execute(_PRUNE, {"now": iso_z(now)})


def focus(conn: Connection, binding_id: str, now: datetime, hours: int) -> Focus:
    """The current focus of a binding, or the fact that the last one is too old to answer."""
    window = timedelta(hours=hours)
    candidates: list[tuple[datetime, str]] = []
    row = conn.execute(_ROW, {"b": binding_id}).first()
    if row is not None and row.record_id is not None and as_time(row.expires_at) > now:
        set_at = now if row.plan_json is not None else as_time(row.expires_at) - window
        candidates.append((set_at, str(row.record_id)))
    last = conn.execute(_LAST_NOTICE, {"b": binding_id}).first()
    if last is not None:
        candidates.append((as_time(last.created_at), str(last.record_id)))
    if not candidates:
        return Focus(None)
    when, record_id = max(candidates)
    return Focus(record_id) if now - when <= window else Focus(None, stale=True)


def set_focus(conn: Connection, binding_id: str, record_id: str, now: datetime, hours: int) -> None:
    """Make ``record_id`` the focus for ``hours`` (a plan row keeps its own expiry)."""
    expires = iso_z(now + timedelta(hours=hours))
    held = conn.execute(_ROW, {"b": binding_id}).first()
    if held is None:
        conn.execute(
            text("INSERT INTO ch_session (binding_id, record_id, expires_at) VALUES (:b, :r, :e)"),
            {"b": binding_id, "r": record_id, "e": expires},
        )
    elif held.plan_json is not None:
        conn.execute(
            text("UPDATE ch_session SET record_id = :r WHERE binding_id = :b"),
            {"b": binding_id, "r": record_id},
        )
    else:
        conn.execute(
            text("UPDATE ch_session SET record_id = :r, expires_at = :e WHERE binding_id = :b"),
            {"b": binding_id, "r": record_id, "e": expires},
        )
