"""What a record names as its subject, for the write guards of a traveler (ADR-0051 d5 to d7).

The hidden statement (``tl_core.confidentiality``) follows a record's subject twice. A record on a
traveler whose subject names a subject of its own would be three hops from the last one, so the
commands that would make such a record refuse it, after their readable check. The data decides: a
subject whose link column is empty is not long. These reads apply no class filter and answer only
ids; a caller asks about a record only after the actor's readable check.

Nothing here changes ``SUBJECT_LINKS`` or the hidden statement.
"""

from __future__ import annotations

from typing import Final

from sqlalchemy import Connection, text

from tl_core import confidentiality
from tl_core.modules import is_module_record_type

_TRAVELER: Final = "route.Traveler"
_TYPE_SQL = text("SELECT type FROM cur_core_record WHERE id = :id")


def link_rows() -> list[tuple[str, str, str, str]]:
    """The ``SUBJECT_LINKS`` rows of installed modules: ``(type, table, id column, subject
    column)``. Read at call time."""
    return [row for row in confidentiality.SUBJECT_LINKS if is_module_record_type(row[0])]


def _type_of(conn: Connection, record_id: str) -> str | None:
    found = conn.execute(_TYPE_SQL, {"id": record_id}).scalar_one_or_none()
    return None if found is None else str(found)


def named_subject(conn: Connection, record_id: str) -> str | None:
    """The existing record that ``record_id``'s link column names, or ``None``: its type has no
    row, the column is empty or it names no record."""
    kind = _type_of(conn, record_id)
    link = next((row for row in link_rows() if row[0] == kind), None)
    if link is None:
        return None
    _, table, id_column, column = link  # names from the constant ``SUBJECT_LINKS``, never input
    subject = conn.execute(
        text(f"SELECT {column} FROM {table} WHERE {id_column} = :id"), {"id": record_id}
    ).scalar_one_or_none()
    if subject is None or _type_of(conn, str(subject)) is None:
        return None
    return str(subject)


def is_long_traveler(conn: Connection, record_id: str) -> bool:
    """``record_id`` is a traveler whose subject names a subject."""
    if _type_of(conn, record_id) != _TRAVELER:
        return False
    subject = named_subject(conn, record_id)
    return subject is not None and named_subject(conn, subject) is not None
