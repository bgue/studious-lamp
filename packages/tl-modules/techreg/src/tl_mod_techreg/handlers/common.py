"""Helpers the register handlers share: the project check, the viewer-filtered reads of other items.

Every id a command is given goes through ``confidentiality.is_hidden`` first (ADR-0016): an item the
viewer may not read, one in another project, one that is not Active and one that does not exist all
answer with the same text.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.services.commands import Command
from tl_core.services.errors import InvalidScopeError, RecordNotFoundError
from tl_core.util import new_ulid

from tl_mod_techreg.errors import MSG_SCOPE
from tl_mod_techreg.names import ACTIVE, FEED_NONE, ITEM_TABLE

_ITEM_SQL = text(
    f"SELECT t.id, t.scope, t.item_type, t.item_key, r.voided, r.status "
    f"FROM {ITEM_TABLE} t JOIN cur_core_record r ON r.id = t.id WHERE t.id = :id"
)
_KEY_SQL = text("SELECT 1 FROM cur_core_record WHERE scope = :scope AND key = :key")
_BY_KEY_SQL = text("SELECT id, type, voided FROM cur_core_record WHERE scope = :scope AND key = :key")


@dataclass(frozen=True)
class ItemRef:
    id: str
    item_type: str
    key: str


def require_project(cmd: Command) -> None:
    if not cmd.scope.startswith("project:"):
        raise InvalidScopeError(MSG_SCOPE)


def correlated[C: Command](cmd: C) -> C:
    """``cmd`` with a correlation id, so every event of the command carries the same one."""
    if cmd.correlation_id is not None:
        return cmd
    return cmd.model_copy(update={"correlation_id": new_ulid()})


def silent(payload: dict[str, object]) -> dict[str, object]:
    """``payload`` with the feed policy of the events that make no card."""
    return {**payload, "feed_policy": FEED_NONE}


def key_taken(conn: Connection, scope: str, key: str) -> bool:
    """Whether any record of the project holds ``key``: hidden or not, voided or not, of any type."""
    return conn.execute(_KEY_SQL, {"scope": scope, "key": key}).first() is not None


def load_active_item(conn: Connection, scope: str, item_id: str, message: str) -> ItemRef:
    """The Active item in ``scope`` read as the current viewer. A hidden, absent, voided, other
    project's, superseded or void item raises ``RecordNotFoundError(message)``: one text."""
    if confidentiality.is_hidden(conn, item_id):
        raise RecordNotFoundError(message)
    row = conn.execute(_ITEM_SQL, {"id": item_id}).first()
    if (
        row is None
        or row.scope != scope
        or bool(row.voided)
        or (row.status or ACTIVE) != ACTIVE
    ):
        raise RecordNotFoundError(message)
    return ItemRef(id=str(row.id), item_type=str(row.item_type), key=str(row.item_key))


def load_by_key(conn: Connection, scope: str, key: str, record_type: str, message: str) -> str:
    """The id of the live record of ``record_type`` that holds ``key`` in ``scope`` and the viewer
    may read; otherwise ``RecordNotFoundError(message)`` (absent, hidden, voided, other type)."""
    row = conn.execute(_BY_KEY_SQL, {"scope": scope, "key": key}).first()
    if row is None or row.type != record_type or bool(row.voided):
        raise RecordNotFoundError(message)
    if confidentiality.is_hidden(conn, str(row.id)):
        raise RecordNotFoundError(message)
    return str(row.id)
