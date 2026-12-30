"""The traveler as a source of earned progress, and the recompute a confirmation triggers.

Credit follows confirmation (P2-RT1 S5; ADR-0040 decision 20). For a scope item with exactly one
live traveler the earned fraction is the sum of the ``credit`` weights of its confirmed steps over
the sum of the weights of every included step that carries one. A step that is only ``done`` earns
nothing; a gate earns when its inspection is Verified with a passing result (the effective state
``confirmed``); a ``by_quantity`` step earns ``weight x min(1, confirmed / planned)`` and counts in
full when no quantity was planned. Exact ``Fraction``; the engine rounds once. Rows only: no viewer
is applied (the figure never depends on who asks), and a traveler whose route can no longer be
resolved answers ``None`` so the item falls back to the rules of credit.

``recompute_for_traveler`` is what the two confirm handlers call after ``Step.Confirmed``: the
package of the traveler's scope item, or of each scope item its subject feeds
(``sources.holders``), gets a fresh ``IWP.ProgressRecorded`` when the figure moved.

``subject_fractions`` is the same figure for many subjects at once, for a source that adds them up
(P2-REGISTER S7a). It reads with no viewer: its answer is for the engine only, never for a person.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import Final

from sqlalchemy import Connection, bindparam, text
from tl_core.ledger import Event
from tl_core.routes import RouteDef, route_hash
from tl_core.services.commands import Command
from tl_core.uow import UnitOfWork
from tl_mod_awp.handlers.progress import owner_iwp, record_progress
from tl_mod_awp.progress.engine import ScopeItemRow
from tl_mod_awp.progress.sources import SourceFigure, holders, register_source

from tl_mod_route.errors import RouteRuleError
from tl_mod_route.names import CONFIRMED, STEP_TABLE, TRAVELER_TABLE, VOID
from tl_mod_route.readiness import (
    InspectionFact,
    StepRow,
    StepSpec,
    TravelerRow,
    _base_state,  # pyright: ignore[reportPrivateUsage]
    current_of,
    load_row,
    parse_json,
    read_chains,
    views_of,
)
from tl_mod_route.route_source import resolve_route, route_of, specs_for

SOURCE_NAME: Final = "route.traveler"
#: Ids of one statement of ``subject_fractions``: under the parameter limit of both databases.
_ID_CHUNK: Final = 30_000

_LIVE_SQL = text(
    f"SELECT t.id FROM {TRAVELER_TABLE} t JOIN cur_core_record r ON r.id = t.id "
    "WHERE t.subject_id = :subject AND r.voided = :voided AND COALESCE(r.status, 'Open') <> :void "
    "ORDER BY t.id"
)
_LIVE_MANY_SQL = text(
    "SELECT t.id, t.subject_id, t.route_package, t.route_id, t.route_version, t.route_hash, "
    "t.steps_json, t.gate_inspections_json, s.step_key, s.attempt, s.state, s.quantity "
    f"FROM {TRAVELER_TABLE} t JOIN cur_core_record r ON r.id = t.id "
    f"LEFT JOIN {STEP_TABLE} s ON s.traveler_id = t.id "
    "WHERE t.subject_id IN :subjects AND r.voided = :voided "
    "AND COALESCE(r.status, 'Open') <> :void ORDER BY t.id, s.step_key, s.attempt"
).bindparams(bindparam("subjects", expanding=True))
_QUANTITY_SQL = text(
    f"SELECT step_key, attempt, quantity FROM {STEP_TABLE} WHERE traveler_id = :id"
)


def _decimal(value: object) -> Decimal | None:
    if value is None:
        return None
    try:
        found = Decimal(str(value))
    except InvalidOperation:
        return None
    return found if found.is_finite() else None


def _quantity_share(planned: object, confirmed: object) -> Fraction:
    """``min(1, confirmed / planned)`` of a step credited by quantity; 1 when none was planned."""
    plan = _decimal(planned)
    if plan is None or plan <= 0:
        return Fraction(1)
    done = _decimal(confirmed)
    if done is None or done <= 0:
        return Fraction(0)
    return min(Fraction(1), Fraction(done) / Fraction(plan))


def _earned(
    route: RouteDef,
    included: Collection[str],
    planned: Mapping[str, object],
    confirmed: Mapping[str, object],
) -> tuple[Fraction, tuple[str, ...]] | None:
    """``(fraction, names of the steps earned)`` of a traveler: ``confirmed`` maps each confirmed
    step key to its confirmed quantity. ``None`` when no included step carries credit."""
    credited = [s for s in route.steps if s.key in included and s.credit is not None]
    total = sum((Fraction(s.credit.weight) for s in credited if s.credit), Fraction(0))
    if not credited or total == 0:
        return None
    earned = Fraction(0)
    names: list[str] = []
    for step in credited:
        credit = step.credit
        if credit is None or step.key not in confirmed:
            continue
        share = Fraction(1)
        if credit.by_quantity:
            share = _quantity_share(planned.get(step.key), confirmed[step.key])
        earned += Fraction(credit.weight) * share
        names.append(step.name)
    return earned / total, tuple(names)


def traveler_fraction(conn: Connection, traveler: TravelerRow) -> SourceFigure | None:
    """The earned figure of one traveler, or ``None`` when no included step carries credit."""
    route = route_of(traveler)
    included = {str(s["key"]) for s in traveler.steps if s.get("included")}
    planned = {str(s["key"]): s.get("quantity_planned") for s in traveler.steps}
    views = views_of(conn, traveler, specs_for(route, included))
    quantities = {
        (str(r["step_key"]), int(r["attempt"])): r["quantity"]
        for r in conn.execute(_QUANTITY_SQL, {"id": traveler.id}).mappings()
    }
    confirmed = {v.key: quantities.get((v.key, v.attempt)) for v in views if v.state == CONFIRMED}
    found = _earned(route, included, planned, confirmed)
    if found is None:
        return None
    return SourceFigure(fraction=found[0], steps=found[1], source=SOURCE_NAME)


def _chunks(ids: Sequence[str]) -> Iterable[Sequence[str]]:
    return (ids[i : i + _ID_CHUNK] for i in range(0, len(ids), _ID_CHUNK))


def _pinned_route(pinned: tuple[str, str, int, str]) -> RouteDef | None:
    package, route_id, version, digest = pinned
    try:
        route = resolve_route(package, route_id, version)
    except RouteRuleError:
        return None
    return route if route_hash(route) == digest else None


def subject_fractions(conn: Connection, ids: Sequence[str]) -> dict[str, Fraction]:
    """The earned fraction of each subject among ``ids`` that has exactly one live traveler with
    credit on a route that still resolves; the others are absent. The arithmetic is
    ``traveler_fraction``'s. **No viewer is applied**: for a progress source only. Two statements
    for up to 30,000 subjects, whatever the number of travelers."""
    heads: dict[str, Mapping[str, object]] = {}
    rows: dict[str, dict[str, tuple[StepRow, object]]] = {}
    for chunk in _chunks(sorted(set(ids))):
        params = {"subjects": list(chunk), "voided": False, "void": VOID}
        for line in conn.execute(_LIVE_MANY_SQL, params).mappings():
            traveler = str(line["id"])
            heads[traveler] = dict(line)
            latest = rows.setdefault(traveler, {})
            if line["step_key"] is not None:  # ordered by attempt: the last one of a key stands
                row = StepRow(attempt=int(line["attempt"]), state=str(line["state"]))
                latest[str(line["step_key"])] = (row, line["quantity"])
    live: dict[str, list[str]] = {}
    for traveler, head in heads.items():
        live.setdefault(str(head["subject_id"]), []).append(traveler)
    one = {subject: found[0] for subject, found in live.items() if len(found) == 1}
    gates: dict[str, dict[str, str]] = {
        t: {str(k): str(v) for k, v in parse_json(heads[t]["gate_inspections_json"], {}).items()}
        for t in one.values()
    }
    facts: dict[str, InspectionFact] = {}
    for chunk in _chunks(sorted({i for found in gates.values() for i in found.values()})):
        current = current_of(read_chains(conn, chunk))
        facts.update({i: InspectionFact(c.state, c.result) for i, c in current.items()})
    routes: dict[tuple[str, str, int, str], RouteDef | None] = {}
    out: dict[str, Fraction] = {}
    for subject, traveler in one.items():
        head = heads[traveler]
        pinned = (
            str(head["route_package"]),
            str(head["route_id"]),
            int(str(head["route_version"])),
            str(head["route_hash"]),
        )
        if pinned not in routes:
            routes[pinned] = _pinned_route(pinned)
        route = routes[pinned]
        if route is None:
            continue
        lines = parse_json(head["steps_json"], [])
        included = {str(s["key"]) for s in lines if s.get("included")}
        planned = {str(s["key"]): s.get("quantity_planned") for s in lines}
        confirmed: dict[str, object] = {}
        for key in included:
            row, quantity = rows[traveler].get(key, (None, None))
            inspection = gates[traveler].get(key)
            fact = None if inspection is None else facts.get(inspection)
            spec = StepSpec(key, inspection=inspection is not None)
            if _base_state(spec, row, fact) == CONFIRMED:
                confirmed[key] = quantity
        found = _earned(route, included, planned, confirmed)
        if found is not None:
            out[subject] = found[0]
    return out


class TravelerSource:
    """``ProgressSource`` of the route module: a scope item with one live traveler is its."""

    name = SOURCE_NAME

    def takes(self, conn: Connection, scope_item_id: str) -> bool:
        """A live traveler on the scope item, with or without credit on its route."""
        params = {"subject": scope_item_id, "voided": False, "void": VOID}
        return conn.execute(_LIVE_SQL, params).first() is not None

    def item_fraction(self, conn: Connection, item: ScopeItemRow) -> SourceFigure | None:
        found = (
            conn.execute(_LIVE_SQL, {"subject": item.id, "voided": False, "void": VOID})
            .scalars()
            .all()
        )
        if len(found) != 1:
            return None
        traveler = load_row(conn, str(found[0]))
        if traveler is None:
            return None
        try:
            return traveler_fraction(conn, traveler)
        except RouteRuleError:
            return None  # the route is gone or changed: the rules of credit stand


TRAVELER_SOURCE: Final = TravelerSource()


def register() -> None:
    """Register the traveler as a progress source (idempotent: the name replaces itself)."""
    register_source(TRAVELER_SOURCE)


def recompute_scope_items(uow: UnitOfWork, cmd: Command, ids: Iterable[str]) -> list[Event]:
    """Record the figure of the package of each scope item among ``ids``, each package once; an
    event only where the figure moved."""
    packages: dict[str, None] = {}
    for scope_item in dict.fromkeys(ids):
        iwp_id = owner_iwp(uow, scope_item)
        if iwp_id is not None:
            packages[iwp_id] = None
    return [event for iwp_id in packages for event in record_progress(uow, cmd, iwp_id)]


def recompute_for_traveler(uow: UnitOfWork, cmd: Command, traveler_id: str) -> list[Event]:
    """Record the figure of the packages the traveler's subject counts in: its own when it is a
    scope item, and those of the scope items it feeds. Derived data: the scope-item moves write it
    the same way."""
    traveler = load_row(uow.conn(), traveler_id)
    if traveler is None:
        return []
    subject = traveler.subject_id
    return recompute_scope_items(uow, cmd, [subject, *holders(uow.conn(), subject)])


__all__ = [
    "SOURCE_NAME",
    "TRAVELER_SOURCE",
    "TravelerSource",
    "recompute_for_traveler",
    "recompute_scope_items",
    "register",
    "subject_fractions",
]
