"""The register reads: list, detail, export, record picker (piece S4). No clock is read here."""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from functools import cache
from string import ascii_lowercase, ascii_uppercase
from typing import Any, Final

from sqlalchemy import Connection, bindparam, text
from tl_schema.kit.ir import ChildIR, ColumnIR, InputIR, KitModule, ListIR, RecordIR, Term

from tl_core import confidentiality
from tl_core.modules import ModuleLoadError, resolve_detail_sections
from tl_core.services.errors import RecordNotFoundError
from tl_core.text import clean_text
from tl_core.workflow.provider import get_workflows

MAX_LIMIT = 500
#: One text for a missing, a hidden and another project's record.
MSG_NOT_FOUND = "no such record"
MSG_LIST: Final = "unknown list"
MSG_FILTER: Final = "unknown filter"
MSG_CHOICE: Final = "unknown filter value"
MSG_FLAG: Final = "a flag filter is true or false"
MSG_TODAY: Final = "today must be a date (YYYY-MM-DD)"
MSG_FORMAT: Final = "unknown export format"

#: Every name of an IR that becomes SQL text matches this.
_NAME: Final = re.compile(r"[a-z][a-z0-9_]*")
_DATE: Final = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
#: A CSV cell that starts so is a formula to a spreadsheet.
_GUARD: Final = ("=", "+", "-", "@", "\t", "\r")
_ASCII_LOWER: Final = str.maketrans(ascii_uppercase, ascii_lowercase)
_OPS: Final = {"eq": "=", "ne": "<>", "lt": "<", "lte": "<=", "gt": ">", "gte": ">="}


@dataclass(frozen=True)
class KitPage:
    """``rows``: per record its ``id``, ``version`` and every ``RecordIR.columns`` name."""

    rows: list[dict[str, Any]]
    total: int  # visible rows that match, before the limit
    as_of: str | None = None  # the site day a route compared with; a screen counts from it


@dataclass(frozen=True)
class KitSection:
    """A computed table of a record's page (``ModuleSpec.detail_sections``). ``note`` may be empty;
    every row has one text for each of ``columns``. ``ValueError`` for a row of another width, or
    a heading, note, column or cell with a control or text-direction character."""

    name: str
    heading: str
    note: str
    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]

    def __post_init__(self) -> None:
        if any(len(row) != len(self.columns) for row in self.rows):
            raise ValueError("a section row is not as wide as its columns")
        cells = (cell for row in self.rows for cell in row)
        for value in (self.heading, self.note, *self.columns, *cells):
            clean_text(value)


@dataclass(frozen=True)
class KitDetail:
    row: dict[str, Any]  # as in ``KitPage``
    children: dict[str, list[dict[str, Any]]]  # by ``ChildIR.name``; a hidden child is left out
    sections: tuple[KitSection, ...] = ()  # computed at the read, as the viewer


@dataclass(frozen=True)
class RecordOption:
    """A record a ``record`` input may name: a screen shows the key and title and sends the id."""

    id: str
    key: str
    title: str


def _is_ref(column: ColumnIR) -> bool:
    return column.source in ("ref_key", "ref_title")


def _refuse(record: RecordIR, what: str) -> ModuleLoadError:
    return ModuleLoadError(f"register {record.name!r}: {what}")


