"""One projector for a kit module, driven by its ``EventIR`` rows (piece S2)."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, TextClause, text
from tl_schema.ddl_loader import statements
from tl_schema.kit.ir import KitModule, RowOp, Value

from tl_core.kit.common import ddl_for, json_text, require_row, touch_record
from tl_core.kit.hooks import ApplyHook, KitHooks
from tl_core.ledger import Event, iso_utc
from tl_core.modules import ModuleLoadError

_NAME = re.compile(r"[a-z][a-z0-9_]*")
_LAST_SEQ = re.compile(r"^\s*last_seq\s", re.MULTILINE)


def _checked(names: Iterable[str]) -> None:
    for name in names:
        if _NAME.fullmatch(name) is None:
            raise ModuleLoadError("a kit declaration has an unusable table or column name")


def _has_last_seq(table: str) -> bool:
    """Whether the generated DDL of ``table`` declares a ``last_seq`` column."""
    try:
        created = statements(table, "sqlite")
    except FileNotFoundError:
        raise ModuleLoadError(f"no generated table {table!r}") from None
    return any(_LAST_SEQ.search(statement) for statement in created)


def _convert(how: str, value: Any) -> Any:
    match how:
        case "int":
            return int(value)
        case "bool":
            return bool(value)
        case "float":
            return float(value)
        case "text":
            return str(value)
        case "json":
            return json_text(value)
        case "utc":
            return iso_utc(datetime.fromisoformat(value))
        case "date":
            return str(value)[:10]
        case "count":
            return len(value)
        case _:
            raise ValueError(f"unknown conversion: {how}")


def _source(value: Value, event: Event, item: Any, position: int) -> tuple[bool, Any]:
    """``(present, raw)`` of ``value``: only a payload, change or item field can be absent."""
    found: Mapping[str, Any]
    match value.source:
        case "payload":
            found = event.payload
        case "change":
            changes: Mapping[str, Any] = event.payload.get("changes") or {}
            found = {field: pair[1] for field, pair in changes.items()}
        case "item" if value.name:
            found = item
        case "item":
            return True, item
        case "position":
            return True, position
        case "const":
            return True, value.const
        case "stream":
            return True, event.stream_id
        case "scope":
            return True, event.scope
        case "actor":
            return True, event.actor
        case "seq":
            return True, event.seq
        case "event_id":
            return True, event.event_id
        case "correlation_id":
            return True, event.correlation_id
        case "recorded_at":
            return True, iso_utc(event.recorded_at)
        case "effective_at":
            return True, iso_utc(event.effective_at)
    return value.name in found, found.get(value.name)


def _read(value: Value, event: Event, item: Any = None, position: int = 0) -> Any:
    present, raw = _source(value, event, item, position)
    if not present and value.required:
        raise KeyError(value.name)
    if raw is None:
        raw = value.default
    if raw is None or value.convert is None:
        return raw
    return _convert(value.convert, raw)


class _Statement:
    """One ``RowOp``. Its SQL holds only names from the IR; every value is bound.

    The text is fixed, except for an update whose SET list depends on which fields came
    (``if_present``, ``change``): that one is cached by the tuple of columns it sets.
    """

    def __init__(self, op: RowOp, hiding: str = "") -> None:
        """``hiding``: the column that hides the table's records. No declared update empties
        it: a null or empty new value keeps the stored one. Clearing it is a custom event."""
        _checked(
            (
                op.table,
                *(column for column, _ in (*op.key, *op.set)),
                *(column for column, _ in op.add),
                *op.keep_if_null,
                *op.if_present,
            )
        )
        if op.op in ("update", "delete_rows") and not op.key:
            raise ModuleLoadError(f"{op.op} of {op.table!r} names no row")
        self.op = op
        self._hiding = hiding
        self._stamped = _has_last_seq(op.table)
        self._where = " AND ".join(f"{c} = :k_{c}" for c, _ in op.key)
        self._cache: dict[tuple[str, ...], TextClause] = {}
        optional = op.op == "update" and (
            bool(op.if_present) or any(v.source == "change" for _, v in op.set)
        )
        if not optional:
            self._sql(tuple(c for c, _ in op.set))

    def _sql(self, columns: tuple[str, ...]) -> TextClause:
        found = self._cache.get(columns)
        if found is None:
            found = self._cache[columns] = text(self._compile(columns))
        return found

    def _compile(self, columns: tuple[str, ...]) -> str:
        op = self.op
        if op.op == "delete_rows":
            return f"DELETE FROM {op.table} WHERE {self._where}"
        if op.op == "update":
            parts = [self._assignment(c) for c in columns]
            parts += [f"{c} = {c} + :a_{c}" for c, _ in op.add]
            if self._stamped:
                parts.append("last_seq = :last_seq")
            if not parts:  # still an UPDATE, so that a missing row is seen
                parts.append(f"{op.key[0][0]} = {op.key[0][0]}")
            return f"UPDATE {op.table} SET {', '.join(parts)} WHERE {self._where}"
        names = list(columns)
        values = [f":s_{c}" for c in columns]
        if self._stamped:
            names.append("last_seq")
            values.append(":last_seq")
        return f"INSERT INTO {op.table} ({', '.join(names)}) VALUES ({', '.join(values)})"

    def _assignment(self, column: str) -> str:
        if column == self._hiding:
            return f"{column} = COALESCE(NULLIF(:s_{column}, ''), {column})"
        if column in self.op.keep_if_null:
            return f"{column} = COALESCE(:s_{column}, {column})"
        return f"{column} = :s_{column}"

    def run(self, conn: Connection, event: Event) -> None:
        op = self.op
        if op.op == "insert_rows":
            for position, item in enumerate(event.payload.get(op.rows) or (), start=1):
                self._execute(conn, event, item, position)
        else:
            done = self._execute(conn, event)
            if op.op == "update":
                require_row(done, op.table, event)

    def _execute(self, conn: Connection, event: Event, item: Any = None, position: int = 0) -> int:
        op = self.op
        params: dict[str, Any] = {f"k_{c}": _read(v, event) for c, v in op.key}
        columns: list[str] = []
        for column, value in op.set:
            if op.op == "update" and (column in op.if_present or value.source == "change"):
                present, _ = _source(value, event, item, position)
                if not present and not value.required:
                    continue
            columns.append(column)
            params[f"s_{column}"] = _read(value, event, item, position)
        params.update({f"a_{c}": n for c, n in op.add})
        if self._stamped and op.op != "delete_rows":
            params["last_seq"] = event.seq
        return conn.execute(self._sql(tuple(columns)), params).rowcount


class KitProjector:
    """The ``Projector`` of ``kit``. ``name`` is ``kit.projector``; ``handles`` the event types."""

    name: str
    handles: frozenset[str]

    def __init__(self, kit: KitModule, hooks: KitHooks | None = None) -> None:
        self.name = kit.projector
        self.handles = frozenset(e.event_type for e in kit.events)
        custom: Mapping[str, ApplyHook] = (hooks or KitHooks()).events
        if set(custom) != {e.event_type for e in kit.events if e.custom}:
            raise ModuleLoadError(f"{kit.projector}: event hooks do not match the custom events")
        self._custom = dict(custom)
        hiding = {r.table: r.hidden.column for r in kit.records if r.hidden.kind != "open"}
        self._ops = {
            e.event_type: tuple(_Statement(op, hiding.get(op.table, "")) for op in e.ops)
            for e in kit.events
            if not e.custom
        }
        self._records = tuple((r.table, r.view) for r in kit.records)
        record_tables = [table for table, _ in self._records]
        children = [c.table for r in kit.records for c in r.children]
        written = [t for e in kit.events for t in (*(op.table for op in e.ops), *e.tables)]
        others = [t for t in dict.fromkeys((*children, *written)) if t not in record_tables]
        _checked((*record_tables, *(view for _, view in self._records), *others))
        for table in (*record_tables, *others):
            _has_last_seq(table)  # a table with no generated DDL does not load
        self._others = tuple(others)
        # Children first: the other tables and later records before earlier ones, and any table
        # that is some record's child before the rest.
        backwards = reversed((*record_tables, *others))
        self._reset = tuple(
            text(f"DELETE FROM {table}")
            for table in sorted(backwards, key=lambda t: t not in children)
        )

    def ddl(self, dialect: str) -> list[str]:
        """The table and the view of every record, in the order of ``kit.records``."""
        names = [name for pair in self._records for name in pair] + list(self._others)
        return [statement for name in names for statement in ddl_for(name, dialect)]

    def apply(self, conn: Connection, event: Event) -> None:
        kind = event.event_type
        if kind not in self.handles:
            raise ValueError(f"{self.name} cannot apply event type: {kind}")
        if kind in self._custom:
            self._custom[kind](conn, event)
        else:
            for statement in self._ops[kind]:
                statement.run(conn, event)
        touch_record(conn, event)

    def reset(self, conn: Connection) -> None:
        """Empty every table a record or an op names, children before parents."""
        for statement in self._reset:
            conn.execute(statement)
