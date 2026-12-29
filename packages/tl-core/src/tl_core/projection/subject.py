"""``cur_core_subject``: the record each record is about, one table for every module (ADR-0041).

``Record.Created`` makes the row, with no subject, of a record whose type names none. A record of a
type that names one (``_links``) gets its row when its module's own row exists; a type whose link
is ``late`` is the exception. A record of a type that is not core, not a registered extension type
and not of an installed module gets no row at all: a rebuild without a module would else store "no
subject" for its records. After an event of a declaring module, the column is copied again for the
event's record and for every record its payload names, since a projector may write the row of
another record than the stream's (``Scaffold.Inspected`` makes the inspection's row). Registered
after the module projectors, so it reads what they wrote for the same event, in the same
transaction.

``subject_drift`` compares the table with the modules' columns.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import Connection, bindparam, text
from tl_schema.ddl_loader import statements

from tl_core.confidentiality import core_subject_links, payload_record_ids
from tl_core.ledger import Event
from tl_core.modules import ModuleSpec, SubjectLink, load_modules
from tl_core.projection.registry import handles_all

TABLE = "cur_core_subject"
_CHUNK = 500

_INSERT_NEW = text(
    f"INSERT INTO {TABLE} (id, subject_id) VALUES (:id, NULL) ON CONFLICT (id) DO NOTHING"
)
_STORE = text(
    f"INSERT INTO {TABLE} (id, subject_id) VALUES (:id, :subject) "
    "ON CONFLICT (id) DO UPDATE SET subject_id = excluded.subject_id"
)
_TYPES = text("SELECT id, type FROM cur_core_record WHERE id IN :ids").bindparams(
    bindparam("ids", expanding=True)
)
#: The extension types that count as registered, for the projector and the check alike. A package
#: that was only ever quarantined registers nothing: it may have an absent module's type name.
_REGISTERED_TYPES = "SELECT type_name FROM cur_core_type_registration WHERE status <> 'quarantined'"
_REGISTERED = text(f"{_REGISTERED_TYPES} AND type_name = :type LIMIT 1")
#: A record type ``r.type`` that has rows: core, an installed module's, or a registered one.
_KNOWN = f"(r.type LIKE 'core.%' OR r.type IN :module_types OR r.type IN ({_REGISTERED_TYPES}))"


def _links(specs: Sequence[ModuleSpec]) -> tuple[SubjectLink, ...]:
    """The core's own links of the types the modules in ``specs`` provide, then the links those
    specs declare."""
    types = _module_types(specs)
    core = tuple(link for link in core_subject_links() if link.record_type in types)
    return (*core, *(link for spec in specs for link in spec.subjects))


def _module_types(specs: Sequence[ModuleSpec]) -> frozenset[str]:
    return frozenset(kind for spec in specs for kind in spec.record_types)


class RecordSubjectProjector:
    name = "core_subject"

    def __init__(self, specs: Sequence[ModuleSpec]) -> None:
        self._links = {link.record_type: link for link in _links(specs)}
        self._module_types = _module_types(specs)
        # A projector writes its own module's tables only, so what the projectors of the
        # declaring modules handle is what can change a declared column.
        writers = [
            projector
            for spec in specs
            if spec.record_types & self._links.keys()
            for projector in spec.projectors()
        ]
        self._writer_events = frozenset(kind for p in writers for kind in p.handles)
        self.handles = self._writer_events | {"Record.Created"}
        self.handles_all = any(handles_all(p) for p in writers)

    def ddl(self, dialect: str) -> list[str]:
        if dialect == "sqlite" or dialect == "postgres":
            return statements(TABLE, dialect)
        raise ValueError(f"unsupported dialect: {dialect}")

    def reset(self, conn: Connection) -> None:
        conn.execute(text(f"DELETE FROM {TABLE}"))

    def apply(self, conn: Connection, event: Event) -> None:
        if event.event_type == "Record.Created":
            record_type: str = event.payload["record_type"]
            # A ``late`` link's records are named by others before their own row exists (a
            # traveler's gate inspections): their row is made at once, with no subject.
            link = self._links.get(record_type)
            if (link is None or link.late) and self._known(conn, record_type):
                # Never over a row: in a rebuild of part of the projectors the module's rows are
                # already there, and an earlier event may have named this record.
                conn.execute(_INSERT_NEW, {"id": event.stream_id})
        if self.handles_all or event.event_type in self._writer_events:
            self._copy(conn, sorted({event.stream_id} | payload_record_ids(event.payload)))

    def _known(self, conn: Connection, record_type: str) -> bool:
        if record_type.startswith("core.") or record_type in self._module_types:
            return True
        return conn.execute(_REGISTERED, {"type": record_type}).first() is not None

    def _copy(self, conn: Connection, ids: list[str]) -> None:
        """Store the declared column of each record in ``ids`` whose module row exists."""
        by_link: dict[SubjectLink, list[str]] = {}
        for start in range(0, len(ids), _CHUNK):
            chunk = {"ids": ids[start : start + _CHUNK]}
            for record_id, record_type in conn.execute(_TYPES, chunk):
                link = self._links.get(record_type)
                if link is not None:
                    by_link.setdefault(link, []).append(record_id)
        for link, found in by_link.items():
            read = text(
                f"SELECT {link.id_column}, {link.column} FROM {link.table} "
                f"WHERE {link.id_column} IN :ids"
            ).bindparams(bindparam("ids", expanding=True))
            rows: list[dict[str, str | None]] = []
            for start in range(0, len(found), _CHUNK):
                result = conn.execute(read, {"ids": found[start : start + _CHUNK]})
                rows.extend({"id": row[0], "subject": row[1]} for row in result)
            if rows:
                conn.execute(_STORE, rows)


@dataclass(frozen=True)
class SubjectDrift:
    """A record whose stored subject is not what its module keeps. ``record_type`` is empty for a
    stored row of no record. ``reason`` says what a rebuild of this table alone cannot repair."""

    record_id: str
    record_type: str
    stored: str | None
    declared: str | None
    reason: str = ""


def subject_drift(conn: Connection) -> list[SubjectDrift]:
    """Where ``cur_core_subject`` differs from the modules' columns, by record id: one statement
    for each declaring type, plus three. A constraint with no row in ``cur_core_constraint`` is
    named too: it is hidden from everyone."""
    specs = load_modules()
    links = _links(specs)
    found: list[SubjectDrift] = []
    for link in links:
        record_type, table = link.record_type, link.table
        id_column, column = link.id_column, link.column
        differs = text(
            f"SELECT r.id, s.subject_id, m.{column}, m.{id_column} FROM cur_core_record r "
            f"LEFT JOIN {table} m ON m.{id_column} = r.id "
            f"LEFT JOIN {TABLE} s ON s.id = r.id "
            f"WHERE r.type = :type AND (m.{id_column} IS NULL OR s.id IS NULL "
            f"OR (s.subject_id IS NULL AND m.{column} IS NOT NULL) "
            f"OR (s.subject_id IS NOT NULL AND m.{column} IS NULL) "
            f"OR s.subject_id <> m.{column})"
        )
        missing = f"no row in {table}: full rebuild needed"
        found.extend(
            SubjectDrift(row[0], record_type, row[1], row[2], missing if row[3] is None else "")
            for row in conn.execute(differs, {"type": record_type})
        )
    # A record of an absent module's type has no row on purpose, so it is left out.
    plain = text(
        f"SELECT r.id, r.type, s.subject_id FROM cur_core_record r "
        f"LEFT JOIN {TABLE} s ON s.id = r.id "
        "WHERE r.type NOT IN :linked AND (s.id IS NULL OR s.subject_id IS NOT NULL) "
        f"AND {_KNOWN}"
    ).bindparams(bindparam("linked", expanding=True), bindparam("module_types", expanding=True))
    values = {
        "linked": [link.record_type for link in links],
        "module_types": sorted(_module_types(specs)),
    }
    found.extend(SubjectDrift(row[0], row[1], row[2], None) for row in conn.execute(plain, values))
    unmade = text(
        f"SELECT r.id, s.subject_id FROM cur_core_record r "
        f"LEFT JOIN cur_core_constraint c ON c.id = r.id "
        f"LEFT JOIN {TABLE} s ON s.id = r.id "
        "WHERE r.type = 'core.Constraint' AND c.id IS NULL"
    )
    reason = "no row in cur_core_constraint: full rebuild needed"
    rowless = [
        SubjectDrift(row[0], "core.Constraint", row[1], None, reason)
        for row in conn.execute(unmade)
    ]
    named = {one.record_id for one in rowless}
    found = [one for one in found if one.record_id not in named] + rowless
    stray = text(
        f"SELECT s.id, s.subject_id FROM {TABLE} s "
        "LEFT JOIN cur_core_record r ON r.id = s.id WHERE r.id IS NULL"
    )
    found.extend(SubjectDrift(row[0], "", row[1], None) for row in conn.execute(stray))
    return sorted(found, key=lambda one: one.record_id)


def records_left_out(conn: Connection) -> int:
    """How many records the check leaves out: their type is of a module that is not installed."""
    count = text(f"SELECT COUNT(*) FROM cur_core_record r WHERE NOT {_KNOWN}").bindparams(
        bindparam("module_types", expanding=True)
    )
    values = {"module_types": sorted(_module_types(load_modules()))}
    return int(conn.execute(count, values).scalar_one())


#: An event of a record's stream that no projector counts in the envelope's version.
_UNCOUNTED = "Record.BodyStored"


@dataclass(frozen=True)
class VersionDrift:
    """A record whose envelope holds another version than its stream in the ledger."""

    record_id: str
    record_type: str
    stored: int
    ledger: int


def version_drift(conn: Connection) -> list[VersionDrift]:
    """Where ``cur_core_record.version`` differs from the ledger's stream version, by record id, in
    one statement: such a record refuses commands. Records of an absent module are left out."""
    differs = text(
        "SELECT r.id, r.type, r.version, e.version FROM cur_core_record r JOIN "
        "(SELECT stream_id, MAX(stream_version) AS version FROM events "
        "WHERE event_type <> :uncounted GROUP BY stream_id) e ON e.stream_id = r.id "
        f"WHERE r.version <> e.version AND {_KNOWN} ORDER BY r.id"
    ).bindparams(bindparam("module_types", expanding=True))
    values = {"uncounted": _UNCOUNTED, "module_types": sorted(_module_types(load_modules()))}
    return [VersionDrift(*row) for row in conn.execute(differs, values)]


__all__ = [
    "RecordSubjectProjector",
    "SubjectDrift",
    "VersionDrift",
    "records_left_out",
    "subject_drift",
    "version_drift",
]
