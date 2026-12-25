"""Long ``SELECT`` statements stay prepared on their Postgres connection (P2-TOOLS-PG4).

pg8000 sends every statement unnamed, so a long one (the confidentiality test, about 18 KB) is
converted to ``$n`` form, parsed and planned on each run. A qualifying statement (a ``SELECT``, or
a ``WITH`` that writes nothing, with parameters and at least ``MIN_LENGTH`` characters) that a
connection has run before is prepared there with pg8000's protocol-level
``prepare_statement`` and then run with ``execute_named``. Values only ever travel as binds; no
value is written into SQL text.

A connection holds at most ``MAX_PREPARED`` of them, keyed by the exact text and the parameter
type oids. Nothing is evicted or renamed; the state lives on the driver connection and dies with
it. A statement the server will no longer run as prepared (its result type changed under DDL, or
it was deallocated) fails once with the driver's ordinary error and then runs unprepared on that
connection.

``TL_PG_PREPARE=off`` turns this off: needed behind a pooler that gives a server session to
another client between transactions, where named statements break.
"""

from __future__ import annotations

import logging
import os
import re
from functools import lru_cache
from typing import Any, cast

import pg8000  # pyright: ignore[reportMissingTypeStubs]
import pg8000.converters  # pyright: ignore[reportMissingTypeStubs]
import pg8000.core  # pyright: ignore[reportMissingTypeStubs]
import pg8000.dbapi  # pyright: ignore[reportMissingTypeStubs]
import pg8000.legacy  # pyright: ignore[reportMissingTypeStubs]
from sqlalchemy import Engine, event

SWITCH = "TL_PG_PREPARE"
MIN_LENGTH = 4000
MAX_PREPARED = 32
#: Statements run once are remembered by hash, to know the second run; cleared when full.
MAX_SEEN = 1024
#: Converted texts kept by the process (the key and value are each as long as the statement).
MAX_TEXTS = 128

_STATE = "_tl_prepared"
#: feature_not_supported ("cached plan must not change result type"), invalid_sql_statement_name
_UNUSABLE = ("0A000", "26000")
_DUPLICATE_NAME = "42P05"
_WRITES = re.compile(
    r"\b(?:insert\s+into|delete\s+from|merge\s+into|update\s+[\w.\"]+(?:\s+(?:as\s+)?\w+)?\s+set)\b",
    re.IGNORECASE,
)

log = logging.getLogger(__name__)

Key = tuple[str, tuple[int, ...]]


class _State:
    """What one driver connection holds."""

    def __init__(self) -> None:
        self.seen: set[int] = set()
        # key -> (name, columns, input functions), or None: the server would not run it again
        self.prepared: dict[Key, tuple[bytes, Any, Any] | None] = {}


def missing_driver_attributes() -> list[str]:
    """The pg8000 internals this module uses that the installed driver does not have.

    SQLAlchemy's pg8000 dialect connects through ``pg8000.connect``: the ``legacy`` classes.
    """
    missing: list[str] = []
    core = cast(Any, pg8000.core).CoreConnection
    legacy = cast(Any, pg8000.legacy)
    for owner, names in (
        (core, ("prepare_statement", "execute_named", "execute_simple")),
        (legacy.Cursor, ("setinputsizes",)),
        (legacy.Connection, ("_in_transaction",)),
        (cast(Any, pg8000.dbapi), ("convert_paramstyle",)),
        (pg8000.converters, ("make_params",)),
    ):
        missing.extend(n for n in names if not hasattr(owner, n))
    for init, names in (
        (core.__init__, ("py_types", "_statement_nums", "_sock")),
        (legacy.Connection.__init__, ("autocommit",)),
        (legacy.Cursor.__init__, ("_c", "paramstyle", "_context", "_row_iter", "_input_oids")),
    ):
        missing.extend(n for n in names if n not in init.__code__.co_names)
    return missing


def qualifies(statement: str, parameters: Any) -> bool:
    """A long ``SELECT`` (or a ``WITH`` that writes nothing) with positional parameters."""
    if len(statement) < MIN_LENGTH or not isinstance(parameters, (tuple, list)):
        return False
    if not cast("tuple[Any, ...]", parameters):
        return False
    head = statement.lstrip()[:7].upper()
    if head.startswith("SELECT"):
        return True
    return head.startswith("WITH") and _WRITES.search(statement) is None


