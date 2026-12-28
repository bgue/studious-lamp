"""Readiness of the steps of a traveler (ADR-0040 decision 11).

``ready`` is never stored. ``effective_states`` is a pure function over plain values: the steps of
the route in file order, the stored row of each included step, the linked inspection of each step
that has one and whether an open blocking constraint of phase ``start`` holds the traveler.
``read_effective`` gathers those values with one query each and calls it.

A step that is not stored ``done``, ``confirmed``, ``held``, ``failed``, ``waived`` or ``void`` is
``ready`` when every ``after`` step is ``done``, ``confirmed`` or ``waived`` (an excluded one is not
part of the traveler and does not count), every earlier gate is ``confirmed`` or ``waived`` and
nothing blocks the traveler and the subject's module holds no linked record against the step
(``linked_steps``, ADR-0051 d4).
A step with an inspection takes its state from the inspection: ``done`` for a passing result that is
Done, ``confirmed`` for one that is Verified, ``failed`` for a result that does not pass. Only the
inspection's verify confirms a gate.

The traveler stores the id of the inspection it was made with. The step follows
``current_inspection`` of that one and every reinspection of it (P2-QUAL G1).
"""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Connection, bindparam, text
from tl_core import confidentiality
from tl_core.confidentiality import Viewer
from tl_core.constraints.guard import open_blocking
from tl_core.modules import ModuleHookError
from tl_core.services.errors import RecordNotFoundError

from tl_mod_route import subjects as subject_registry
from tl_mod_route.errors import MSG_UNKNOWN
from tl_mod_route.names import (
    CONFIRMED,
    DONE,
    FAILED,
    HELD,
    INSPECTION_CANCELLED,
    INSPECTION_DONE,
    INSPECTION_PLANNED,
    INSPECTION_TABLE,
    INSPECTION_VERIFIED,
    NOT_READY,
    PASSING_RESULT,
    READY,
    START_PHASE,
    STEP_TABLE,
    STEP_VOID,
    TRAVELER_TABLE,
    WAIVED,
)

#: Why a step that is not ready is not (``StepView.why``).
WHY_AFTER = "after"
WHY_GATE = "gate"
WHY_BLOCKED = "blocked"
WHY_INSPECTION_CANCELLED = "inspection_cancelled"
WHY_LINKED = "linked"
MSG_NO_SUBJECT_TYPE = "no module declares the subject type of a traveler"

_FIXED = frozenset({HELD, WAIVED, STEP_VOID})
_FINISHED = frozenset({DONE, CONFIRMED, WAIVED})
_PASSED = frozenset({CONFIRMED, WAIVED})  # what lets the steps behind a gate start


@dataclass(frozen=True)
class StepSpec:
    """One step of the route as the readiness rules need it (a plain value)."""

    key: str
    included: bool = True
    after: tuple[str, ...] = ()
    gate: bool = False
    inspection: bool = False


@dataclass(frozen=True)
class StepRow:
    """The stored row of the latest attempt of one step."""

    attempt: int
    state: str
    disagrees: bool = False


@dataclass(frozen=True)
class InspectionFact:
    """The linked inspection of a step: its workflow state and its result (``None`` before one)."""

    state: str
    result: str | None = None


@dataclass(frozen=True)
class InspectionLink:
    """One inspection of a gate's chain: the stored one or a reinspection of it."""

    id: str
    state: str
    result: str | None = None
    key: str | None = None


def current_inspection(stored_id: str, chain: Sequence[InspectionLink]) -> InspectionLink | None:
    """The inspection a gate step follows, of the stored one and all its reinspections:

    1. the oldest that is Verified with result ``accept`` (a passed gate never un-passes);
    2. else the newest (largest id) that is not Cancelled;
    3. else the stored one (``None`` when ``chain`` does not hold it)."""
    passed = [i for i in chain if i.state == INSPECTION_VERIFIED and i.result == PASSING_RESULT]
    if passed:
        return min(passed, key=lambda i: i.id)
    live = [i for i in chain if i.state != INSPECTION_CANCELLED]
    if live:
        return max(live, key=lambda i: i.id)
    return next((i for i in chain if i.id == stored_id), None)


@dataclass(frozen=True)
class StepView:
    """One included step as a reader sees it now."""

    key: str
    attempt: int
    state: str  # the effective state; ``ready`` appears here and in no table
    stored: str  # the stored state of the latest attempt
    why: str | None  # for a step that is ``not_ready``: ``after``, ``gate``, ``blocked``, ...
    disagrees: bool


def _base_state(spec: StepSpec, row: StepRow | None, inspection: InspectionFact | None) -> str:
    """The state before readiness: stored, or the inspection's for a step that has one."""
    stored = row.state if row is not None else NOT_READY
    if stored in _FIXED or not spec.inspection:
        return stored
    if inspection is None or inspection.state not in (INSPECTION_DONE, INSPECTION_VERIFIED):
        return NOT_READY
    if inspection.result != PASSING_RESULT:
        return FAILED
    return CONFIRMED if inspection.state == INSPECTION_VERIFIED else DONE


