"""What reconfiguring a traveler would do (ADR-0070 d5, ADR-0040 d15). Writes nothing.

``plan`` is the one reading of it: the command runs it again and refuses unless its
``delta_hash`` is the one the actor was shown. It reads assignment lines, events, inspections and
linked records with no viewer, so that the answer is the same for everyone and a hidden assignment
still keeps its step.

A step with work, a gate result or a linked record (it is touched) or with an assignment line is
never removed. One that is touched or has an open line is never redefined, nor is one with any
line whose new definition has an inspection. Such a step is kept, and its line says in ``from``
where its definition comes from (``route_source.pinned_route``).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from typing import Any, Final

from sqlalchemy import Connection, text
from tl_core.routes import RouteDef, StepDef, configure_steps, route_hash
from tl_core.schema_provider import get_provider
from tl_core.subject_chain import is_long_traveler

from tl_mod_route import step_guards
from tl_mod_route.credit_source import traveler_fraction
from tl_mod_route.errors import (
    MSG_CANNOT_COMBINE,
    MSG_CANNOT_RECONFIGURE,
    OWNED_TRAVELER,
    RouteRuleError,
    RouteStateError,
)
from tl_mod_route.handlers.confirm import require_signed_before
from tl_mod_route.handlers.create import require_applies, require_record_type
from tl_mod_route.names import (
    ASSIGNMENT_LINE_TABLE,
    ASSIGNMENT_OPEN_STATES,
    CONFIRMED,
    DONE,
    IN_PROGRESS,
    INSPECTION_CANCELLED,
    INSPECTION_VERIFIED,
    OPEN,
    PASSING_RESULT,
    READY,
    STRICT,
    WAIVED,
)
from tl_mod_route.readiness import (
    InspectionFact,
    StepRow,
    TravelerRow,
    current_of,
    effective_states,
    linked_of,
    read_chains,
    views_of,
)
from tl_mod_route.route_source import (
    pinned_route,
    resolve_route,
    route_of,
    specs_for,
    split_package,
    step_def,
)
from tl_mod_route.subjects import subjects

#: Why a step is kept.
WORK: Final = "work"
ASSIGNMENT: Final = "assignment"
INSPECTION: Final = "inspection"
LINKED: Final = "linked"

_EVENTS_SQL = text("SELECT payload FROM events WHERE stream_id = :id AND event_type LIKE :kind")
#: Every step line of the traveler, of any assignment in any state.
_LINES_SQL = text(
    "SELECT l.step_key AS step_key, COALESCE(r.status, 'Offered') AS state "
    f"FROM {ASSIGNMENT_LINE_TABLE} l LEFT JOIN cur_core_record r ON r.id = l.assignment_id "
    "WHERE l.traveler_id = :id"
)


@dataclass(frozen=True)
class Kept:
    key: str
    reason: str  # ``work``, ``assignment``, ``inspection`` or ``linked``


@dataclass(frozen=True)
class QuantityMove:
    """A planned quantity that is not the one the traveler has now."""

    step_key: str
    before: str | None
    after: str | None
    unit: str | None  # of ``after``; of ``before`` when there is no ``after``


@dataclass(frozen=True)
class StepDifference:
    """Which parts of a changed step's definition differ."""

    step_key: str
    parts: list[str]


@dataclass(frozen=True)
class RouteChange:
    """Something of the whole route that is not as it was."""

    what: str  # ``title``, ``strictness``, ``commodity`` or ``subtype``
    before: str | None
    after: str | None


#: The parts a reader is told of, each with the keys of ``StepDef`` it stands for. A key that is in
#: none is told as ``other``.
_PARTS: Final = (
    ("name", ("name",)),
    ("instruction", ("instruction",)),
    ("unit", ("quantity",)),
    ("evidence", ("evidence",)),
    ("inspection", ("inspection",)),
    ("signature", ("sign",)),
    ("order", ("after", "gate")),
    ("credit", ("credit",)),
    ("condition", ("when",)),
)


def _parts(old: StepDef | None, new: StepDef) -> list[str]:
    was = {} if old is None else old.model_dump(mode="json")
    now = new.model_dump(mode="json")
    differs = {key for key in now if was.get(key) != now[key]}
    found = [name for name, keys in _PARTS if differs.intersection(keys)]
    if differs.difference(*(keys for _, keys in _PARTS)):
        found.append("other")
    return found


