"""The shown state of permits (``ModuleSpec.shown_states``): an Active permit whose validity has
ended, or has no end, reads Lapsed, by the rule of the permit log (``rules.effective_state``)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import Connection, bindparam, text

from tl_mod_permits import rules
from tl_mod_permits.names import ACTIVE, LAPSED, PERMIT_TABLE

_SQL = text(
    f"SELECT p.id, p.valid_until FROM {PERMIT_TABLE} p JOIN cur_core_record r ON r.id = p.id "
    f"WHERE p.id IN :ids AND r.voided = :no AND r.status = '{ACTIVE}'"
).bindparams(bindparam("ids", expanding=True))


def _when(value: object) -> datetime | None:
    if value is None:
        return None
    moment = datetime.fromisoformat(str(value))
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def shown_states(conn: Connection, record_ids: Sequence[str], now: datetime) -> dict[str, str]:
    """``{id: "Lapsed"}`` for the permits among ``record_ids`` that are stored Active, are not
    voided and are past their end at ``now``. The caller has applied the viewer's filter."""
    if not record_ids:  # an empty expanding bind is not typed on Postgres
        return {}
    rows = conn.execute(_SQL, {"ids": list(record_ids), "no": False}).all()
    return {
        str(row.id): LAPSED
        for row in rows
        if rules.effective_state(ACTIVE, _when(row.valid_until), now) == LAPSED
    }