@cache
def check_record(record: RecordIR) -> None:
    """``ModuleLoadError`` unless every name that becomes SQL text is a plain name and no flag, list
    or order names a reference column (its value is looked up after the page, so it cannot narrow or
    sort one). A ``ref`` filter alone narrows by one, by the id it holds."""
    names = [record.table, *(c.column for c in record.columns)]
    names += [t.column for f in record.filters if f.kind == "ref" for t in f.terms]
    terms = [t for f in record.filters if f.kind != "ref" for t in f.terms]
    terms += [t for li in record.lists for t in li.where]
    names += [t.column for t in terms]
    for child in record.children:
        names += [child.table, child.parent_column, *child.order]
        names += [c.column for c in child.columns]
    if any(_NAME.fullmatch(n) is None for n in names):
        raise _refuse(record, "a name is not a plain name")
    refs = {c.column for c in record.columns if _is_ref(c)}
    if any(t.source == "typed" and t.column in refs for t in terms):
        raise _refuse(record, "a filter names a reference column")
    keys = {c.column for c in record.columns if c.source == "ref_key"}
    for wanted in (f for f in record.filters if f.kind == "ref"):
        if [t.source for t in wanted.terms] != ["typed"] or wanted.terms[0].column not in keys:
            raise _refuse(record, "a reference filter is not on a reference key")
    by_name = {c.name: c for c in record.columns}
    for listing in record.lists:
        for name, direction in listing.order:
            column = by_name.get(name)
            if (column is None and name != "key") or direction not in ("asc", "desc"):
                raise _refuse(record, "a list orders by an unknown column")
            if column is not None and _is_ref(column):
                raise _refuse(record, "a list orders by a reference column")
    for child in record.children:
        taken = {n for c in child.columns if _is_ref(c) for n in (c.name, c.column)}
        if taken & set(child.order):
            raise _refuse(record, "a child orders by a reference column")
        if not child.record and any(c.source == "envelope" for c in child.columns):
            raise _refuse(record, "a child that is no record has no envelope")


def _expr(source: str, column: str, first: str) -> str:
    """The SQL of an envelope or typed column; the state is never NULL (``:k_first``)."""
    if source != "envelope":
        return f"t.{column}"
    if column == "status" and first:
        return "COALESCE(r.status, :k_first)"
    return f"r.{column}"


def _first(record: RecordIR) -> str:
    return record.states[0] if record.states else ""


def _selected(columns: Sequence[ColumnIR], first: str) -> str:
    """``c0, c1 ...``: a reference column selects the id it holds, looked up afterwards."""
    return "".join(
        f", {_expr('typed' if _is_ref(c) else c.source, c.column, first)} AS c{i}"
        for i, c in enumerate(columns)
    )


def _value(column: ColumnIR, value: Any) -> Any:
    if value is None:
        return None
    if _is_ref(column):
        return str(value)
    if column.kind == "int":
        return int(value)
    if column.kind == "bool":
        return bool(value)
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def _built(raw: Mapping[Any, Any], columns: Sequence[ColumnIR]) -> dict[str, Any]:
    """A row by column name. A reference column still holds the id (``_look_up``)."""
    row: dict[str, Any] = {}
    if "id" in raw:
        row["id"] = str(raw["id"])
        row["version"] = int(raw["version"])
    for i, column in enumerate(columns):
        row[column.name] = _value(column, raw[f"c{i}"])
    return row


_REFS_SQL: Final = text(
    "SELECT id, key, title FROM cur_core_record WHERE id IN :ids AND scope IN (:scope, 'company')"
).bindparams(bindparam("ids", expanding=True))


#: The most ids one hidden-set statement of the reference lookup names (its text grows with them).
_HIDDEN_CHUNK: Final = 100


