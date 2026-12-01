"""Server-side prepared statements for the confidentiality statement (P2-TOOLS-PG3).

The hidden-record statement (``tl_core.confidentiality``, about 12 KB over a 35-way chain of joins)
is planned afresh by Postgres on every execution (8 to 40 ms) and runs in under 1 ms. pg8000 sends
every statement as the unnamed statement, so the server never keeps a plan.

This module keeps it. A statement that carries ``MARK`` (a SQL comment ``hidden_sql`` writes into
its text; nothing else is touched) is, on one connection, run as it is the first time, and from the
second time ``PREPARE``d under a name made from the hash of its text; after that the engine sends
``EXECUTE name(...)``. The server plans the first five executions with the actual values and then,
when the generic plan costs about the same (``plan_cache_mode = auto``, the default, unchanged),
keeps the generic plan, so an index lookup stays an index lookup. The rows are the statement's own
rows; only who plans, and when, changes.

``EXECUTE`` takes no bind parameters (it is a utility command), so the values are written into its
text as literals: only ``None``, ``bool``, ``int`` and ``str`` (a ``str`` as ``E'...'`` with every
backslash and quote doubled, so no setting of ``standard_conforming_strings`` changes its meaning;
one with a NUL is never prepared). Any other value, a statement with a second command, and every
``executemany`` go as before.

Limits: ``MAX_PER_CONNECTION`` names per connection (the oldest is ``DEALLOCATE``d). Prepared
statements belong to the server session: a pooler that hands one server session to other clients
between transactions (pgbouncer in ``transaction`` mode) breaks them, so set ``TL_PG_PREPARE=off``
there. A direct connection, a session-mode pooler and ``NullPool`` are fine. A prepared statement
is bound to the tables it read; Postgres re-plans it when they change.
"""

from __future__ import annotations

import hashlib
import os
from collections import OrderedDict
from collections.abc import Sequence
from typing import Any, cast

from pg8000.dbapi import convert_paramstyle  # type: ignore[import-untyped]
from sqlalchemy import Engine, event
from sqlalchemy.engine import Connection, ExecutionContext

#: Written into the text of the hidden-record statement; the one thing that opts a statement in.
MARK = "/*tl:prepare*/"
MAX_PER_CONNECTION = 32
#: The environment switch: ``off`` (or ``0``, ``false``, ``no``) keeps every statement unnamed.
ENV_SWITCH = "TL_PG_PREPARE"
_INFO_KEY = "tl_prepared"


def enabled() -> bool:
    return os.environ.get(ENV_SWITCH, "on").strip().lower() not in {"off", "0", "false", "no"}


def literal(value: object) -> str | None:
    """``value`` as a SQL literal, or ``None`` when it is not one of the plain kinds."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str) and "\x00" not in value:
        return "E'" + value.replace("\\", "\\\\").replace("'", "''") + "'"
    return None


def _eligible(statement: str, executemany: bool) -> bool:
    return not executemany and MARK in statement and ";" not in statement.rstrip().rstrip(";")


def install(engine: Engine) -> None:
    """Make ``engine`` prepare the statements that carry ``MARK`` (unless the switch is off)."""

    @event.listens_for(engine, "before_cursor_execute", retval=True)
    def _prepare(  # pyright: ignore[reportUnusedFunction]
        conn: Connection,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: ExecutionContext | None,
        executemany: bool,
    ) -> tuple[str, Any]:
        given: Any = parameters
        if not enabled() or not _eligible(statement, executemany):
            return statement, given
        values: tuple[object, ...] = (
            tuple(cast("Sequence[object]", parameters))
            if isinstance(parameters, (tuple, list))
            else ()
        )
        if given and not values:
            return statement, given
        texts = [literal(v) for v in values]
        if any(t is None for t in texts):
            return statement, given
        seen = cast(
            "OrderedDict[str, bool]", conn.connection.info.setdefault(_INFO_KEY, OrderedDict())
        )
        key = hashlib.sha256(statement.encode()).hexdigest()[:24]
        if key not in seen:
            seen[key] = False  # first sight: run it as it is, remember it
            while len(seen) > 8 * MAX_PER_CONNECTION:
                seen.popitem(last=False)
            return statement, given
        name = f"tl_p_{key}"
        if not seen[key]:
            # with no values the driver sends the text as it is (no ``%%`` unescaping)
            numbered = (
                cast("str", convert_paramstyle("format", statement, values)[0])
                if values
                else statement
            )
            while sum(1 for v in seen.values() if v) >= MAX_PER_CONNECTION:
                oldest = next(k for k, v in seen.items() if v)
                cursor.execute(f"DEALLOCATE tl_p_{oldest}")
                del seen[oldest]
            cursor.execute(f"PREPARE {name} AS {numbered}")
            seen[key] = True
        seen.move_to_end(key)
        return (
            f"EXECUTE {name}({', '.join(t for t in texts if t)})" if texts else f"EXECUTE {name}"
        ), ()