def effective_states(
    steps: Sequence[StepSpec],
    rows: Mapping[str, StepRow],
    inspections: Mapping[str, InspectionFact],
    blocked: bool,
    linked: Collection[str] = (),
) -> list[StepView]:
    """The included steps in file order with their effective state (see the module text)."""
    base = {s.key: _base_state(s, rows.get(s.key), inspections.get(s.key)) for s in steps}
    included = {s.key for s in steps if s.included}
    views: list[StepView] = []
    earlier_gates: list[str] = []
    for spec in steps:
        if not spec.included:
            continue
        row = rows.get(spec.key)
        state = base[spec.key]
        why: str | None = None
        if state == NOT_READY:
            found = inspections.get(spec.key)
            if found is not None and found.state == INSPECTION_CANCELLED:
                why = WHY_INSPECTION_CANCELLED
            else:
                why = _why_not(spec, base, included, earlier_gates, blocked, linked)
                if why is None:
                    state = READY
        views.append(
            StepView(
                key=spec.key,
                attempt=row.attempt if row is not None else 1,
                state=state,
                stored=row.state if row is not None else NOT_READY,
                why=why,
                disagrees=row.disagrees if row is not None else False,
            )
        )
        if spec.gate:
            earlier_gates.append(spec.key)
    return views


def _why_not(
    spec: StepSpec,
    base: Mapping[str, str],
    included: set[str],
    earlier_gates: Sequence[str],
    blocked: bool,
    linked: Collection[str],
) -> str | None:
    if any(k in included and base.get(k) not in _FINISHED for k in spec.after):
        return WHY_AFTER
    if any(base.get(k) not in _PASSED for k in earlier_gates):
        return WHY_GATE
    if blocked:
        return WHY_BLOCKED
    if spec.key in linked and not spec.inspection:
        return WHY_LINKED
    return None


# --- the reading side --------------------------------------------------------------------------

_TRAVELER_SQL = text(
    "SELECT t.id, t.scope, t.subject_id, t.subject_type, t.route_package, t.route_id, "
    "t.route_version, t.route_hash, t.inputs_json, t.steps_json, t.gate_inspections_json, "
    "t.activity_ref, t.location_ref, t.created_by, r.status AS status, r.voided AS voided, "
    "s.step_key AS s_key, s.attempt AS s_attempt, s.state AS s_state, "
    "s.disagrees AS s_disagrees "
    f"FROM {TRAVELER_TABLE} t JOIN cur_core_record r ON r.id = t.id "
    f"LEFT JOIN {STEP_TABLE} s ON s.traveler_id = t.id WHERE t.id = :id "
    "ORDER BY s.step_key, s.attempt"
)
#: Each stored id (``head``) with itself and every reinspection of it, however long the chain.
_CHAIN_SQL = (
    "WITH RECURSIVE chain(head, id) AS ("
    f"SELECT i.id, i.id FROM {INSPECTION_TABLE} i WHERE i.id IN :ids "
    f"UNION SELECT c.head, n.id FROM chain c JOIN {INSPECTION_TABLE} n "
    "ON n.reinspection_of_id = c.id) "
    "SELECT chain.head AS head, i.id AS id, r.key AS key, r.status AS status, "
    f"i.result AS result FROM chain JOIN {INSPECTION_TABLE} i ON i.id = chain.id "
    "JOIN cur_core_record r ON r.id = i.id WHERE {visible}"
)


@dataclass(frozen=True)
class TravelerRow:
    """The stored traveler, as the handlers read it."""

    id: str
    scope: str
    subject_id: str
    subject_type: str
    route_package: str
    route_id: str
    route_version: int
    route_hash: str
    inputs: dict[str, Any]
    steps: list[dict[str, Any]]
    gate_inspections: dict[str, str]
    activity_ref: str | None
    location_ref: str | None
    created_by: str
    status: str  # the workflow state (``Open`` while the envelope has none)
    voided: bool
    rows: dict[str, StepRow]  # the latest attempt of each included step


def parse_json(value: Any, default: Any) -> Any:
    """A JSON column as a value (SQLite gives text, Postgres a parsed value)."""
    if value is None:
        return default
    return json.loads(value) if isinstance(value, str | bytes) else value