def _look_up(
    conn: Connection,
    sets: Sequence[tuple[Sequence[dict[str, Any]], Sequence[ColumnIR]]],
    viewer: confidentiality.Viewer,
    scope: str,
) -> None:
    """Turn the ids of the reference columns into the key or title of their record, ``None`` when
    the viewer may not read it, there is none or it is another project's. One read for all of
    them; the hidden ones are asked about column by column, ``_HIDDEN_CHUNK`` ids at a time, so a
    page of up to that many rows takes one statement for each column."""
    by_column: dict[str, set[str]] = {}
    for rows, columns in sets:
        for column in columns:
            if _is_ref(column):
                found = by_column.setdefault(column.column, set())
                found.update(r[column.name] for r in rows if r[column.name] is not None)
    shown: set[str] = set()
    for ids in by_column.values():
        asked = sorted(ids)
        for start in range(0, len(asked), _HIDDEN_CHUNK):
            chunk = asked[start : start + _HIDDEN_CHUNK]
            shown |= set(chunk) - confidentiality.hidden_among(conn, chunk, viewer)
    records: dict[str, Any] = {}
    if shown:
        for raw in conn.execute(_REFS_SQL, {"ids": sorted(shown), "scope": scope}).mappings():
            records[str(raw["id"])] = raw
    for rows, columns in sets:
        for column in columns:
            if not _is_ref(column):
                continue
            field = "key" if column.source == "ref_key" else "title"
            for row in rows:
                record = records.get(row[column.name])
                value = None if record is None else record[field]
                row[column.name] = None if value is None else str(value)


def _term(term: Term, first: str, today: str, params: dict[str, Any], given: Any = None) -> str:
    """One condition; every value is bound. ``given`` is the caller's value of a choice."""
    expr = _expr(term.source, term.column, first)
    if term.op == "null":
        return f"{expr} IS NULL"
    if term.op == "not_null":
        return f"{expr} IS NOT NULL"
    if term.today:
        values: Sequence[Any] = (today,)
    elif given is not None:
        values = (given,)
    else:
        values = term.values
    marks: list[str] = []
    for value in values:
        name = f"k_{len(params)}"
        params[name] = value
        marks.append(f":{name}")
    if term.op == "in":
        return f"{expr} IN ({', '.join(marks)})" if marks else "1 = 0"
    return f"{expr} {_OPS[term.op]} {marks[0]}"


def _unstorable(value: str) -> bool:
    """True for text a driver refuses as a parameter or no column holds: NUL, lone surrogate."""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return True
    return "\x00" in value


def _choice(record: RecordIR, term: Term, choices: tuple[str, ...], value: str) -> Any:
    """The caller's text as the column takes it."""
    if (choices and value not in choices) or _unstorable(value):
        raise ValueError(MSG_CHOICE)
    kind = next(
        (c.kind for c in record.columns if c.column == term.column and c.source == term.source),
        "text",
    )
    if kind == "int":
        if re.fullmatch(r"-?[0-9]{1,18}", value) is None:
            raise ValueError(MSG_CHOICE)
        return int(value)
    if kind == "bool":
        if value not in ("true", "false"):
            raise ValueError(MSG_CHOICE)
        return value == "true"
    return value


def _ref_lookup(column: str, mark: str, hidden: bool) -> str:
    """The record named by the key bound to ``mark``, as one the viewer may read (``hidden``: the
    statement names the viewer's hidden set ``k_hidden``)."""
    visible = " AND p.id NOT IN (SELECT id FROM k_hidden)" if hidden else ""
    return (
        f"t.{column} IN (SELECT p.id FROM cur_core_record p "
        f"WHERE p.scope = :scope AND p.key = :{mark}{visible})"
    )


def _check_today(today: str) -> None:
    if _DATE.fullmatch(today) is None:
        raise ValueError(MSG_TODAY)
    try:
        date.fromisoformat(today)
    except ValueError:
        raise ValueError(MSG_TODAY) from None


def _listing(record: RecordIR, name: str) -> ListIR:
    for listing in record.lists:
        if listing.name == name:
            return listing
    if name == "all":
        return ListIR(name="all", label=record.plural, columns=())
    raise ValueError(MSG_LIST)


def _from(table: str) -> str:
    return f"FROM {table} t JOIN cur_core_record r ON r.id = t.id"


def _live(record_type: str, scope: str) -> tuple[list[str], dict[str, Any]]:
    """The conditions every read of a record has, before the viewer's."""
    conds = ["r.scope = :scope", "r.type = :type", "r.voided = :k_no"]
    return conds, {"scope": scope, "type": record_type, "k_no": False}


