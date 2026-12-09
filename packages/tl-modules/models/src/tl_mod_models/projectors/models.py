"""The four projectors: each event inserts or updates one row of its record type's table."""

from __future__ import annotations

from typing import Any, ClassVar

from sqlalchemy import Connection, text
from tl_core.ledger import Event
from tl_schema.ddl_loader import statements

from tl_mod_models.names import (
    MODEL_REGISTERED,
    MODEL_RETIRED,
    MODEL_TABLE,
    REVISION_ADDED,
    REVISION_TABLE,
    SCOPE_ADDED,
    SCOPE_RETIRED,
    SCOPE_TABLE,
    VIEWPOINT_RECORDED,
    VIEWPOINT_TABLE,
)

_TOUCH = text(
    "UPDATE cur_core_record SET version = :version, last_seq = :last_seq, updated_at = :stamp "
    "WHERE id = :id"
)


def ddl_for(table: str, dialect: str) -> list[str]:
    """The generated CREATE statements of ``table`` and its view for ``dialect``."""
    if dialect not in ("sqlite", "postgres"):
        raise ValueError(f"unsupported dialect: {dialect}")
    return statements(table, dialect) + statements(table.replace("cur_", "v_", 1), dialect)


def _touch(conn: Connection, event: Event) -> None:
    from tl_core.ledger import iso_utc

    done = conn.execute(
        _TOUCH,
        {
            "id": event.stream_id,
            "version": event.stream_version,
            "last_seq": event.seq,
            "stamp": iso_utc(event.recorded_at),
        },
    )
    if done.rowcount == 0:
        raise LookupError(f"no cur_core_record row for stream {event.stream_id}")


class _Base:
    """Shared by the four: DDL, reset and the envelope touch; a subclass sets the table and
    applies its events."""

    name: ClassVar[str]
    handles: ClassVar[frozenset[str]]
    table: ClassVar[str]

    def ddl(self, dialect: str) -> list[str]:
        return ddl_for(self.table, dialect)

    def reset(self, conn: Connection) -> None:
        conn.execute(text(f"DELETE FROM {self.table}"))

    def _update(self, conn: Connection, event: Event, sets: str, params: dict[str, Any]) -> None:
        done = conn.execute(
            text(f"UPDATE {self.table} SET {sets}, last_seq = :last_seq WHERE id = :id"),
            {**params, "id": event.stream_id, "last_seq": event.seq},
        )
        if done.rowcount == 0:
            raise LookupError(f"no {self.table} row for stream {event.stream_id}")

    def _insert(self, conn: Connection, event: Event, row: dict[str, Any]) -> None:
        row = {"id": event.stream_id, "scope": event.scope, **row, "last_seq": event.seq}
        columns = ", ".join(row)
        values = ", ".join(f":{c}" for c in row)
        conn.execute(text(f"INSERT INTO {self.table} ({columns}) VALUES ({values})"), row)


class ModelProjector(_Base):
    name = "models_model"
    handles = frozenset({MODEL_REGISTERED, MODEL_RETIRED})
    table = MODEL_TABLE

    def apply(self, conn: Connection, event: Event) -> None:
        payload = event.payload
        if event.event_type == MODEL_REGISTERED:
            self._insert(
                conn,
                event,
                {
                    "storage": payload["storage"],
                    "document_id": payload.get("document_id"),
                    "lifecycle": "active",
                    "registered_by": event.actor,
                },
            )
        else:
            self._update(
                conn,
                event,
                "lifecycle = 'retired', retired_by = :by, retire_reason = :reason",
                {"by": event.actor, "reason": payload["reason"]},
            )
        _touch(conn, event)


class RevisionProjector(_Base):
    name = "models_model_revision"
    handles = frozenset({REVISION_ADDED})
    table = REVISION_TABLE

    def apply(self, conn: Connection, event: Event) -> None:
        payload = event.payload
        self._insert(
            conn,
            event,
            {
                "model_id": payload["model_id"],
                "seq": payload["seq"],
                "locator": payload["locator"],
                "note": payload.get("note"),
                "recorded_by": event.actor,
            },
        )
        _touch(conn, event)


class ScopeProjector(_Base):
    name = "models_scope"
    handles = frozenset({SCOPE_ADDED, SCOPE_RETIRED})
    table = SCOPE_TABLE

    def apply(self, conn: Connection, event: Event) -> None:
        payload = event.payload
        if event.event_type == SCOPE_ADDED:
            self._insert(
                conn,
                event,
                {
                    "model_id": payload["model_id"],
                    "storage": payload["storage"],
                    "document_id": payload.get("document_id"),
                    "locator": payload.get("locator"),
                    "link_id": payload.get("link_id"),
                    "lifecycle": "active",
                    "added_by": event.actor,
                },
            )
        else:
            self._update(
                conn,
                event,
                "lifecycle = 'retired', retired_by = :by, retire_reason = :reason",
                {"by": event.actor, "reason": payload["reason"]},
            )
        _touch(conn, event)


class ViewpointProjector(_Base):
    name = "models_viewpoint"
    handles = frozenset({VIEWPOINT_RECORDED})
    table = VIEWPOINT_TABLE

    def apply(self, conn: Connection, event: Event) -> None:
        payload = event.payload
        self._insert(
            conn,
            event,
            {
                "model_id": payload["model_id"],
                "revision_id": payload.get("revision_id"),
                "model_scope_id": payload.get("model_scope_id"),
                "scope_document_id": payload.get("scope_document_id"),
                "guid": payload.get("guid"),
                "fragment": payload.get("fragment"),
                "viewpoint": payload["viewpoint"],
                "created_by": event.actor,
            },
        )
        _touch(conn, event)