def _route_changes(old: RouteDef, new: RouteDef) -> tuple[RouteChange, ...]:
    pairs = (
        ("title", old.title, new.title),
        ("strictness", old.dial, new.dial),
        ("commodity", old.applies_to.commodity, new.applies_to.commodity),
        ("subtype", old.applies_to.subtype, new.applies_to.subtype),
    )
    return tuple(RouteChange(*pair) for pair in pairs if pair[1] != pair[2])


def _unit(step: StepDef | None) -> str | None:
    return None if step is None or step.quantity is None else step.quantity.unit


def _moves(
    old: RouteDef, new: RouteDef, before: Mapping[str, Any], lines: list[dict[str, Any]]
) -> tuple[QuantityMove, ...]:
    after = {str(line["key"]): line for line in lines}
    found: list[QuantityMove] = []
    for key in [*after, *(k for k in before if k not in after)]:
        was = before.get(key, {}).get("quantity_planned")
        now = after.get(key, {}).get("quantity_planned")
        was_unit = None if was is None else _unit(step_def(old, key))
        now_unit = None if now is None else _unit(step_def(new, key))
        if (was, was_unit) != (now, now_unit):
            found.append(QuantityMove(key, was, now, now_unit or was_unit))
    return tuple(found)


@dataclass(frozen=True)
class Plan:
    """A reconfiguration: the new pin, the step lines and what changes."""

    from_package: str
    from_version: int
    package: str
    route: RouteDef  # composed
    route_hash: str
    steps: list[dict[str, Any]]
    gate_inspections: dict[str, str]  # the stored ones that stay
    plan_inspections: tuple[str, ...]  # step keys
    cancel_inspections: tuple[str, ...]  # inspection ids
    cancel_seen: tuple[tuple[str, str | None], ...]  # the state and result of each of them
    added: tuple[str, ...]
    dropped: tuple[str, ...]
    changed: tuple[str, ...]
    kept: tuple[Kept, ...]
    earned_before: str | None
    earned_after: str | None
    completes: bool  # applying it completes the traveler
    quantities: tuple[QuantityMove, ...]
    differences: tuple[StepDifference, ...]  # one for each of ``changed``
    route_changes: tuple[RouteChange, ...]  # the hash holds them by both route hashes
    delta_hash: str


@dataclass(frozen=True)
class _Holds:
    """What holds each step of the traveler as it is."""

    work: set[str]
    lined: set[str]
    open: set[str]
    inspected: set[str]
    linked: set[str]

    def of(self, key: str, assigned: bool) -> str | None:
        """Why ``key`` stays as it is: it is touched, or ``assigned`` says its assignment lines
        count (the open ones, or for a removal any)."""
        if key in self.work:
            return WORK
        if assigned:
            return ASSIGNMENT
        if key in self.inspected:
            return INSPECTION
        return LINKED if key in self.linked else None


def _holds(conn: Connection, traveler: TravelerRow) -> _Holds:
    work: set[str] = set()
    for raw in conn.execute(_EVENTS_SQL, {"id": traveler.id, "kind": "Step.%"}).scalars():
        payload = json.loads(raw) if isinstance(raw, str | bytes) else raw
        work.add(str(payload["step_key"]))
    lined: set[str] = set()
    open_: set[str] = set()
    if step_guards.has_assignments():
        for line in conn.execute(_LINES_SQL, {"id": traveler.id}).mappings():
            lined.add(str(line["step_key"]))
            if line["state"] in ASSIGNMENT_OPEN_STATES:
                open_.add(str(line["step_key"]))
    chains = read_chains(conn, traveler.gate_inspections.values())
    inspected = {
        key
        for key, stored in traveler.gate_inspections.items()
        if any(link.result is not None for link in chains.get(stored, ()))
    }
    return _Holds(work, lined, open_, inspected, set(linked_of(conn, traveler)))


