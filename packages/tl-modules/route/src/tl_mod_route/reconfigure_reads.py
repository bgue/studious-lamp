"""The two reads before a reconfigure (ADR-0070 d5): what it would do to one traveler, and which
travelers are behind. Neither writes.

Both read as the current viewer and take the class filter in the statement that selects travelers,
before any limit: a hidden traveler is absent, is not counted in a page and is never its ``next``.
The preview is ``reconfigure.plan``, the command's own reading, so its hash is the command's. No
answer holds a record id or a record's text; inspections are named by key.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from sqlalchemy import Connection, bindparam, text
from sqlalchemy.engine import RowMapping
from sqlalchemy.exc import NoResultFound
from tl_core import confidentiality
from tl_core.routes import RouteDef, configure_steps
from tl_core.services.errors import ServiceError

from tl_mod_route.errors import MSG_ROUTE_UNKNOWN, RouteRuleError
from tl_mod_route.names import (
    IN_PROGRESS,
    ISSUE,
    OPEN,
    SCOPE_ITEM,
    STEP_ADDED,
    SYSTEM,
    TRAVELER_TABLE,
)
from tl_mod_route.readiness import load_row, parse_json
from tl_mod_route.reconfigure import (
    QuantityMove,
    RouteChange,
    StepDifference,
    plan,
    target_package,
)
from tl_mod_route.route_source import composition, highest_version, read_pinned
from tl_mod_route.subjects import scope_item_values, subjects

#: The reasons a traveler is behind, in the order they are tried.
UNAVAILABLE: Final = "unavailable"
VERSION: Final = "version"
VALUES: Final = "values"
#: The most travelers one page of the due list examines.
MAX_DUE: Final = 100


@dataclass(frozen=True)
class KeptStep:
    step_key: str
    why: str  # ``work``, ``assignment``, ``inspection`` or ``linked``


@dataclass(frozen=True)
class ReconfigurationPreview:
    """What ``ReconfigureTraveler`` would do with this ``target_version`` and ``delta_hash``."""

    route_package: str
    target_version: int
    added: list[str]
    dropped: list[str]
    changed: list[str]
    kept: list[KeptStep]
    inspections_to_plan: list[str]  # step keys
    inspections_to_cancel: list[str]  # inspection keys
    earned_before: str | None
    earned_after: str | None
    #: Every included step is passed; a constraint may still refuse the command.
    completes: bool
    delta_hash: str
    quantities: list[QuantityMove] = field(default_factory=list[QuantityMove])
    differences: list[StepDifference] = field(default_factory=list[StepDifference])
    route_changes: list[RouteChange] = field(default_factory=list[RouteChange])


@dataclass(frozen=True)
class DueRow:
    key: str
    subject_key: str | None
    route_version: int
    why: str


@dataclass(frozen=True)
class DuePage:
    rows: list[DueRow]
    next: str | None  # the last traveler examined; ``None`` at the end


_ID_SQL = (
    f"SELECT t.id FROM {TRAVELER_TABLE} t JOIN cur_core_record r ON r.id = t.id "
    "WHERE r.scope = :scope AND r.key = :key AND r.voided = :no AND {visible}"
)
_KEYS_SQL = "SELECT key FROM cur_core_record r WHERE r.id IN :ids AND {visible} ORDER BY key"


def preview(
    conn: Connection, scope: str, key: str, target_version: int | None = None
) -> ReconfigurationPreview | None:
    """The plan for the traveler ``key``; ``None`` when it is absent, in another project or
    hidden. No ``target_version`` is the highest one of the route in the package the plan takes.
    Raises what the command would raise while planning."""
    if "\x00" in key:  # no key holds one, and Postgres refuses it as a parameter
        return None
    visible, extra = confidentiality.not_hidden_each("r.id")
    found = conn.execute(
        text(_ID_SQL.format(visible=visible)), {"scope": scope, "key": key, "no": False, **extra}
    ).scalar_one_or_none()
    traveler = None if found is None else load_row(conn, str(found))
    if traveler is None:
        return None
    if target_version is None:
        package = target_package(scope, traveler.route_package)
        target_version = highest_version(package, traveler.route_id)
        if target_version is None:
            raise RouteRuleError(MSG_ROUTE_UNKNOWN)
    delta = plan(conn, traveler, target_version)
    cancel: list[str] = []
    if delta.cancel_inspections:
        visible, extra = confidentiality.not_hidden_each("r.id")
        statement = text(_KEYS_SQL.format(visible=visible)).bindparams(
            bindparam("ids", expanding=True)
        )
        ids = list(delta.cancel_inspections)
        cancel = [str(k) for k in conn.execute(statement, {"ids": ids, **extra}).scalars()]
    return ReconfigurationPreview(
        route_package=delta.package,
        target_version=target_version,
        added=list(delta.added),
        dropped=list(delta.dropped),
        changed=list(delta.changed),
        kept=[KeptStep(k.key, k.reason) for k in delta.kept],
        inspections_to_plan=list(delta.plan_inspections),
        inspections_to_cancel=cancel,
        earned_before=delta.earned_before,
        earned_after=delta.earned_after,
        completes=delta.completes,
        delta_hash=delta.delta_hash,
        quantities=list(delta.quantities),
        differences=list(delta.differences),
        route_changes=list(delta.route_changes),
    )


# --- the due list --------------------------------------------------------------------------------

#: Open or In progress travelers that the route's own command may reconfigure: not of an issue or a
#: system, and not long (their subject names no record).
_DUE_FROM = (
    f"FROM {TRAVELER_TABLE} t JOIN cur_core_record r ON r.id = t.id "
    "LEFT JOIN cur_core_record sr ON sr.id = t.subject_id "
    "LEFT JOIN cur_core_subject ss ON ss.id = t.subject_id "
    "LEFT JOIN cur_core_record up ON up.id = ss.subject_id "
    "WHERE r.scope = :scope AND r.voided = :no AND COALESCE(r.status, :open) IN (:open, :working) "
    "AND t.subject_type NOT IN (:issue, :system) AND up.id IS NULL AND r.key > :after"
)
_DUE_COLUMNS = (
    "SELECT t.id, r.key, sr.key AS subject_key, t.subject_id, t.subject_type, t.route_package, "
    "t.route_id, t.route_version, t.route_hash, t.inputs_json, t.steps_json "
)
_ADDED_SQL = text(
    "SELECT stream_id, payload FROM events WHERE stream_id IN :ids AND event_type = :kind"
).bindparams(bindparam("ids", expanding=True))


def _added_steps(conn: Connection, ids: Sequence[str]) -> dict[str, set[str]]:
    """The step keys a ``Step.Added`` names, by traveler."""
    found: dict[str, set[str]] = {}
    for stream, raw in conn.execute(_ADDED_SQL, {"ids": list(ids), "kind": STEP_ADDED}):
        found.setdefault(str(stream), set()).add(str(parse_json(raw, {})["step_key"]))
    return found


def _values(conn: Connection, rows: Sequence[RowMapping]) -> dict[str, Mapping[str, Any] | None]:
    """The values of each subject now, by subject id; ``None`` where they cannot be read. Scope
    items are read together; a module's subject type answers one subject at a time."""
    found: dict[str, Mapping[str, Any] | None] = {}
    items = [str(r["subject_id"]) for r in rows if r["subject_type"] == SCOPE_ITEM]
    found.update(scope_item_values(conn, items))
    registry = subjects()
    for row in rows:
        subject = str(row["subject_id"])
        if subject in found:
            continue
        entry = registry.get(str(row["subject_type"]))
        try:
            found[subject] = None if entry is None else entry.values(conn, subject)
        except (ServiceError, NoResultFound):
            found[subject] = None
    return found


