"""What reconfiguring a traveler would do (ADR-0070 d5, ADR-0040 d15). Writes nothing.

``plan`` is the one reading of it: the command runs it again and refuses unless its
``delta_hash`` is the one the actor was shown. It reads assignment lines, events, inspections and
linked records with no viewer, so that the answer is the same for everyone and a hidden assignment
still keeps its step.

A step with work, an assignment line, a gate result or a linked record is never removed, and one
with work or an open line is never redefined: it is kept, and its line says in ``from`` where its
definition comes from (``route_source.pinned_route``).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from graphlib import CycleError, TopologicalSorter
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
from tl_mod_route.handlers.create import require_applies, require_record_type
from tl_mod_route.names import (
    ASSIGNMENT_LINE_TABLE,
    ASSIGNMENT_OPEN_STATES,
    IN_PROGRESS,
    INSPECTION_CANCELLED,
    OPEN,
)
from tl_mod_route.readiness import TravelerRow, current_of, linked_of, read_chains
from tl_mod_route.route_source import (
    pinned_route,
    resolve_route,
    route_of,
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
    added: tuple[str, ...]
    dropped: tuple[str, ...]
    changed: tuple[str, ...]
    kept: tuple[Kept, ...]
    earned_before: str | None
    earned_after: str | None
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
        """Why ``key`` is kept; ``assigned`` says whether its assignment lines count."""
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


def _target_package(traveler: TravelerRow) -> str:
    """The version of the pinned package in force for the scope, else the pinned one."""
    name, _ = split_package(traveler.route_package)
    for ref in get_provider().effective(traveler.scope).packages:
        if ref.name == name:
            return f"{name}@{ref.version}"
    return traveler.route_package


def _earned(conn: Connection, traveler: TravelerRow) -> str | None:
    figure = traveler_fraction(conn, traveler)
    return None if figure is None else str(figure.fraction)


def _require_no_cycle(route: RouteDef, lines: list[dict[str, Any]]) -> None:
    included = {line["key"] for line in lines if line["included"]}
    graph = {s.key: [a for a in s.after if a in included] for s in route.steps if s.key in included}
    try:
        TopologicalSorter(graph).prepare()
    except CycleError:
        raise RouteRuleError(MSG_CANNOT_COMBINE) from None


def plan(conn: Connection, traveler: TravelerRow, target_version: int) -> Plan:
    """What moving ``traveler`` (already read as the actor) to ``target_version`` of its route and
    to its subject's values of today would do. Raises; writes nothing."""
    if (
        traveler.status not in (OPEN, IN_PROGRESS)
        or traveler.subject_type in OWNED_TRAVELER
        or is_long_traveler(conn, traveler.id)
    ):
        raise RouteStateError(MSG_CANNOT_RECONFIGURE)
    package = _target_package(traveler)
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
        elif step_def(old, key) != step:
            # a line that has ended still bars its people; an inspection would pass them by
            assigned = key in holds.open or (key in holds.lined and step.inspection is not None)
            if key in holds.work or assigned:
                line = keep(key, WORK if key in holds.work else ASSIGNMENT)
            else:
                changed.append(key)
        elif key in holds.work or key in holds.open:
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
    _require_no_cycle(route, lines)
    included = {line["key"] for line in lines if line["included"]}
    inspected = [s.key for s in route.steps if s.key in included and s.inspection is not None]
    gates = {k: v for k, v in traveler.gate_inspections.items() if k in inspected}
    chains = read_chains(conn, traveler.gate_inspections.values())
    cancel = tuple(
        link.id
        for stored, link in current_of(chains).items()
        if stored not in gates.values()
        and link.result is None
        and link.state != INSPECTION_CANCELLED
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
        cancel_inspections=tuple(sorted(cancel)),
        added=tuple(added),
        dropped=tuple(dropped),
        changed=tuple(changed),
        kept=tuple(kept),
        earned_before=_earned(conn, traveler),
        earned_after=_earned(conn, moved),
        delta_hash="",
    )
    return replace(found, delta_hash=_delta_hash(traveler, found))


def _delta_hash(traveler: TravelerRow, found: Plan) -> str:
    seen: Mapping[str, Any] = {
        "from": [traveler.route_package, traveler.route_version, traveler.route_hash],
        "to": [found.package, found.route.version, found.route_hash],
        "inputs": traveler.inputs,
        "steps": found.steps,
        "added": found.added,
        "dropped": found.dropped,
        "changed": found.changed,
        "kept": [asdict(k) for k in found.kept],
        "plan": found.plan_inspections,
        "cancel": found.cancel_inspections,
        "earned": [found.earned_before, found.earned_after],
    }
    canonical = json.dumps(seen, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
