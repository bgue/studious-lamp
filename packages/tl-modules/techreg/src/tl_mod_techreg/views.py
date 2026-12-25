"""The register's roll-up and inspection and test plan (P2-REGISTER S4b). Nothing is stored: each
is computed when it is read, as the current viewer. The access word is the caller's.

The class filter is in the SQL of every level of the walk under a parent, so an item the viewer may
not read is never fetched, counted or descended into; travelers come from ``live_step_states``,
which filters them the same way.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Final

from sqlalchemy import Connection, Row, bindparam, text
from tl_core import confidentiality
from tl_core.routes import RouteDef
from tl_core.services.errors import RecordNotFoundError
from tl_mod_route.names import CONFIRMED
from tl_mod_route.subject_reads import SubjectTraveler, live_step_states

from tl_mod_techreg.errors import MSG_ITEM, MSG_ITEM_TYPE
from tl_mod_techreg.names import ACTIVE, ITEM_TABLE
from tl_mod_techreg.rules import routes_in_force

#: The most parents one statement of the walk names.
BATCH: Final = 10_000
#: The most items whose travelers one read asks for: their gate inspections are named too, and
#: SQLite binds at most 32766 values in a statement.
TRAVELER_BATCH: Final = 5_000

_FROM = f"FROM {ITEM_TABLE} t JOIN cur_core_record r ON r.id = t.id WHERE "
_COLUMNS = "SELECT t.id, t.item_key, t.item_type, r.status, r.voided "
#: The parent and the items directly under it, in one statement.
_TOP = f"{_FROM}((t.scope = :scope AND t.id = :id) OR (t.scope = :scope AND t.parent_id = :id))"
_BELOW = f"{_FROM}t.scope = :scope AND t.parent_id IN :parents"


@dataclass(frozen=True)
class StepCount:
    key: str
    name: str
    confirmed: int
    total: int  # ``items`` less those whose traveler excludes the step


@dataclass(frozen=True)
class TypeRow:
    item_type: str
    items: int
    with_traveler: int
    steps: tuple[StepCount, ...]


@dataclass(frozen=True)
class Rollup:
    key: str
    item_type: str
    rows: tuple[TypeRow, ...]


@dataclass(frozen=True)
class ItpRow:
    step_key: str
    name: str
    point: str
    party: str
    checklist: str


def rollup(conn: Connection, scope: str, parent_id: str) -> Rollup:
    """The Active items at every depth under ``parent_id`` whose type has a route, by type, with the
    confirmed steps of their travelers. ``RecordNotFoundError`` (``MSG_ITEM``) when the parent is
    hidden, absent, voided out of the ledger or in another project."""
    found = _read(conn, _TOP, {"scope": scope, "id": parent_id})
    parent = next((row for row in found if row.id == parent_id), None)
    if parent is None or bool(parent.voided):
        raise RecordNotFoundError(MSG_ITEM)
    level = [row for row in found if row.id != parent_id]
    below: list[Row[Any]] = []
    while level:
        below += level
        ids = [str(row.id) for row in level]
        level = []
        for start in range(0, len(ids), BATCH):
            params = {"scope": scope, "parents": ids[start : start + BATCH]}
            level += _read(conn, _BELOW, params)
    routes = routes_in_force(scope)
    counted: dict[str, list[str]] = {}
    for row in below:
        active = not row.voided and (row.status or ACTIVE) == ACTIVE
        if active and routes.get(row.item_type) is not None:
            counted.setdefault(str(row.item_type), []).append(str(row.id))
    wanted = sorted(i for ids in counted.values() for i in ids)
    travelers: dict[str, SubjectTraveler] = {}
    for start in range(0, len(wanted), TRAVELER_BATCH):
        travelers.update(live_step_states(conn, wanted[start : start + TRAVELER_BATCH]))
    rows: list[TypeRow] = []
    for item_type, ids in sorted(counted.items()):
        route = routes[item_type]
        assert route is not None
        rows.append(_type_row(item_type, route, ids, travelers))
    return Rollup(str(parent.item_key), str(parent.item_type), tuple(rows))


def _read(conn: Connection, rows_sql: str, params: dict[str, Any]) -> list[Row[Any]]:
    """The rows of ``rows_sql`` the viewer may read."""
    clause, bound = confidentiality.not_hidden_for(conn, "t.id", rows_sql, params)
    statement = text(f"{_COLUMNS}{rows_sql} AND {clause}")
    for name, value in params.items():
        if isinstance(value, list):
            statement = statement.bindparams(bindparam(name, expanding=True))
    return list(conn.execute(statement, {**params, **bound}))


def _type_row(
    item_type: str,
    route: RouteDef,
    ids: Sequence[str],
    travelers: dict[str, SubjectTraveler],
) -> TypeRow:
    total = {step.key: 0 for step in route.steps}
    confirmed = dict(total)
    with_traveler = 0
    for item_id in ids:
        live = travelers.get(item_id)
        with_traveler += live is not None
        states = {} if live is None else {s.key: s.state for s in live.steps}
        for key in total:
            if live is None or key in live.planned:
                total[key] += 1
                confirmed[key] += states.get(key) == CONFIRMED
    steps = tuple(StepCount(s.key, s.name, confirmed[s.key], total[s.key]) for s in route.steps)
    return TypeRow(item_type, len(ids), with_traveler, steps)


def itp(conn: Connection, scope: str, item_type: str) -> tuple[ItpRow, ...]:
    """The inspection points of the route of ``item_type`` in the pack version in force, in route
    order: a pure function of the route (``conn`` is not read). Empty for a type without a route;
    ``RecordNotFoundError`` (``MSG_ITEM_TYPE``) for a type no adopted pack has."""
    routes = routes_in_force(scope)
    if item_type not in routes:
        raise RecordNotFoundError(MSG_ITEM_TYPE)
    route = routes[item_type]
    return tuple(
        ItpRow(
            step.key,
            step.name,
            step.inspection.point,
            step.inspection.party,
            step.inspection.checklist,
        )
        for step in (() if route is None else route.steps)
        if step.inspection is not None
    )