def _configured_differs(
    route: RouteDef, row: RowMapping, values: Mapping[str, Any], added: set[str]
) -> bool:
    """Whether the pinned route, configured with the values of now, includes other steps than the
    traveler does. A kept step (its line has ``from``) and a step added by hand do not count."""
    lines = {str(s["key"]): s for s in parse_json(row["steps_json"], [])}
    merged = {**parse_json(row["inputs_json"], {}), **values}
    return any(
        config.included != bool(lines[config.key]["included"])
        for config in configure_steps(route, merged)
        if config.key in lines and config.key not in added and not lines[config.key].get("from")
    )


def due(conn: Connection, scope: str, *, after: str | None = None, limit: int = 50) -> DuePage:
    """The travelers behind among the next ``limit`` the viewer reads, by key, after ``after``."""
    if after is not None and "\x00" in after:  # as above: no ``next`` was ever this
        return DuePage([], None)
    limit = max(1, min(limit, MAX_DUE))
    params: dict[str, Any] = {
        "scope": scope,
        "no": False,
        "open": OPEN,
        "working": IN_PROGRESS,
        "issue": ISSUE,
        "system": SYSTEM,
        "after": after or "",
    }
    visible, extra = confidentiality.not_hidden_for(conn, "t.id", _DUE_FROM, params)
    statement = text(f"{_DUE_COLUMNS} {_DUE_FROM} AND {visible} ORDER BY r.key LIMIT :n")
    read = conn.execute(statement, {**params, **extra, "n": limit + 1}).mappings().all()
    rows = read[:limit]
    more = str(rows[-1]["key"]) if len(read) > limit else None
    if not rows:
        return DuePage([], None)
    values = _values(conn, rows)
    added = _added_steps(conn, [str(r["id"]) for r in rows])
    newest: dict[tuple[str, str], tuple[str, int | None]] = {}
    routes: dict[tuple[str, str, int, str, str], RouteDef | None] = {}
    found: list[DueRow] = []
    for row in rows:
        package, route_id = str(row["route_package"]), str(row["route_id"])
        version, digest = int(row["route_version"]), str(row["route_hash"])
        lines = parse_json(row["steps_json"], [])
        cached = (package, route_id, version, digest, composition(lines))
        if cached not in routes:
            routes[cached] = read_pinned(package, route_id, version, digest, lines)
        if (package, route_id) not in newest:
            target = target_package(scope, package)
            newest[package, route_id] = (target, highest_version(target, route_id))
        target, highest = newest[package, route_id]
        route, fields = routes[cached], values[str(row["subject_id"])]
        why: str | None = None
        if route is None or fields is None:
            why = UNAVAILABLE
        elif target != package and highest is not None and highest > version:
            why = VERSION
        elif _configured_differs(route, row, fields, added.get(str(row["id"]), set())):
            why = VALUES
        if why is not None:
            subject_key = None if row["subject_key"] is None else str(row["subject_key"])
            found.append(DueRow(str(row["key"]), subject_key, version, why))
    return DuePage(found, more)