def load_row(conn: Connection, traveler_id: str) -> TravelerRow | None:
    """The traveler and the latest attempt of each step in one query; ``None`` when absent."""
    found = conn.execute(_TRAVELER_SQL, {"id": traveler_id}).mappings().all()
    if not found:
        return None
    head = found[0]
    rows: dict[str, StepRow] = {}
    for line in found:  # ordered by step key, attempt: the last row of a key is the latest
        if line["s_key"] is not None:
            rows[str(line["s_key"])] = StepRow(
                attempt=int(line["s_attempt"]),
                state=str(line["s_state"]),
                disagrees=bool(line["s_disagrees"]),
            )
    return TravelerRow(
        id=str(head["id"]),
        scope=str(head["scope"]),
        subject_id=str(head["subject_id"]),
        subject_type=str(head["subject_type"]),
        route_package=str(head["route_package"]),
        route_id=str(head["route_id"]),
        route_version=int(head["route_version"]),
        route_hash=str(head["route_hash"]),
        inputs=dict(parse_json(head["inputs_json"], {})),
        steps=list(parse_json(head["steps_json"], [])),
        gate_inspections=dict(parse_json(head["gate_inspections_json"], {})),
        activity_ref=None if head["activity_ref"] is None else str(head["activity_ref"]),
        location_ref=None if head["location_ref"] is None else str(head["location_ref"]),
        created_by=str(head["created_by"]),
        status=str(head["status"] or "Open"),
        voided=bool(head["voided"]),
        rows=rows,
    )


def read_chains(
    conn: Connection,
    stored_ids: Collection[str],
    visible: str = "1 = 1",
    params: Mapping[str, Any] | None = None,
) -> dict[str, list[InspectionLink]]:
    """The chain of each stored inspection id, in one statement. ``visible`` is the caller's class
    filter on ``i.id``, with its ``params``; an id whose whole chain it drops has no entry."""
    if not stored_ids:
        return {}
    statement = text(_CHAIN_SQL.format(visible=visible)).bindparams(
        bindparam("ids", expanding=True)
    )
    found: dict[str, list[InspectionLink]] = {}
    bound = {"ids": sorted(set(stored_ids)), **(params or {})}
    for r in conn.execute(statement, bound).mappings():
        link = InspectionLink(
            str(r["id"]),
            str(r["status"] or INSPECTION_PLANNED),
            r["result"],
            None if r["key"] is None else str(r["key"]),
        )
        found.setdefault(str(r["head"]), []).append(link)
    return found


def current_of(chains: Mapping[str, Sequence[InspectionLink]]) -> dict[str, InspectionLink]:
    """``current_inspection`` of each chain that has one, by stored id."""
    return {
        head: found
        for head, chain in chains.items()
        if (found := current_inspection(head, chain)) is not None
    }


def inspection_facts(
    conn: Connection, gate_inspections: Mapping[str, str]
) -> dict[str, InspectionFact]:
    """The current inspection of each gate step, in one query."""
    found = current_of(read_chains(conn, gate_inspections.values()))
    return {
        k: InspectionFact(found[v].state, found[v].result)
        for k, v in gate_inspections.items()
        if v in found
    }


def linked_steps(
    conn: Connection, subject_type: str, subject_ids: Sequence[str]
) -> Mapping[str, Collection[str]]:
    """The step keys each subject's module holds back until a linked record is closed, asked once
    for all ``subject_ids`` of one type. A subject not in the answer waits for nothing.
    ``ModuleHookError`` for a type no module declares: what may hold it is unknown."""
    entry = subject_registry.subjects().get(subject_type)
    if entry is None:
        raise ModuleHookError(MSG_NO_SUBJECT_TYPE)
    if entry.blockers is None:
        return {}
    return entry.blockers(conn, subject_ids)


def linked_of(conn: Connection, traveler: TravelerRow) -> Collection[str]:
    """``linked_steps`` for one traveler."""
    found = linked_steps(conn, traveler.subject_type, [traveler.subject_id])
    return found.get(traveler.subject_id, ())


def views_of(conn: Connection, traveler: TravelerRow, specs: Sequence[StepSpec]) -> list[StepView]:
    """``effective_states`` for an already loaded traveler: two more queries, and the blocker of
    its subject type when it has one."""
    return effective_states(
        specs,
        traveler.rows,
        inspection_facts(conn, traveler.gate_inspections),
        bool(open_blocking(conn, traveler.id, START_PHASE)),
        linked_of(conn, traveler),
    )


def read_effective(
    conn: Connection, traveler_id: str, viewer: Viewer | None = None
) -> list[StepView]:
    """The included steps of a traveler with their effective state, as ``viewer`` reads them.

    Three queries: the traveler with its step rows, the linked inspections, the open blocking
    constraints of phase ``start``. ``RecordNotFoundError`` (``MSG_UNKNOWN``) when the traveler is
    hidden from the viewer or absent. The route comes from the schema provider (no query).
    """
    from tl_mod_route.route_source import specs_of

    if confidentiality.is_hidden(conn, traveler_id, viewer):
        raise RecordNotFoundError(MSG_UNKNOWN)
    traveler = load_row(conn, traveler_id)
    if traveler is None or traveler.voided:
        raise RecordNotFoundError(MSG_UNKNOWN)
    return views_of(conn, traveler, specs_of(traveler))
