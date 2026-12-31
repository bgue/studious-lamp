"""The live traveler of each of many subjects, with the state of its steps (P2-REGISTER S3), and
whether a subject ever had confirmed work (``work_ever_confirmed``, every traveler of it).

A read for other modules' views and checks. The viewer's class filter is on the traveler rows in the
statement that selects them and again on the gate inspections; there is no way to turn it off, so a
hidden traveler is left out like one that never existed. At most four statements whatever the number
of subjects (two for a viewer who hides nothing).

No live traveler the viewer reads is left out: callers refuse acts on confirmed work, so a traveler
that dropped out would let them through. The steps come from the traveler's own row (the keys it
includes, and which have an inspection), not from its route, which may no longer resolve (a pack
version retired while travelers run on it).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from sqlalchemy import Connection, bindparam, text
from tl_core import confidentiality
from tl_core.routes import RouteDef

from tl_mod_route.names import (
    CONFIRMED,
    INSPECTION_TABLE,
    INSPECTION_VERIFIED,
    STEP_TABLE,
    TRAVELER_TABLE,
    VOID,
)
from tl_mod_route.readiness import (
    InspectionFact,
    InspectionLink,
    StepRow,
    StepSpec,
    _base_state,  # pyright: ignore[reportPrivateUsage]
    current_of,
    parse_json,
    read_chains,
)
from tl_mod_route.route_source import composition, read_pinned

#: Live as ``credit_source``: not voided and not Void.
_LIVE = (
    f"FROM {TRAVELER_TABLE} t JOIN cur_core_record r ON r.id = t.id "
    "WHERE t.subject_id IN :subjects AND r.voided = :voided "
    "AND COALESCE(r.status, 'Open') <> :void"
)
_SELECT = (
    "SELECT t.id, t.subject_id, t.route_package, t.route_id, t.route_version, t.route_hash, "
    "t.steps_json, t.gate_inspections_json, s.step_key, s.attempt, s.state, s.quantity "
)
#: The stored inspections, to choose the form of the class filter of their chains.
_INSPECTIONS = f"FROM {INSPECTION_TABLE} i JOIN cur_core_record r ON r.id = i.id WHERE i.id IN :ids"


@dataclass(frozen=True)
class StepNow:
    key: str
    state: str  # stored, or the inspection's for a step that has one (never ``ready``)
    attempt: int
    quantity: str | None


@dataclass(frozen=True)
class SubjectTraveler:
    traveler_id: str
    route: RouteDef | None  # ``None``: the pinned route no longer resolves to its hash
    steps: tuple[StepNow, ...]  # the included steps, in route order
    planned: Mapping[str, str | None]  # included step key to planned quantity
    #: ``False``: the stored steps or a step's inspection could not be read, so ``steps`` may say
    #: less than was done. A caller that refuses on done work refuses on this too.
    complete: bool = True
    package: str = ""  # ``name@version`` of the pinned route


def live_step_states(conn: Connection, subject_ids: Sequence[str]) -> dict[str, SubjectTraveler]:
    """The live traveler the current viewer reads of each subject that has one, by subject id."""
    subjects = sorted(set(subject_ids))
    if not subjects:
        return {}
    params = {"subjects": subjects, "voided": False, "void": VOID}
    clause, bound = confidentiality.not_hidden_for(conn, "t.id", _LIVE, params)
    joined = _LIVE.replace(
        " WHERE ", f" LEFT JOIN {STEP_TABLE} s ON s.traveler_id = t.id WHERE ", 1
    )
    statement = text(
        f"{_SELECT}{joined} AND {clause} ORDER BY t.id, s.step_key, s.attempt"
    ).bindparams(bindparam("subjects", expanding=True))
    heads: dict[str, Mapping[str, object]] = {}
    rows: dict[str, dict[str, tuple[StepRow, str | None]]] = {}
    for line in conn.execute(statement, {**params, **bound}).mappings():
        found = str(line["id"])
        heads[found] = dict(line)
        latest = rows.setdefault(found, {})
        if line["step_key"] is not None:  # ordered by attempt: the last one of a key stands
            quantity = None if line["quantity"] is None else str(line["quantity"])
            row = StepRow(attempt=int(line["attempt"]), state=str(line["state"]))
            latest[str(line["step_key"])] = (row, quantity)
    stored = {found: _stored(head) for found, head in heads.items()}
    chains = _inspections(
        conn, sorted({i for _, gates, _ in stored.values() for i in gates.values()})
    )
    facts = {i: InspectionFact(c.state, c.result) for i, c in current_of(chains).items()}
    routes: dict[tuple[str, str, int, str, str], RouteDef | None] = {}
    out: dict[str, SubjectTraveler] = {}
    for found, head in heads.items():
        pinned = (
            str(head["route_package"]),
            str(head["route_id"]),
            int(str(head["route_version"])),
            str(head["route_hash"]),
        )
        lines = _lines(head)
        cached = (*pinned, composition(lines))
        if cached not in routes:
            routes[cached] = read_pinned(*pinned, lines)
        planned, gates, complete = stored[found]
        # work or an inspection of a step that is not included: the stored steps are damaged
        complete = complete and (rows[found].keys() | gates.keys()) <= planned.keys()
        steps: list[StepNow] = []
        for key in planned:
            row, quantity = rows[found].get(key, (None, None))
            inspection = gates.get(key)
            fact = None if inspection is None else facts.get(inspection)
            complete = complete and (inspection is None or fact is not None)
            state = _base_state(StepSpec(key, inspection=inspection is not None), row, fact)
            steps.append(StepNow(key, state, 1 if row is None else row.attempt, quantity))
        out.setdefault(
            str(head["subject_id"]),
            SubjectTraveler(found, routes[cached], tuple(steps), planned, complete, pinned[0]),
        )
    return out


#: Every traveler of the subject, voided ones included.
_EVER = f"FROM {TRAVELER_TABLE} t WHERE t.subject_id = :subject"


@dataclass(frozen=True)
class WorkEver:
    #: An attempt of a step was confirmed, or a gate inspection (or a reinspection) was Verified.
    confirmed: bool
    #: ``False``: the stored steps or a gate inspection of a traveler could not be read.
    complete: bool


def work_ever_confirmed(conn: Connection, subject_id: str) -> WorkEver:
    """Whether any traveler of the subject the current viewer reads ever had confirmed work. A
    later attempt and the void of the traveler take nothing back (an attempt keeps its row)."""
    params = {"subject": subject_id}
    clause, bound = confidentiality.not_hidden_for(conn, "t.id", _EVER, params)
    joined = _EVER.replace(
        " WHERE ", f" LEFT JOIN {STEP_TABLE} s ON s.traveler_id = t.id WHERE ", 1
    )
    statement = text(
        "SELECT t.id, t.steps_json, t.gate_inspections_json, s.step_key, s.state "
        f"{joined} AND {clause}"
    )
    heads: dict[str, Mapping[str, object]] = {}
    worked: dict[str, set[str]] = {}  # traveler -> the step keys it has a row of
    confirmed = False
    for line in conn.execute(statement, {**params, **bound}).mappings():
        found = str(line["id"])
        heads[found] = dict(line)
        keys = worked.setdefault(found, set())
        if line["step_key"] is not None:
            keys.add(str(line["step_key"]))
            confirmed = confirmed or line["state"] == CONFIRMED
    stored = {found: _stored(head) for found, head in heads.items()}
    chains = _inspections(
        conn, sorted({i for _, gates, _ in stored.values() for i in gates.values()})
    )
    complete = True
    for found, (planned, gates, readable) in stored.items():
        complete = complete and readable and (worked[found] | gates.keys()) <= planned.keys()
        for inspection in gates.values():
            chain = chains.get(inspection, [])
            complete = complete and bool(chain)
            # any of the chain: a reinspection takes nothing back
            confirmed = confirmed or any(i.state == INSPECTION_VERIFIED for i in chain)
    return WorkEver(confirmed, complete)


def _stored(
    head: Mapping[str, object],
) -> tuple[dict[str, str | None], dict[str, str], bool]:
    """``(planned, gate inspections, complete)`` of a traveler's own row: the included step keys in
    route order with their planned quantity, and the step keys that have an inspection. A column
    that cannot be read gives nothing and ``complete`` false."""
    try:
        lines = list(parse_json(head["steps_json"], None))
        planned = {str(s["key"]): s.get("quantity_planned") for s in lines if s["included"]}
        gates = {str(k): str(v) for k, v in parse_json(head["gate_inspections_json"], None).items()}
    except (ValueError, TypeError, KeyError, AttributeError):
        return {}, {}, False
    return planned, gates, True


def _lines(head: Mapping[str, object]) -> list[Mapping[str, object]]:
    """The stored step lines; none when the column cannot be read (``_stored`` says so)."""
    try:
        return list(parse_json(head["steps_json"], []))
    except (ValueError, TypeError):
        return []


def _inspections(conn: Connection, ids: list[str]) -> dict[str, list[InspectionLink]]:
    """The chain of each inspection among ``ids``, as the viewer reads it."""
    if not ids:
        return {}
    params = {"ids": ids}
    clause, bound = confidentiality.not_hidden_for(conn, "i.id", _INSPECTIONS, params)
    return read_chains(conn, ids, clause, bound)
