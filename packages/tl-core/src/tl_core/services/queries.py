"""Read queries over the current-state record table (brief 5.4, 6.2).

Both functions return plain envelope dictionaries. Clients (CLI now; TUI and API later) call these
instead of writing SQL. All values are bound parameters; the SQL text is fixed.
"""

from __future__ import annotations

import json
from typing import Any, Literal

from sqlalchemy import text
from sqlalchemy.engine import RowMapping

from tl_core import confidentiality
from tl_core.intent import redact_for_viewer
from tl_core.ledger import Event
from tl_core.unlisted import not_unlisted
from tl_core.uow import UnitOfWork

_SELECT = (
    "SELECT id, key, type, scope, title, description, status, psets_json, voided, "
    "version, last_seq, effective_schema_hash, conformance, created_at, updated_at "
    "FROM cur_core_record"
)

_GET_SQL = " WHERE scope = :scope AND key = :key"
_GET_BY_ID_SQL = " WHERE id = :id"


def _one(uow: UnitOfWork, where: str, params: dict[str, Any]) -> dict[str, Any] | None:
    """The one record ``where`` names, or ``None`` when there is none or the viewer may not read it
    (ADR-0016: hidden answers as missing).

    The row is found by its key first and the viewer's right to it checked for that one record, so
    the cost does not grow with the number of confidential records in the ledger (the filter as a
    ``NOT IN`` over every hidden record read them all on every call).
    """
    conn = uow.conn()
    row = conn.execute(text(f"{_SELECT}{where}"), params).mappings().first()
    if row is None or confidentiality.is_hidden(conn, str(row["id"])):
        return None
    return _envelope(row)


def _envelope(row: RowMapping) -> dict[str, Any]:
    psets: dict[str, Any] = json.loads(row["psets_json"])
    return {
        "id": row["id"],
        "key": row["key"],
        "type": row["type"],
        "scope": row["scope"],
        "title": row["title"],
        "description": row["description"],
        "status": row["status"],
        "psets": psets,
        "voided": bool(row["voided"]),
        "version": row["version"],
        "last_seq": row["last_seq"],
        "effective_schema_hash": row["effective_schema_hash"],
        "conformance": row["conformance"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def envelope_from_row(row: RowMapping) -> dict[str, Any]:
    """The envelope dictionary for one ``cur_core_record`` row (all envelope columns selected)."""
    return _envelope(row)


def get_record(uow: UnitOfWork, scope: str, key: str) -> dict[str, Any] | None:
    """The record with this ``(scope, key)``, voided or not; ``None`` when no row matches."""
    return _one(uow, _GET_SQL, {"scope": scope, "key": key})


def get_record_by_id(uow: UnitOfWork, record_id: str) -> dict[str, Any] | None:
    """The record with this ``id`` (its stream id), voided or not; ``None`` when no row matches."""
    return _one(uow, _GET_BY_ID_SQL, {"id": record_id})


def record_history(uow: UnitOfWork, record_id: str) -> list[Event]:
    """Every event of a stream in version order; empty when the stream is unknown or the viewer
    may not read it (ADR-0016)."""
    if confidentiality.is_hidden(uow.conn(), record_id):
        return []
    # the id may also be a file, a link or a feed item: the events of those about a hidden record
    # are hidden too (the walking test of the routes found this)
    shown = confidentiality.filter_events(uow.conn(), uow.ledger.read_stream(record_id))
    return redact_for_viewer(uow.conn(), shown)  # intent and payload references (ADR-0025 d5)


SORTABLE_COLUMNS = frozenset(
    {"key", "title", "status", "type", "created_at", "updated_at", "version"}
)
# '' sorts last like NULL, for text columns. The others are NOT NULL (and the timestamps are
# TIMESTAMPTZ on Postgres, which cannot be compared with '': invalid input syntax), so they get no
# such term; without it an index on the column can serve the ORDER BY (P0-I8 D13).
_NEVER_EMPTY = frozenset({"version", "created_at", "updated_at"})
_MAX_LIMIT = 2**63 - 1  # portable "no limit" so OFFSET can be used on its own


def list_records(
    uow: UnitOfWork,
    scope: str,
    *,
    status: str | None = None,
    include_voided: bool = False,
    record_type: str | None = None,
    limit: int | None = None,
    offset: int = 0,
    order_by: list[tuple[str, Literal["asc", "desc"]]] | None = None,
) -> list[dict[str, Any]]:
    """Records of ``scope``, ordered by ``order_by`` or else by ``created_at, id``.

    Voided rows are left out unless ``include_voided`` is true. ``status`` and ``record_type``,
    when given, filter on equality. ``limit`` and ``offset`` page the ordered result; ``limit``
    ``None`` means no limit. ``order_by`` lists ``(column, direction)`` pairs over
    ``SORTABLE_COLUMNS``; empty values (NULL, or '' for text columns) sort last in both
    directions and ``id`` always breaks ties.
    Raises ``ValueError`` for an unknown column or a negative ``limit`` or ``offset``.
    """
    if limit is not None and limit < 0:
        raise ValueError(f"limit must not be negative, got {limit}")
    if offset < 0:
        raise ValueError(f"offset must not be negative, got {offset}")
    clauses: list[str] = ["scope = :scope"]
    params: dict[str, Any] = {"scope": scope}
    unlisted, unlisted_params = not_unlisted("type")  # a channel binding is never listed (F3)
    clauses.append(unlisted)
    params.update(unlisted_params)
    first_page = limit is not None and offset == 0  # its hidden rows are looked up, not listed
    if not first_page:
        visible, visible_params = confidentiality.not_hidden("id")
        clauses.append(visible)
        params.update(visible_params)
    if status is not None:
        clauses.append("status = :status")
        params["status"] = status
    if record_type is not None:
        clauses.append("type = :type")
        params["type"] = record_type
    if not include_voided:
        clauses.append("voided = :voided")
        params["voided"] = False
    terms: list[str] = []
    for column, direction in order_by or []:
        if column not in SORTABLE_COLUMNS:
            raise ValueError(f"cannot order by {column!r}; allowed: {sorted(SORTABLE_COLUMNS)}")
        if direction not in ("asc", "desc"):
            raise ValueError(f"direction must be 'asc' or 'desc', got {direction!r}")
        if column in _NEVER_EMPTY:
            terms.append(f"{column} {direction.upper()}")
            continue
        empty = f"{column} IS NULL OR {column} = ''"
        terms.append(f"({empty}), {column} {direction.upper()}")
    order = ", ".join([*terms, "id"]) if terms else "created_at, id"
    if first_page and limit is not None:
        # the first ``limit`` readable rows: the page is read, then its hidden rows are dropped
        # and, if some were, more are read (``confidentiality.visible_rows``); the ordering ends in
        # ``id``, so two reads of it agree
        sql_text = f"{_SELECT} WHERE {' AND '.join(clauses)} ORDER BY {order}"
        found = confidentiality.visible_rows(uow.conn(), sql_text, params, limit=limit)
        return [_envelope(row._mapping) for row in found]
    paging = ""
    if limit is not None or offset:
        paging = " LIMIT :limit OFFSET :offset"
        params["limit"] = _MAX_LIMIT if limit is None else limit
        params["offset"] = offset
    sql = text(f"{_SELECT} WHERE {' AND '.join(clauses)} ORDER BY {order}{paging}")
    rows = uow.conn().execute(sql, params).mappings().all()
    return [_envelope(row) for row in rows]
