"""CertificationProjector: ``Certification.Made`` into ``cur_schedule_certification``.

The event inserts the row and nothing else touches it: a certification is never updated. The
certifier is the event's actor and the time is its effective time (equal to the recorded time
unless a test or a simulation sets ``effective_time``). A second event for a
``(schedule_id, number)`` already held is refused by the unique index, never written over.
Deterministic: the row depends only on the events of the stream. Register it after
``RecordProjector``.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Connection, text
from tl_core.ledger import Event, iso_utc

from tl_mod_schedule.names import (
    CERTIFICATION_MADE,
    CERTIFICATION_TABLE,
    CERTIFICATION_VIEW,
    SCHEDULE_TABLE,
)
from tl_mod_schedule.projectors._common import ddl_for, touch_record

_INSERT_SQL = text(
    f"INSERT INTO {CERTIFICATION_TABLE} (id, scope, schedule_id, schedule_code, number, "
    "snapshot_id, snapshot_number, kind, note, certified_by, certified_at, data_date, "
    "source_sha256, typed_sha256, last_seq) VALUES (:id, :scope, :schedule_id, :schedule_code, "
    ":number, :snapshot_id, :snapshot_number, :kind, :note, :certified_by, :certified_at, "
    ":data_date, :source_sha256, :typed_sha256, :last_seq)"
)
_CODE_SQL = text(f"SELECT code FROM {SCHEDULE_TABLE} WHERE id = :id")


class CertificationProjector:
    name = "schedule_certification"
    handles = frozenset({CERTIFICATION_MADE})

    def ddl(self, dialect: str) -> list[str]:
        return ddl_for(CERTIFICATION_TABLE, dialect) + ddl_for(CERTIFICATION_VIEW, dialect)

    def apply(self, conn: Connection, event: Event) -> None:
        if event.event_type != CERTIFICATION_MADE:
            raise ValueError(f"CertificationProjector cannot apply event type: {event.event_type}")
        payload: dict[str, Any] = event.payload
        # The code is copied from the schedule so the event need not carry it and a register
        # needs no join; the schedule's row exists before any certification of it.
        code = conn.execute(_CODE_SQL, {"id": payload["schedule_id"]}).scalar_one_or_none()
        if code is None:
            raise LookupError(f"no {SCHEDULE_TABLE} row for schedule {payload['schedule_id']}")
        conn.execute(
            _INSERT_SQL,
            {
                "id": event.stream_id,
                "scope": event.scope,
                "schedule_id": payload["schedule_id"],
                "schedule_code": str(code),
                "number": int(payload["number"]),
                "snapshot_id": payload["snapshot_id"],
                "snapshot_number": int(payload["snapshot_number"]),
                "kind": payload["kind"],
                "note": payload.get("note"),
                "certified_by": event.actor,
                "certified_at": iso_utc(event.effective_at),
                "data_date": payload.get("data_date"),
                "source_sha256": payload.get("source_sha256"),
                "typed_sha256": payload.get("typed_sha256"),
                "last_seq": event.seq,
            },
        )
        touch_record(conn, event)

    def reset(self, conn: Connection) -> None:
        conn.execute(text(f"DELETE FROM {CERTIFICATION_TABLE}"))
