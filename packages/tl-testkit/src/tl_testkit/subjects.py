"""The stored subject (``cur_core_subject``, ADR-0041) of rows a test writes by hand."""

from __future__ import annotations

from collections.abc import Sequence
from types import SimpleNamespace
from typing import cast

from sqlalchemy import Connection, bindparam, text
from tl_core.ledger import Event
from tl_core.modules import load_modules
from tl_core.projection.subject import TABLE, RecordSubjectProjector

_CHUNK = 500


def fill_subjects(conn: Connection, ids: Sequence[str] | None = None) -> None:
    """Write the stored subject of hand-written records, from the declared columns, through the
    projector's own code. For rows a test writes by hand (``cur_core_record``, a module's table, a
    declared column): a test that can run the command runs the command.

    ``ids`` names the records written; ``None`` means every record. A named record that the test
    wrote without its module's row has no subject, and gets a row that says so; with ``None`` such
    a record is left without a row, as the product would leave it.
    """
    projector = RecordSubjectProjector(load_modules())
    query = "SELECT id, type FROM cur_core_record"
    if ids is None:
        found = [(str(r[0]), str(r[1])) for r in conn.execute(text(query))]
    else:
        named = text(f"{query} WHERE id IN :ids").bindparams(bindparam("ids", expanding=True))
        found = [
            (str(r[0]), str(r[1]))
            for start in range(0, len(ids), _CHUNK)
            for r in conn.execute(named, {"ids": list(ids[start : start + _CHUNK])})
        ]
    for record_id, record_type in found:
        created = SimpleNamespace(
            event_type="Record.Created", stream_id=record_id, payload={"record_type": record_type}
        )
        projector.apply(conn, cast("Event", created))
    projector._copy(conn, sorted(record_id for record_id, _ in found))  # pyright: ignore[reportPrivateUsage]
    if ids is None:
        return
    # A linked type with no module row (``apply`` waits for one): no subject. The type must still
    # be one the projector knows, so a record of an absent module's type stays without a row.
    missing = text(f"SELECT 1 FROM {TABLE} WHERE id = :id")
    none = text(f"INSERT INTO {TABLE} (id, subject_id) VALUES (:id, NULL)")
    for record_id, record_type in found:
        known = projector._known(conn, record_type)  # pyright: ignore[reportPrivateUsage]
        if known and conn.execute(missing, {"id": record_id}).first() is None:
            conn.execute(none, {"id": record_id})


__all__ = ["fill_subjects"]
