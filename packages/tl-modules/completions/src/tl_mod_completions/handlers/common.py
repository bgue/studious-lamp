"""What the completions handlers share."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Connection, Row, text
from tl_core import confidentiality
from tl_core.kit.errors import MSG_UNKNOWN
from tl_core.services.errors import RecordNotFoundError

from tl_mod_completions.names import SYSTEM_TABLE

_SYSTEM_SQL = text(
    f"SELECT s.kind, r.scope, r.voided, r.key, r.version FROM {SYSTEM_TABLE} s "
    "JOIN cur_core_record r ON r.id = s.id WHERE s.id = :id"
)


def read_system(conn: Connection, scope: str, system_id: str) -> Row[Any]:
    """``(kind, scope, voided, key, version)`` of a system or subsystem of ``scope`` that the
    viewer may read; hidden, absent, voided, another project or type are one missing record."""
    if confidentiality.is_hidden(conn, system_id):
        raise RecordNotFoundError(MSG_UNKNOWN)
    row = conn.execute(_SYSTEM_SQL, {"id": system_id}).first()
    if row is None or row.scope != scope or bool(row.voided):
        raise RecordNotFoundError(MSG_UNKNOWN)
    return row
