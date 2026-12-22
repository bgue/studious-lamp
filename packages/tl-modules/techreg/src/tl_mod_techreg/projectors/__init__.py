"""ItemProjector: ``Item.Created`` and the item events after it.

``Record.Created`` makes the envelope row (``RecordProjector``); ``Item.Created`` follows in the
same append and makes this module's row. The workflow status (Active, Superseded, Void) is the
envelope ``status``, moved by the workflow; the events here move the module's own columns.

The class is written from the events of the item's own stream only: ``Item.Created`` sets it (the
parent's class when the item was made), each ``Item.ClassSet`` replaces it. A rebuild therefore
recomputes every class from the ledger and reads no other row. The module keeps no total derived
from children.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Connection, text
from tl_core.ledger import Event, iso_utc
from tl_schema.ddl_loader import statements

from tl_mod_techreg.classes import normal
from tl_mod_techreg.names import (
    ITEM_CLASS_SET,
    ITEM_CREATED,
    ITEM_EVENTS,
    ITEM_RECONFIG_FLAGGED,
    ITEM_REVISED,
    ITEM_SAMPLE_SELECTED,
    ITEM_SUPERSEDED,
    ITEM_TABLE,
    ITEM_VIEW,
    ITEM_VOIDED,
    SAMPLE_TABLE,
)

_TOUCH_SQL = text(
    "UPDATE cur_core_record SET version = :version, last_seq = :last_seq, updated_at = :stamp "
    "WHERE id = :id"
)
_INSERT = text(
    f"INSERT INTO {ITEM_TABLE} (id, scope, item_type, pack, item_key, local_no, parent_id, tag_id, "
    "revision, source_ref, credit_qty, credit_unit, class, key_status, pattern_code, origin, "
    "reconfig_due, last_seq) VALUES (:id, :scope, :item_type, :pack, :key, :local_no, :parent_id, "
    ":tag_id, :revision, :source_ref, :credit_qty, :credit_unit, :class, :key_status, "
    ":pattern_code, :origin, :reconfig_due, :last_seq)"
)
_BUMP = text(f"UPDATE {ITEM_TABLE} SET last_seq = :last_seq WHERE id = :id")
_SET_CLASS = text(f"UPDATE {ITEM_TABLE} SET class = :class WHERE id = :id")
_SUPERSEDED = text(f"UPDATE {ITEM_TABLE} SET superseded_by = :by WHERE id = :id")
_FLAGGED = text(f"UPDATE {ITEM_TABLE} SET reconfig_due = :due WHERE id = :id")
_SAMPLE_DELETE = text(f"DELETE FROM {SAMPLE_TABLE} WHERE item_id = :item AND exam = :exam")
_SAMPLE_INSERT = text(
    f"INSERT INTO {SAMPLE_TABLE} (item_id, exam, lot, reason, selected_by_event) "
    "VALUES (:item, :exam, :lot, :reason, :event)"
)
#: The columns ``Item.Revised`` may change, by field name (the revision label and the source have
#: their own payload fields). ``parent_id`` is never one of them.
REVISABLE: dict[str, str] = {
    "local_no": "local_no",
    "tag_id": "tag_id",
    "credit_qty": "credit_qty",
    "credit_unit": "credit_unit",
    "key_status": "key_status",
    "pattern_code": "pattern_code",
}


def ddl_for(table: str, dialect: str) -> list[str]:
    """The generated CREATE statements of ``table`` for ``dialect`` (``ValueError`` otherwise)."""
    if dialect == "sqlite" or dialect == "postgres":
        return statements(table, dialect)
    raise ValueError(f"unsupported dialect: {dialect}")


def touch_record(conn: Connection, event: Event) -> None:
    """Move the envelope row of the event's stream to the event's version."""
    params: dict[str, Any] = {
        "id": event.stream_id,
        "version": event.stream_version,
        "last_seq": event.seq,
        "stamp": iso_utc(event.recorded_at),
    }
    if conn.execute(_TOUCH_SQL, params).rowcount == 0:
        raise LookupError(f"no cur_core_record row for stream {event.stream_id}")


class ItemProjector:
    name = "techreg_item"
    handles = ITEM_EVENTS

    def ddl(self, dialect: str) -> list[str]:
        return (
            ddl_for(ITEM_TABLE, dialect)
            + ddl_for(SAMPLE_TABLE, dialect)
            + ddl_for(ITEM_VIEW, dialect)
        )

    def apply(self, conn: Connection, event: Event) -> None:
        payload: dict[str, Any] = event.payload
        kind = event.event_type
        if kind == ITEM_CREATED:
            self._created(conn, event, payload)
        else:
            self._later(conn, event, payload)
            if conn.execute(_BUMP, {"id": event.stream_id, "last_seq": event.seq}).rowcount == 0:
                raise LookupError(f"no {ITEM_TABLE} row for stream {event.stream_id}")
        touch_record(conn, event)

    @staticmethod
    def _created(conn: Connection, event: Event, payload: dict[str, Any]) -> None:
        conn.execute(
            _INSERT,
            {
                "id": event.stream_id,
                "scope": event.scope,
                "item_type": payload["item_type"],
                "pack": payload["pack"],
                "key": payload["key"],
                "local_no": payload.get("local_no"),
                "parent_id": payload.get("parent_id"),
                "tag_id": payload.get("tag_id"),
                "revision": payload.get("revision"),
                "source_ref": payload.get("source_ref"),
                "credit_qty": payload.get("credit_qty"),
                "credit_unit": payload.get("credit_unit"),
                "class": normal(payload.get("class")),
                "key_status": payload.get("key_status") or "ok",
                "pattern_code": payload.get("pattern_code"),
                "origin": payload["origin"],
                "reconfig_due": False,
                "last_seq": event.seq,
            },
        )

    @staticmethod
    def _later(conn: Connection, event: Event, payload: dict[str, Any]) -> None:
        kind = event.event_type
        item = event.stream_id
        if kind == ITEM_CLASS_SET:
            conn.execute(_SET_CLASS, {"id": item, "class": normal(payload["class"])})
        elif kind == ITEM_REVISED:
            changes: dict[str, Any] = dict(payload["changes"])
            sets = {"revision": payload["revision"], "source_ref": payload.get("source_ref")}
            for field, column in REVISABLE.items():
                if field in changes:
                    sets[column] = list(changes[field])[1]
            columns = ", ".join(f"{name} = :{name}" for name in sets)
            conn.execute(
                text(f"UPDATE {ITEM_TABLE} SET {columns} WHERE id = :id"), {**sets, "id": item}
            )
        elif kind == ITEM_SUPERSEDED:
            conn.execute(_SUPERSEDED, {"id": item, "by": payload["by_item_id"]})
        elif kind == ITEM_VOIDED:
            pass  # the status is the workflow's; the row keeps its columns
        elif kind == ITEM_SAMPLE_SELECTED:
            key = {"item": item, "exam": payload["exam"]}
            conn.execute(_SAMPLE_DELETE, key)
            conn.execute(
                _SAMPLE_INSERT,
                {
                    **key,
                    "lot": payload.get("lot"),
                    "reason": payload["reason"],
                    "event": event.event_id,
                },
            )
        elif kind == ITEM_RECONFIG_FLAGGED:
            conn.execute(_FLAGGED, {"id": item, "due": True})
        else:
            raise ValueError(f"ItemProjector cannot apply event type: {kind}")

    def reset(self, conn: Connection) -> None:
        conn.execute(text(f"DELETE FROM {SAMPLE_TABLE}"))
        conn.execute(text(f"DELETE FROM {ITEM_TABLE}"))


__all__ = ["REVISABLE", "ItemProjector", "ddl_for", "touch_record"]
