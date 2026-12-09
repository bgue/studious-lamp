"""The pending-upload table (P2-VP2-S6): created with the rest of the schema, handles no event.

``pending_upload`` holds one row per upload a browser has sent and no record has yet claimed. It is
operational (no event produces it, a rebuild must not clear it), so it rides on a projector that
handles nothing: the pattern of ``IdempotencyTables``. No code here reads or writes a row.
"""

from __future__ import annotations

from sqlalchemy import Connection
from tl_schema.ddl_loader import statements

from tl_core.ledger import Event


class PendingUploadTables:
    """Creates ``pending_upload`` with the rest of the schema; handles no event, never reset."""

    name = "pending_upload_state"
    handles: frozenset[str] = frozenset()

    def ddl(self, dialect: str) -> list[str]:
        if dialect != "sqlite" and dialect != "postgres":
            raise ValueError(f"unsupported dialect: {dialect}")
        return list(statements("pending_upload", dialect))

    def apply(self, conn: Connection, event: Event) -> None:
        raise ValueError(f"{self.name} handles no events, got {event.event_type}")

    def reset(self, conn: Connection) -> None:
        """Deliberately empty: an upload is operational state, not derived from the ledger."""
