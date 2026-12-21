"""The depth check (ADR-0080 decision 2; design section 7; Sec-11, F14).

The hidden statement (``tl_core.confidentiality``) follows a record's subject ``GOVERNED_HOPS``
(two) times and lets the record reached on the last hop govern. A form about a record whose own
subject has a subject of its own (a gas test, whose permit is about a work item; an assignment,
whose traveler is about a scope item; an intake item, whose code is about a record) would be
governed by the middle record, and the reader of the last one never asked. So ``SaveFormDraft``
and ``SubmitForm`` refuse such a subject, after the readable check, with one fixed text
(``MSG_NOT_A_SUBJECT``).

This reads ``SUBJECT_LINKS`` and changes nothing in it, nor ``ALSO_SUBJECT_LINKS``,
``OWN_CLASS_TYPES`` or the hidden statement. The walk follows the data, so it refuses a subject only
when its chain really is that deep: a permit with no work item, an isolation with no point and an
assignment with no traveler are their own roots and are not refused.
"""

from __future__ import annotations

from typing import Final

from sqlalchemy import Connection, text
from tl_core.confidentiality import SUBJECT_LINKS
from tl_core.modules import is_module_record_type
from tl_core.services.commands import Command
from tl_core.uow import UnitOfWork

from tl_mod_forms.errors import MSG_NOT_A_SUBJECT, FormRuleError

#: The hops the hidden statement follows (``confidentiality._HOPS``; a test keeps them equal), the
#: first being from the submission to its subject.
GOVERNED_HOPS: Final = 2
_WALK_LIMIT: Final = GOVERNED_HOPS + 2
_TYPE_SQL = text("SELECT type FROM cur_core_record WHERE id = :id")


def _links() -> dict[str, tuple[str, str, str]]:
    """Record type -> ``(table, id column, subject column)`` of the installed modules' rows."""
    return {
        record_type: (table, id_column, column)
        for record_type, table, id_column, column in SUBJECT_LINKS
        if is_module_record_type(record_type)
    }


def subject_hops(record_type: str) -> int | None:
    """How many hops a record of ``record_type`` takes to its subject at least: ``1`` when
    ``SUBJECT_LINKS`` has a row for the type, ``None`` when it has none (such a record is its own
    root). Whether the subject has one of its own is data: ``chain_hops``."""
    return 1 if record_type in _links() else None


def _subject_of(
    conn: Connection, record_id: str, links: dict[str, tuple[str, str, str]]
) -> str | None:
    """The record ``record_id`` is about, or ``None`` when its type has no row, the column is empty
    or names no record (such a record is its own subject)."""
    found = conn.execute(_TYPE_SQL, {"id": record_id}).scalar_one_or_none()
    link = None if found is None else links.get(str(found))
    if link is None:
        return None
    table, id_column, column = link  # names from the constant ``SUBJECT_LINKS``, never input
    subject = conn.execute(
        text(f"SELECT {column} FROM {table} WHERE {id_column} = :id"), {"id": record_id}
    ).scalar_one_or_none()
    if subject is None:
        return None
    exists = conn.execute(_TYPE_SQL, {"id": str(subject)}).scalar_one_or_none()
    return None if exists is None else str(subject)


def chain_hops(conn: Connection, record_id: str) -> int:
    """The hops from ``record_id`` to the last record of its subject chain (``0`` for a root),
    counted to ``GOVERNED_HOPS + 2`` and no further."""
    links = _links()
    hops = 0
    current = record_id
    while hops < _WALK_LIMIT:
        nxt = _subject_of(conn, current, links)
        if nxt is None:
            break
        hops += 1
        current = nxt
    return hops


def require_subject_depth(uow: UnitOfWork, cmd: Command, subject_id: str | None) -> None:
    """Refuse (``FormRuleError``, ``MSG_NOT_A_SUBJECT``) a subject whose chain makes the form need
    more than ``GOVERNED_HOPS`` hops (the first is form to subject). Call after ``require_subject``:
    an unreadable or absent subject has been answered ``MSG_UNKNOWN`` by then."""
    if subject_id is None:
        return
    if 1 + chain_hops(uow.conn(), subject_id) > GOVERNED_HOPS:
        raise FormRuleError(MSG_NOT_A_SUBJECT)