def _limit(limit: int) -> int:
    return max(1, min(int(limit), MAX_LIMIT))


def list_register(
    conn: Connection,
    record: RecordIR,
    scope: str,
    *,
    today: str,
    list_name: str = "all",
    filters: Mapping[str, str] | None = None,  # filter name to its text; a flag is "true"
    limit: int = 200,
    offset: int = 0,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> KitPage:
    """``ValueError`` (fixed text, no caller's value) for an unknown list, filter or choice.

    The statements see one state of the ledger, because a read unit of work is one snapshot
    (``BEGIN`` in WAL on SQLite, ``REPEATABLE READ`` on Postgres) and a write transaction holds
    the ledger's write lock."""
    check_record(record)
    _check_today(today)
    listing = _listing(record, list_name)
    first = _first(record)
    conds, params = _live(record.record_type, scope)
    params["k_first"] = first
    known = {f.name: f for f in record.filters}
    # A reference filter asks about two records, the row's and the referenced one: the statement
    # names the hidden set once and tests both against it. Without one the core picks the form.
    by_ref = any(n in known and known[n].kind == "ref" for n in filters or ())
    hidden = confidentiality.hidden_sql(viewer) if by_ref else None
    prefix = ""
    if hidden is not None:
        prefix = f"WITH k_hidden(id) AS MATERIALIZED ({hidden}) "
        conds.append("r.id NOT IN (SELECT id FROM k_hidden)")
        params.update(confidentiality.params_for(hidden, viewer))
    conds += [_term(t, first, today, params) for t in listing.where]
    for name, value in (filters or {}).items():
        wanted = known.get(name)
        if wanted is None:
            raise ValueError(MSG_FILTER)
        if wanted.kind == "ref":
            if _unstorable(value):
                raise ValueError(MSG_CHOICE)
            mark = f"k_{len(params)}"
            params[mark] = value
            conds.append(_ref_lookup(wanted.terms[0].column, mark, hidden is not None))
        elif wanted.kind == "flag":
            if value not in ("true", "false"):
                raise ValueError(MSG_FLAG)
            if value == "true":
                conds += [_term(t, first, today, params) for t in wanted.terms]
        else:
            term = wanted.terms[0]
            given = _choice(record, term, wanted.choices, value)
            conds.append(_term(term, first, today, params, given))
    # the register's table is read first (SQLite keeps the order of a CROSS JOIN, PF2), so the
    # cost follows the register and not the records of the project
    where = (
        f"FROM {record.table} t CROSS JOIN cur_core_record r "
        f"WHERE {' AND '.join(['r.id = t.id', *conds])}"
    )
    total, counted = 0, ""
    if by_ref:
        total = conn.execute(text(f"{prefix}SELECT COUNT(*) {where}"), params).scalar_one()
    else:
        # the core chooses the form of the filter; the total is counted by the page statement
        # itself, over the filtered rows, so the hidden records are looked for once (PF3)
        visible, extra = confidentiality.not_hidden_for(conn, "r.id", where, params, viewer)
        where += f" AND {visible}"
        params.update(extra)
        counted = ", COUNT(*) OVER () AS k_total"
    by_name = {c.name: c for c in record.columns}
    order: list[str] = []
    for name, direction in listing.order:
        column = by_name.get(name)
        expr = "r.key" if column is None else _expr(column.source, column.column, first)
        order.append(f"({expr} IS NULL), {expr} {'DESC' if direction == 'desc' else 'ASC'}")
    order.append("r.id")
    page = text(
        f"{prefix}SELECT r.id, r.version{_selected(record.columns, first)}{counted} {where} "
        f"ORDER BY {', '.join(order)} LIMIT :k_limit OFFSET :k_offset"
    )
    params.update({"k_limit": _limit(limit), "k_offset": max(int(offset), 0)})
    found = conn.execute(page, params).mappings().all()
    rows = [_built(raw, record.columns) for raw in found]
    if not by_ref:
        if found:
            total = found[0]["k_total"]
        elif params["k_offset"]:  # past the last row: no row carries the total
            total = conn.execute(text(f"SELECT COUNT(*) {where}"), params).scalar_one()
    _look_up(conn, [(rows, record.columns)], viewer, scope)
    return KitPage(rows=rows, total=int(total))


def _children(
    conn: Connection,
    kit: KitModule,
    child: ChildIR,
    scope: str,
    parent: str,
    viewer: confidentiality.Viewer,
) -> list[dict[str, Any]]:
    """The rows of ``child`` under a parent the viewer may read. A child that is a record passes
    the viewer's filter itself; one that is not follows the parent."""
    params: dict[str, Any] = {}
    first = ""
    if child.record:
        of = kit.record(child.record)
        first = _first(of)
        conds, params = _live(of.record_type, scope)
        visible, extra = confidentiality.not_hidden_each("r.id", viewer)
        conds.append(visible)
        params.update(extra)
        params["k_first"] = first
        head, source = "r.id, r.version", _from(child.table)
        order = ["r.key" if n == "key" else f"t.{n}" for n in child.order] + ["r.id"]
    else:
        conds = []
        head, source = "1 AS k_one", f"FROM {child.table} t"
        # no record id to end on: the other columns settle a tie
        rest = [c.column for c in child.columns if not _is_ref(c) and c.column not in child.order]
        order = [f"t.{n}" for n in (*child.order, *rest)]
    conds.append(f"t.{child.parent_column} = :k_parent")
    params["k_parent"] = parent
    ordered = ", ".join(f"({e} IS NULL), {e}" for e in order)
    statement = text(
        f"SELECT {head}{_selected(child.columns, first)} {source} "
        f"WHERE {' AND '.join(conds)}" + (f" ORDER BY {ordered}" if ordered else "")
    )
    return [_built(raw, child.columns) for raw in conn.execute(statement, params).mappings()]


def read_register(
    conn: Connection,
    kit: KitModule,
    record: RecordIR,
    scope: str,
    key: str,
    *,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
    sections: bool = True,
) -> KitDetail | None:
    """``None`` when absent, voided, in another project or hidden. ``sections=False``: the computed
    tables are neither asked for nor computed (a side panel)."""
    check_record(record)
    if _unstorable(key):
        return None
    first = _first(record)
    conds, params = _live(record.record_type, scope)
    visible, extra = confidentiality.not_hidden_each("r.id", viewer)
    conds += ["r.key = :k_key", visible]
    params.update(extra)
    params.update({"k_key": key, "k_first": first})
    statement = text(
        f"SELECT r.id, r.version{_selected(record.columns, first)} {_from(record.table)} "
        f"WHERE {' AND '.join(conds)}"
    )
    raw = conn.execute(statement, params).mappings().first()
    if raw is None:
        return None
    row = _built(raw, record.columns)
    # the children are read only now: the record has passed the viewer's filter
    children = {
        child.name: _children(conn, kit, child, scope, row["id"], viewer)
        for child in record.children
    }
    sets = [([row], record.columns)]
    sets += [(children[child.name], child.columns) for child in record.children]
    _look_up(conn, sets, viewer, scope)
    made: tuple[KitSection, ...] = ()
    hook = resolve_detail_sections(record.record_type) if sections else None
    if hook is not None:  # the record has passed the filter; the hook reads as the same viewer
        # ``use_viewer`` refuses the system viewer, which reads through ``system_view``
        reading = (
            confidentiality.system_view() if viewer.system else confidentiality.use_viewer(viewer)
        )
        with reading:
            made = tuple(hook(conn, scope, dict(row)))
    return KitDetail(row=row, children=children, sections=made)


def _guard(value: Any) -> Any:
    """A text cell a spreadsheet would read as a formula gets a leading quote (CSV only)."""
    if value is None:
        return ""
    if isinstance(value, str) and value.startswith(_GUARD):
        return "'" + value
    return value


def export_register(record: RecordIR, page: KitPage, fmt: str) -> str:
    """``csv`` (header, newline ends, formula cells quoted) or ``jsonl``: every column, no id."""
    names = [c.name for c in record.columns]
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(names)
        for row in page.rows:
            writer.writerow([_guard(row[n]) for n in names])
        return buf.getvalue()
    if fmt == "jsonl":
        return "".join(json.dumps({n: row[n] for n in names}) + "\n" for row in page.rows)
    raise ValueError(MSG_FORMAT)


def _escaped(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _first_state(record_type: str, scope: str) -> str | None:
    found = get_workflows().find(record_type, scope)
    return None if found is None else found.initial_state


def _options(
    conn: Connection,
    field: InputIR,
    scope: str,
    types: Collection[str],
    viewer: confidentiality.Viewer,
    narrow: str,
    narrowed: Mapping[str, Any],
    limit: int,
) -> list[RecordOption]:
    """The live records of the input's types (also in ``types``) and states that pass ``narrow``."""
    allowed = sorted(set(field.record_types) & set(types))
    if not allowed:
        return []
    params: dict[str, Any] = {"scope": scope, "k_no": False, "k_limit": limit, **narrowed}
    states = {f"k_s{i}": s for i, s in enumerate(field.record_states)}
    params.update(states)
    kinds: list[str] = []
    for i, record_type in enumerate(allowed):
        params[f"k_t{i}"] = record_type
        clause = f"r.type = :k_t{i}"
        if states:
            status = "r.status"
            initial = _first_state(record_type, scope)
            if initial is not None:
                status = f"COALESCE(r.status, :k_i{i})"
                params[f"k_i{i}"] = initial
            clause += f" AND {status} IN ({', '.join(f':{n}' for n in states)})"
        kinds.append(f"({clause})")
    visible, extra = confidentiality.not_hidden("r.id", viewer)
    params.update(extra)
    statement = text(
        "SELECT r.id, r.key, r.title FROM cur_core_record r WHERE r.scope = :scope "
        f"AND r.voided = :k_no AND r.key IS NOT NULL AND ({' OR '.join(kinds)}) "
        f"AND {visible}{narrow} ORDER BY r.key, r.id LIMIT :k_limit"
    )
    return [
        RecordOption(id=str(r.id), key=str(r.key), title=str(r.title))
        for r in conn.execute(statement, params)
    ]


def record_options(
    conn: Connection,
    field: InputIR,
    scope: str,
    *,
    types: Collection[str],
    query: str = "",
    limit: int = 50,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> list[RecordOption]:
    """The live records a ``record`` input may name, filtered by its states and to ``types``: what
    ``offers.readable_types`` gave for the person asking. No type: no option."""
    if _unstorable(query):
        return []
    narrow, params = "", {}
    if query:
        # both databases lower A to Z only in these columns, so the query is lowered the same way
        wanted = _escaped(query.translate(_ASCII_LOWER))
        narrow = (
            " AND (LOWER(r.key) LIKE :k_start ESCAPE '\\' "
            "OR LOWER(r.title) LIKE :k_part ESCAPE '\\')"
        )
        params = {"k_start": f"{wanted}%", "k_part": f"%{wanted}%"}
    return _options(conn, field, scope, types, viewer, narrow, params, _limit(limit))


def resolve_record(
    conn: Connection,
    field: InputIR,
    scope: str,
    key: str,
    *,
    types: Collection[str],
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> str:
    """The id of the option ``key`` names; ``RecordNotFoundError`` (one text) otherwise."""
    found: list[RecordOption] = []
    if not _unstorable(key):
        found = _options(
            conn, field, scope, types, viewer, " AND r.key = :k_key", {"k_key": key}, 1
        )
    if not found:
        raise RecordNotFoundError(MSG_NOT_FOUND)
    return found[0].id
