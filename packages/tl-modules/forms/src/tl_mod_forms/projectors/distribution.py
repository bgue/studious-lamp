"""DistributionProjector: ``Issued`` inserts the row, ``Withdrawn`` sets the withdraw fields.

The audience is stored as the controller typed it (a JSON list of entries); no one it resolves to is
ever written (ADR-0080 decision 2).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Connection, text
from tl_core.ledger import Event, iso_utc

from tl_mod_forms.names import (
    DISTRIBUTION_EVENTS,
    DISTRIBUTION_ISSUED,
    DISTRIBUTION_TABLE,
    DISTRIBUTION_VIEW,
)
from tl_mod_forms.projectors._common import ddl_for, dump_json, require_row, touch_record

_INSERT = text(
    f"INSERT INTO {DISTRIBUTION_TABLE} (id, scope, form_code, version_policy, audience_json, "
    "cadence, due_time, surfaces_json, active_from, active_until, heading, issued_by, issued_at, "
    "last_seq) VALUES (:id, :scope, :form_code, :version_policy, :audience_json, :cadence, "
    ":due_time, :surfaces_json, :active_from, :active_until, :heading, :issued_by, :issued_at, "
    ":last_seq)"
)
_WITHDRAW = text(
    f"UPDATE {DISTRIBUTION_TABLE} SET withdrawn_at = :withdrawn_at, withdrawn_by = :withdrawn_by, "
    "last_seq = :last_seq WHERE id = :id"
)


class DistributionProjector:
    name = "forms_distribution"
    handles = DISTRIBUTION_EVENTS

    def ddl(self, dialect: str) -> list[str]:
        return ddl_for(DISTRIBUTION_TABLE, dialect) + ddl_for(DISTRIBUTION_VIEW, dialect)

    def apply(self, conn: Connection, event: Event) -> None:
        payload: dict[str, Any] = event.payload
        stamp = iso_utc(event.recorded_at)
        if event.event_type == DISTRIBUTION_ISSUED:
            conn.execute(
                _INSERT,
                {
                    "id": event.stream_id,
                    "scope": event.scope,
                    "form_code": payload["form_code"],
                    "version_policy": payload["version_policy"],
                    "audience_json": dump_json(payload["audience"]),
                    "cadence": payload["cadence"],
                    "due_time": payload.get("due_time"),
                    "surfaces_json": dump_json(payload["surfaces"]),
                    "active_from": payload["active_from"],
                    "active_until": payload.get("active_until"),
                    "heading": payload["heading"],
                    "issued_by": event.actor,
                    "issued_at": stamp,
                    "last_seq": event.seq,
                },
            )
        else:
            done = conn.execute(
                _WITHDRAW,
                {
                    "id": event.stream_id,
                    "withdrawn_at": stamp,
                    "withdrawn_by": event.actor,
                    "last_seq": event.seq,
                },
            )
            require_row(done.rowcount, DISTRIBUTION_TABLE, event)
        touch_record(conn, event)

    def reset(self, conn: Connection) -> None:
        conn.execute(text(f"DELETE FROM {DISTRIBUTION_TABLE}"))