def target_package(scope: str, pinned: str) -> str:
    """The version of the ``pinned`` package in force for the scope, else the pinned one."""
    name, _ = split_package(pinned)
    for ref in get_provider().effective(scope).packages:
        if ref.name == name:
            return f"{name}@{ref.version}"
    return pinned


def _earned(conn: Connection, traveler: TravelerRow) -> str | None:
    figure = traveler_fraction(conn, traveler)
    return None if figure is None else str(figure.fraction)


def _completes(conn: Connection, traveler: TravelerRow) -> bool:
    """Whether every included step of ``traveler`` is confirmed or waived."""
    included = {str(s["key"]) for s in traveler.steps if s["included"]}
    views = views_of(conn, traveler, specs_for(route_of(traveler), included))
    return bool(views) and all(v.state in (CONFIRMED, WAIVED) for v in views)


def _require_no_lock(route: RouteDef, lines: list[dict[str, Any]], *, ordered: bool) -> None:
    """``MSG_CANNOT_COMBINE`` unless every included step can be done and confirmed. It walks the
    route with the functions that order a traveler: ``effective_states`` says what is ready,
    ``require_signed_before`` what may be confirmed; an inspection follows neither's order."""
    included = {str(line["key"]) for line in lines if line["included"]}
    specs = specs_for(route, included)
    inspected = {s.key for s in specs if s.inspection}
    states: dict[str, str] = {}
    moved = True
    while moved:
        moved = False
        rows = {key: StepRow(1, state) for key, state in states.items()}
        passed = InspectionFact(INSPECTION_VERIFIED, PASSING_RESULT)
        facts = {key: passed for key in states if key in inspected}
        views = effective_states(specs, rows, facts, False)
        for view in views:
            if view.state == READY:
                states[view.key] = CONFIRMED if view.key in inspected else DONE
                moved = True
            elif view.state == DONE:
                step = step_def(route, view.key)
                assert step is not None
                try:
                    require_signed_before(route, views, step, ordered=ordered)
                except RouteStateError:
                    continue
                states[view.key] = CONFIRMED
                moved = True
    if any(states.get(key) != CONFIRMED for key in included):
        raise RouteRuleError(MSG_CANNOT_COMBINE)


