"""The shown state of records whose stored state is out of date (ADR-0102).

A module names a hook per record type in ``ModuleSpec.shown_states``. A general read calls here
with the records it is about to give, all of them past the viewer's filter, and puts the answer in
the state field it already has. Nothing is stored. A read takes ``now`` as
``shown_state.utcnow()``, before it selects its rows.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime
from typing import Any, cast

from sqlalchemy import Connection
from sqlalchemy.exc import SQLAlchemyError

from tl_core.modules import ModuleHookError, ModuleSpec, load_modules
from tl_core.util import utcnow

CHUNK = 500

__all__ = ["apply", "apply_to_envelopes", "shown_states", "utcnow"]

Hook = Callable[[Connection, Sequence[str], datetime], "dict[str, str]"]


def _resolve(spec: ModuleSpec, record_type: str) -> Hook:
    package, _, attr = spec.shown_states[record_type].partition(":")
    own = f"tl_mod_{spec.name}"
    hook: Any = None
    if record_type in spec.record_types and (package == own or package.startswith(own + ".")):
        try:
            hook = getattr(importlib.import_module(package), attr)
        except Exception:
            hook = None
    if not callable(hook):
        raise ModuleHookError(f"module {spec.name!r}: hook 'shown_states' cannot be resolved")
    return cast("Hook", hook)


def shown_states(
    conn: Connection, records: Iterable[tuple[str, str]], now: datetime
) -> dict[str, str]:
    """``{id: shown state}`` for the ``(id, type)`` pairs whose stored state is out of date at
    ``now``. The ids must already be past the viewer's filter. With no hooked type among them
    nothing is imported and no statement runs. A ref that does not resolve and an error of the
    hook raise ``ModuleHookError`` with a fixed text: the cause may hold record data, and a
    ``ValueError`` of it would read as the caller's mistake. An error of the database is raised
    as it is."""
    by_type: dict[str, dict[str, None]] = {}
    for record_id, record_type in records:
        by_type.setdefault(record_type, {})[record_id] = None
    found: dict[str, str] = {}
    if not by_type:
        return found
    for spec in load_modules():
        for record_type in spec.shown_states:
            ids = list(by_type.get(record_type, ()))
            if not ids:
                continue
            hook = _resolve(spec, record_type)
            try:
                for start in range(0, len(ids), CHUNK):
                    found.update(hook(conn, ids[start : start + CHUNK], now))
            except SQLAlchemyError:
                raise
            except Exception as exc:
                raise ModuleHookError(f"module {spec.name!r}: hook 'shown_states' failed") from exc
    return found


def apply[Row](
    conn: Connection,
    rows: Iterable[Row],
    now: datetime,
    *,
    id_of: Callable[[Row], str],
    type_of: Callable[[Row], str],
    put: Callable[[Row, str], None],
) -> None:
    """``put`` the shown state on each of ``rows`` that has one, with one ``shown_states`` call."""
    listed = list(rows)
    found = shown_states(conn, ((id_of(row), type_of(row)) for row in listed), now)
    for row in listed:
        state = found.get(id_of(row))
        if state is not None:
            put(row, state)


def apply_to_envelopes(
    conn: Connection, envelopes: Iterable[dict[str, Any]], now: datetime
) -> None:
    """``apply`` for record envelopes: the shown state goes in ``status``."""
    apply(
        conn,
        envelopes,
        now,
        id_of=lambda row: row["id"],
        type_of=lambda row: row["type"],
        put=lambda row, state: row.update(status=state),
    )