@lru_cache(maxsize=MAX_TEXTS)
def _numbered(statement: str) -> str:
    """The text with ``$n`` placeholders, by the driver's own conversion (computed once)."""
    return cast(str, cast(Any, pg8000.dbapi).convert_paramstyle("format", statement, ())[0])


def _code(error: BaseException) -> str | None:
    info = error.args[0] if error.args else None
    code = cast("dict[str, Any]", info).get("C") if isinstance(info, dict) else None
    return code if isinstance(code, str) else None


def _prepare(connection: Any, text: str, oids: tuple[int, ...]) -> tuple[bytes, Any, Any]:
    before = set(connection._statement_nums)
    try:
        return connection.prepare_statement(text, oids=oids)
    except pg8000.DatabaseError as error:
        # the server made no statement, so give the name back (unless the name itself was taken)
        if _code(error) != _DUPLICATE_NAME:
            connection._statement_nums.difference_update(set(connection._statement_nums) - before)
        raise


def _driver_error(error: pg8000.DatabaseError) -> Exception:
    """The exception ``Cursor.execute`` raises for the server's ``error``."""
    if _code(error) is None:
        return pg8000.ProgrammingError(error.args[0])
    kinds = {"28000": pg8000.InterfaceError, "23505": pg8000.IntegrityError}
    return kinds.get(str(_code(error)), pg8000.ProgrammingError)(error.args[0])


def _execute(cursor: Any, statement: str, parameters: Any, _context: Any) -> bool:
    """SQLAlchemy ``do_execute``: ``True`` when the statement was run here, as prepared."""
    if not qualifies(statement, parameters) or not isinstance(cursor, pg8000.legacy.Cursor):
        return False
    raw = cast(Any, cursor)
    connection = raw._c
    if connection is None or raw.paramstyle != "format":
        return False
    state: _State | None = getattr(connection, _STATE, None)
    if state is None:
        state = _State()
        setattr(connection, _STATE, state)
    oids = tuple(cast("tuple[int, ...]", raw._input_oids))
    key: Key = (statement, oids)
    if key in state.prepared:
        entry = state.prepared[key]
        if entry is None:
            return False
    else:
        if len(state.prepared) >= MAX_PREPARED:
            return False
        mark = hash(key)
        if mark not in state.seen:
            if len(state.seen) >= MAX_SEEN:
                state.seen.clear()
            state.seen.add(mark)
            return False
        entry = None
    _run(raw, connection, state, key, entry, parameters)
    return True


def _run(
    cursor: Any,
    connection: Any,
    state: _State,
    key: Key,
    entry: tuple[bytes, Any, Any] | None,
    parameters: Any,
) -> None:
    """What ``Cursor.execute`` does, with a prepare (once) and ``execute_named``."""
    statement, oids = key
    text = _numbered(statement)
    try:
        if not connection._in_transaction and not connection.autocommit:
            connection.execute_simple("begin transaction")
        if entry is None:
            entry = _prepare(connection, text, oids)
            state.prepared[key] = entry
        name, columns, input_funcs = entry
        values = cast(Any, pg8000.converters).make_params(connection.py_types, parameters)
        try:
            context = connection.execute_named(name, values, columns, input_funcs, text)
        except pg8000.DatabaseError as error:
            if _code(error) in _UNUSABLE:
                state.prepared[key] = None
            raise
    except AttributeError as error:
        if connection._sock is None:
            raise pg8000.InterfaceError("connection is closed") from error
        raise
    except pg8000.DatabaseError as error:
        raise _driver_error(error) from error
    cursor._context = context
    cursor._row_iter = iter([] if context.rows is None else context.rows)
    cursor._input_oids = ()


@lru_cache(maxsize=1)
def _warn_once(missing: tuple[str, ...]) -> None:
    log.warning(
        "pg8000 lacks %s: long statements are not kept prepared (P2-TOOLS-PG4)", ", ".join(missing)
    )


def install(engine: Engine) -> None:
    """Listen on ``engine``, unless the switch is off or the driver is not the one this knows."""
    if os.environ.get(SWITCH, "").strip().lower() == "off":
        return
    missing = missing_driver_attributes()
    if missing:
        _warn_once(tuple(missing))
        return
    event.listen(engine, "do_execute", _execute)
