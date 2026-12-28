"""What a record names as its subject, and the one depth rule of the write guards.

The hidden statement (``tl_core.confidentiality``) follows a record's subject twice, in the
stored copy of the modules' columns (``cur_core_subject``); these reads ask the columns. A record
further than that from the last one it names would be governed by a record in the middle, which
may have no class. So every command that writes a link first asks how deep its target already is
(``chain_depth``) and refuses one that leaves no room (``require_depth``). The rule of a traveler
whose subject names a subject (ADR-0051 d5 to d7, ``is_long_traveler``) has its own guards and
texts. The data decides: a subject whose link column is empty names nothing, and a chain with no
record that a confidential source classes (an IWP, a CWP, a tag at its end) has nothing to hide.
The class value of a record does not matter, its type does.

These reads apply no class filter and answer only ids and counts; a caller asks about a record
only after the actor's readable check. Nothing here changes a subject link or the hidden
statement.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Final

from sqlalchemy import Connection, text

from tl_core import confidentiality
from tl_core.modules import confidential_sources, is_module_record_type

_TRAVELER: Final = "route.Traveler"
_ISSUE: Final = "quality.Issue"
_CONSTRAINT: Final = "core.Constraint"
#: The statement reads a constraint's subject only of the record under test, never after a hop.
_CONSTRAINT_LINK: Final = (_CONSTRAINT, "cur_core_constraint", "id", "subject_id")
_TYPE_SQL = text("SELECT type FROM cur_core_record WHERE id = :id")
#: ``chain_depth`` counts no further; also the answer for a chain the statement does not follow.
MAX_DEPTH: Final = 4
#: The room of a writer (``require_depth``): the statement's two hops, less one for each kind of
#: record that hangs on the new one. ``ROOM_UNDER``: something hangs on it (a gas test on a
#: permit, an item on an intake code). ``ROOM_LEAF``: nothing hangs deeper without its own check.
ROOM_UNDER: Final = 0
ROOM_LEAF: Final = 1
#: A constraint is not a kind that hangs: it has the statement's two hops from its subject.
ROOM_CONSTRAINT: Final = 2
#: Types whose link a command can change after creation, and the least depth each counts as: the
#: link set to the deepest target its command takes. A draft or a returned submission takes a new
#: subject, which may itself name a record.
_CHANGEABLE: Final = {"forms.Submission": 1 + ROOM_LEAF}


def link_rows() -> list[tuple[str, str, str, str]]:
    """The subject links of installed modules (``confidentiality.subject_links``) as ``(type,
    table, id column, subject column)``. Read at call time."""
    return [
        (link.record_type, link.table, link.id_column, link.column)
        for link in confidentiality.subject_links()
        if is_module_record_type(link.record_type)
    ]


def _type_of(conn: Connection, record_id: str) -> str | None:
    found = conn.execute(_TYPE_SQL, {"id": record_id}).scalar_one_or_none()
    return None if found is None else str(found)


def _column_of(conn: Connection, table: str, id_column: str, column: str, record_id: str) -> object:
    # names from the subject links and ``ALSO_SUBJECT_LINKS`` (declared, checked), never input
    return conn.execute(
        text(f"SELECT {column} FROM {table} WHERE {id_column} = :id"), {"id": record_id}
    ).scalar_one_or_none()


def named_subject(conn: Connection, record_id: str) -> str | None:
    """The existing record that ``record_id``'s link column names, or ``None``: its type has no
    link, the column is empty or it names no record. A constraint names its subject."""
    kind = _type_of(conn, record_id)
    link = next((row for row in [*link_rows(), _CONSTRAINT_LINK] if row[0] == kind), None)
    if link is None:
        return None
    _, table, id_column, column = link
    subject = _column_of(conn, table, id_column, column, record_id)
    if subject is None or _type_of(conn, str(subject)) is None:
        return None
    return str(subject)


def is_long_traveler(conn: Connection, record_id: str) -> bool:
    """``record_id`` is a traveler whose subject names a subject."""
    if _type_of(conn, record_id) != _TRAVELER:
        return False
    subject = named_subject(conn, record_id)
    return subject is not None and named_subject(conn, subject) is not None


def is_issue_traveler(conn: Connection, record_id: str) -> bool:
    """``record_id`` is a traveler whose subject is an issue, whatever the issue itself names: it
    takes no assignment and no scan code (ADR-0051 d6)."""
    if _type_of(conn, record_id) != _TRAVELER:
        return False
    subject = named_subject(conn, record_id)
    return subject is not None and _type_of(conn, subject) == _ISSUE


def _has_second_subject(conn: Connection, record_id: str, kind: str | None) -> bool:
    """An ``ALSO_SUBJECT_LINKS`` column of the record is set (the statement reads it only of the
    record under test)."""
    return any(
        record_type == kind
        and is_module_record_type(record_type)
        and _column_of(conn, table, id_column, column, record_id) is not None
        for record_type, table, id_column, column, _ in confidentiality.ALSO_SUBJECT_LINKS
    )


def _classed_types() -> frozenset[str]:
    """The record types a confidential source classes, roots and children. Read at call time."""
    types: set[str] = set()
    for source in confidential_sources():
        types |= source.record_types
        for child in source.children:
            types |= child.record_types
    return frozenset(types)


def chain_depth(conn: Connection, record_id: str) -> int:
    """The hops from ``record_id`` to the last record its subject chain names, ``MAX_DEPTH`` at
    most. ``0``: it names nothing, or it is a traveler that is not long (its class is copied, it is
    a source of its own; ADR-0040 d27), or no record of its chain is of a type a confidential
    source classes (nothing can hide what hangs on it). ``MAX_DEPTH``: the chain passes a
    constraint, or a record with a second subject, which the statement does not follow after a hop.
    A submission counts at least as deep as a later change of its subject could make it."""
    classed_types = _classed_types()
    depth, least, current, classed = 0, 0, record_id, False
    while depth < MAX_DEPTH:
        kind = _type_of(conn, current)
        classed = classed or kind in classed_types
        if kind == _CONSTRAINT or _has_second_subject(conn, current, kind):
            return MAX_DEPTH
        if kind == _TRAVELER and not is_long_traveler(conn, current):
            break
        if kind in _CHANGEABLE:
            least = max(least, depth + _CHANGEABLE[kind])
        subject = named_subject(conn, current)
        if subject is None:
            break
        depth, current = depth + 1, subject
    # a chain cut off by the count limit is not known to its end
    if depth < MAX_DEPTH and not classed:
        return 0
    return min(max(depth, least), MAX_DEPTH)


def require_depth(
    conn: Connection, target_id: str, *, room: int, refuse: Callable[[], Exception]
) -> None:
    """Raise ``refuse()`` when the target's own chain is longer than ``room``. Call it after the
    readable check of the target, and before anything is written."""
    if chain_depth(conn, target_id) > room:
        raise refuse()