def plan(conn: Connection, traveler: TravelerRow, target_version: int) -> Plan:
    """What moving ``traveler`` (already read as the actor) to ``target_version`` of its route and
    to its subject's values of today would do. Raises; writes nothing."""
    if (
        traveler.status not in (OPEN, IN_PROGRESS)
        or traveler.subject_type in OWNED_TRAVELER
        or is_long_traveler(conn, traveler.id)
    ):
        raise RouteStateError(MSG_CANNOT_RECONFIGURE)
    package = target_package(traveler.scope, traveler.route_package)
    target = resolve_route(package, traveler.route_id, target_version)
    entry = subjects()[traveler.subject_type]
    require_record_type(target, traveler.subject_type)
    fields = entry.values(conn, traveler.subject_id)
    require_applies(target, entry, fields)
    old = route_of(traveler)
    quantity = None if entry.quantity_field is None else fields.get(entry.quantity_field)
    holds = _holds(conn, traveler)
    before = {str(s["key"]): s for s in traveler.steps}
    was = {key for key, line in before.items() if line.get("included")}
    replaced: set[str] = set()  # changed steps whose inspection is not the planned one
    added: list[str] = []
    dropped: list[str] = []
    changed: list[str] = []
    kept: list[Kept] = []

    def keep(key: str, why: str) -> dict[str, Any]:
        kept.append(Kept(key, why))
        line = before[key]
        origin = line.get("from") or [traveler.route_package, traveler.route_version]
        return {**line, "from": origin}

    def fresh(step: StepDef, included: bool, reason: str | None) -> dict[str, Any]:
        line: dict[str, Any] = {"key": step.key, "included": included, "reason": reason}
        if included and step.quantity is not None and quantity is not None:
            line["quantity_planned"] = str(quantity)
        return line

    lines: list[dict[str, Any]] = []
    configured = configure_steps(target, {**traveler.inputs, **fields})
    for config, step in zip(configured, target.steps, strict=True):
        key = step.key
        line = fresh(step, config.included, config.reason)
        if key not in was:
            if config.included:
                added.append(key)
        elif not config.included:
            if why := holds.of(key, key in holds.lined):
                line = keep(key, why)
            else:
                dropped.append(key)
        elif (defined := step_def(old, key)) != step:
            # a line that has ended still bars its people; an inspection would pass them by
            assigned = key in holds.open or (key in holds.lined and step.inspection is not None)
            if why := holds.of(key, assigned):
                line = keep(key, why)
            else:
                changed.append(key)
                if defined is None or defined.inspection != step.inspection:
                    replaced.add(key)
        elif holds.of(key, key in holds.open):
            line.pop("quantity_planned", None)
            if "quantity_planned" in before[key]:
                line["quantity_planned"] = before[key]["quantity_planned"]
        lines.append(line)

    present = {s.key for s in target.steps}
    earlier: list[str] = []
    for step in old.steps:
        key = step.key
        if key in was and key not in present:
            if why := holds.of(key, key in holds.lined):
                at = {line["key"]: i for i, line in enumerate(lines)}
                after = next((at[k] + 1 for k in reversed(earlier) if k in at), 0)
                lines.insert(after, keep(key, why))
            else:
                dropped.append(key)
        earlier.append(key)

    route = pinned_route(package, traveler.route_id, target_version, lines)
    # a looser dial would let work done under a strict one be waived
    if old.dial == STRICT and route.dial != STRICT:
        if any(holds.of(key, key in holds.open) for key in was):
            raise RouteRuleError(MSG_CANNOT_COMBINE)
    _require_no_lock(route, lines, ordered=entry.ordered)
    included = {line["key"] for line in lines if line["included"]}
    inspected = [s.key for s in route.steps if s.key in included and s.inspection is not None]
    gates = {
        k: v for k, v in traveler.gate_inspections.items() if k in inspected and k not in replaced
    }
    chains = read_chains(conn, traveler.gate_inspections.values())
    cancel = sorted(
        (
            link
            for stored, link in current_of(chains).items()
            if stored not in gates.values()
            and link.result is None
            and link.state != INSPECTION_CANCELLED
        ),
        key=lambda link: link.id,
    )
    digest = route_hash(route)
    moved = replace(
        traveler,
        route_package=package,
        route_version=target_version,
        route_hash=digest,
        steps=lines,
        gate_inspections=gates,
    )
    found = Plan(
        from_package=traveler.route_package,
        from_version=traveler.route_version,
        package=package,
        route=route,
        route_hash=digest,
        steps=lines,
        gate_inspections=gates,
        plan_inspections=tuple(k for k in inspected if k not in gates),
        cancel_inspections=tuple(link.id for link in cancel),
        cancel_seen=tuple((link.state, link.result) for link in cancel),
        added=tuple(added),
        dropped=tuple(dropped),
        changed=tuple(changed),
        kept=tuple(kept),
        earned_before=_earned(conn, traveler),
        earned_after=_earned(conn, moved),
        completes=_completes(conn, moved),
        quantities=_moves(old, route, before, lines),
        differences=tuple(
            StepDifference(key, _parts(step_def(old, key), step))
            for key in changed
            if (step := step_def(route, key)) is not None
        ),
        route_changes=_route_changes(old, route),
        delta_hash="",
    )
    return replace(found, delta_hash=_delta_hash(traveler, found))


def _delta_hash(traveler: TravelerRow, found: Plan) -> str:
    seen: Mapping[str, Any] = {
        "traveler": traveler.id,
        "from": [traveler.route_package, traveler.route_version, traveler.route_hash],
        "to": [found.package, found.route.version, found.route_hash],
        "inputs": traveler.inputs,
        "steps": found.steps,
        "added": found.added,
        "dropped": found.dropped,
        "changed": found.changed,
        "kept": [asdict(k) for k in found.kept],
        "plan": found.plan_inspections,
        "cancel": list(zip(found.cancel_inspections, found.cancel_seen, strict=False)),
        "completes": found.completes,
        "earned": [found.earned_before, found.earned_after],
        # what a quantity was is in neither route: another reconfigure can move it under a preview
        "quantities": [asdict(q) for q in found.quantities],
        "differences": [asdict(d) for d in found.differences],
    }
    canonical = json.dumps(seen, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
