"""Ten wrong tries a day lock a binding's form replies (ADR-0037 d5; P2-SITEFORMS-S5).

The count is per binding and per UTC day, in ``ch_form_try`` (not in ``ch_session``: a session row
is pruned when its plan expires, and the count must outlive the plan). A right code adds no try and
does not reset the count; a new UTC day starts at zero. The lock ends at the next UTC day, or when
the person signs in again after the lock was set (a ``sign_in_ok`` row of ``auth_audit`` for the
binding's account, later than ``locked_at``). Counts and times only: no code, key or body.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Final

from sqlalchemy import Connection, text

from tl_core.channels.notify.caps import as_time
from tl_core.webhooks.base import iso_z

DAY_LIMIT: Final = 10

_ROW = text("SELECT try_day, try_count, locked_at FROM ch_form_try WHERE binding_id = :b")
_LIFT = "UPDATE ch_form_try SET try_count = 0, locked_at = NULL WHERE binding_id = :b"
_SIGN_IN = text(
    "SELECT a.at FROM auth_audit a JOIN cur_account c ON c.account_id = a.account_id "
    "WHERE a.event = 'sign_in_ok' AND c.username = :u ORDER BY a.at DESC LIMIT 1"
)


def day_of(now: datetime) -> str:
    return now.astimezone(UTC).date().isoformat()


def count_wrong(conn: Connection, binding_id: str, now: datetime) -> int:
    """One wrong try for the binding today: the count so far (the tenth sets the lock)."""
    today = day_of(now)
    row = conn.execute(_ROW, {"b": binding_id}).first()
    if row is None:
        count = 1
        conn.execute(
            text(
                "INSERT INTO ch_form_try (binding_id, try_day, try_count, locked_at) "
                "VALUES (:b, :d, 1, NULL)"
            ),
            {"b": binding_id, "d": today},
        )
    else:
        count = int(row.try_count) + 1 if str(row.try_day) == today else 1
        conn.execute(
            text(
                "UPDATE ch_form_try SET try_day = :d, try_count = :c, locked_at = :l "
                "WHERE binding_id = :b"
            ),
            {
                "b": binding_id,
                "d": today,
                "c": count,
                "l": row.locked_at if str(row.try_day) == today and row.locked_at else None,
            },
        )
    if count == DAY_LIMIT:
        conn.execute(
            text("UPDATE ch_form_try SET locked_at = :l WHERE binding_id = :b"),
            {"b": binding_id, "l": iso_z(now)},
        )
    return count


def locked(conn: Connection, binding_id: str, account: str, now: datetime) -> bool:
    """Whether form replies of the binding are paused now. A sign-in after the lock lifts it (the
    count starts again)."""
    row = conn.execute(_ROW, {"b": binding_id}).first()
    if row is None or str(row.try_day) != day_of(now) or int(row.try_count) < DAY_LIMIT:
        return False
    if row.locked_at is not None:
        name = account.partition(":")[2]
        seen = conn.execute(_SIGN_IN, {"u": name}).first()
        if seen is not None and as_time(seen.at) > as_time(row.locked_at):
            conn.execute(
                text(_LIFT),
                {"b": binding_id},
            )
            return False
    return True
