"""Read views of travelers (P2-RT1 S4; ADR-0040 decisions 23 and 27; ADR-0016).

Every read takes keyword-only ``viewer=`` (default ``confidentiality.LOWEST``) and joins the hidden
filter before ``LIMIT`` and before counting: a traveler the viewer may not read is absent from a
list, not counted, and ``None`` in a detail, exactly as one that never existed. A traveler is
hidden with its scope item (its subject link, ``ModuleSpec.subjects``). Nothing here reads the
clock, and a list never asks a question for each row:
the page's travelers, steps, linked inspections and blocking
constraints are read in a fixed number of statements (at most five a call; a detail whose steps
cite a sheet or photos asks up to four more: the sheets, the files, the ledger facts when a step
has two recorders, and the fact positions when a cited sheet was ever returned) and the pure
``effective_states`` of S3 runs for each traveler.

A step's name, instruction and unit come from the route the traveler pinned (the package is read
once for the page and its hash must equal ``route_hash``); a traveler whose route no longer
resolves still reads, with the stored step states and the step key for a name.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any, Final

from sqlalchemy import Connection, bindparam, text
from sqlalchemy.engine import RowMapping
from sqlalchemy.sql.elements import TextClause
from tl_core import confidentiality
from tl_core.auth.module_roles import holder_for_actor
from tl_core.constraints.guard import OPEN_STATES, SEVERITY_BLOCKING
from tl_core.routes import RouteDef
from tl_core.subject_chain import is_issue_traveler

from tl_mod_route import readiness
from tl_mod_route.errors import RouteStateError
from tl_mod_route.handlers.attest import Attestation, attestation
from tl_mod_route.handlers.common import attempt_facts, facts_of
from tl_mod_route.names import (
    CONFIRMED,
    DONE,
    ISSUE,
    NOT_READY,
    OPEN,
    READY,
    SHEET_STANDS,
    START_PHASE,
    STEP_TABLE,
    SUBMISSION,
    TRAVELER_TABLE,
    VOID,
)
from tl_mod_route.route_source import read_pinned, specs_for, step_def

#: The most rows one list returns.
MAX_LIMIT: Final = 500
MSG_STATE: Final = "unknown traveler state"
STATES: Final = ("Open", "In progress", "Complete", "Closed", VOID)


@dataclass(frozen=True)
class TravelerRow:
    id: str  # the record id, for commands; no screen or line prints it
    key: str
    subject_id: str
    subject_key: str | None
    subject_title: str | None
    route_id: str
    route_version: int
    state: str
    location_ref: str | None
    route_package: str
    steps_total: int
    steps_confirmed: int


@dataclass(frozen=True)
class StepFormNeed:
    """The form a step is recorded with: the template's form code and version, and the photos."""

    form: str
    version: int
    min_photos: int


@dataclass(frozen=True)
class CitedSheet:
    """A check sheet a fact of the attempt cited, as the viewer may open it."""

    id: str
    key: str


@dataclass(frozen=True)
class Citation:
    """What one ``Step.Recorded`` fact cited."""

    fact_id: str
    submission_id: str | None
    file_ids: tuple[str, ...]


@dataclass(frozen=True)
class Cited:
    sheets: list[CitedSheet]
    files: int


@dataclass(frozen=True)
class StepRow:
    step_key: str
    name: str
    instruction: str
    attempt: int
    state: str  # the effective state (S3): ``ready`` is computed, never stored
    quantity: str | None
    quantity_planned: str | None
    unit: str | None
    done_at: str | None
    recorders: int  # how many accounts recorded it; never who
    disagrees: bool
    held_reason: str | None
    refused_reason: str | None
    assignment_key: str | None
    inspection_key: str | None
    evidence: StepFormNeed | None = None  # None too when the route does not load
    #: The sign code and counts, only in ``traveler_detail``, for a ``done`` signed step a code
    #: covers and no linked record holds. ``None`` too when the code cannot be worked out.
    attest: Attestation | None = None
    #: What the facts of this attempt cited, only in ``traveler_detail`` and only as the viewer
    #: reads it (``cited_evidence``). A hidden sheet or file is as if never cited.
    sheets: list[CitedSheet] = field(default_factory=list["CitedSheet"])  # in the order recorded
    files: int = 0  # the cited files the traveler's files list holds, each once


@dataclass(frozen=True)
class TravelerDetail:
    row: TravelerRow
    steps: list[StepRow]
    route_package: str
    route_hash: str
    version: int


@dataclass(frozen=True)
class TravelerPage:
    rows: list[TravelerRow]
    total: int


@dataclass(frozen=True)
class Pinned:
    """What the step reads need of a traveler: its pinned route and its configured step list."""

    id: str
    route_package: str
    route_id: str
    route_version: int
    route_hash: str
    steps: list[dict[str, Any]]
    gate_inspections: dict[str, str]
    subject_id: str
    subject_type: str


_FROM = (
    f"FROM {TRAVELER_TABLE} t JOIN cur_core_record r ON r.id = t.id "
    "LEFT JOIN cur_core_record sr ON sr.id = t.subject_id "
)
_COLUMNS = (
    "r.id, r.key, r.version, COALESCE(r.status, :open) AS state, t.subject_id, t.subject_type, "
    "sr.key AS subject_key, sr.title AS subject_title, t.route_package, t.route_id, "
    "t.route_version, t.route_hash, t.steps_json, t.gate_inspections_json, t.location_ref"
)
_STEPS_SQL = (
    "SELECT s.traveler_id, s.step_key, s.attempt, s.state, s.done_at, s.quantity, "
    "s.recorded_by_json, s.disagrees, s.held_reason, s.refused_reason, ar.key AS assignment_key, "
    "s.fact_event_ids_json, s.evidence_json "
    f"FROM {STEP_TABLE} s LEFT JOIN cur_core_record ar ON ar.id = s.assignment_id AND {{visible}} "
    "WHERE s.traveler_id IN :ids ORDER BY s.traveler_id, s.step_key, s.attempt"
)
_BLOCKED_SQL = text(
    "SELECT DISTINCT c.subject_id FROM cur_core_constraint c "
    "JOIN cur_core_record r ON r.id = c.id WHERE c.subject_id IN :ids AND c.phase = :phase "
    "AND c.severity = :blocking AND r.voided = :no "
    "AND COALESCE(r.status, :open) IN (:open, :assigned)"
).bindparams(bindparam("ids", expanding=True))


def _text(value: Any) -> str | None:
    return None if value is None else str(value)


def _pinned(raw: RowMapping) -> Pinned:
    return Pinned(
        id=str(raw["id"]),
        route_package=str(raw["route_package"]),
        route_id=str(raw["route_id"]),
        route_version=int(raw["route_version"]),
        route_hash=str(raw["route_hash"]),
        steps=list(readiness.parse_json(raw["steps_json"], [])),
        gate_inspections=dict(readiness.parse_json(raw["gate_inspections_json"], {})),
        subject_id=str(raw["subject_id"]),
        subject_type=str(raw["subject_type"]),
    )


def _route(pinned: Pinned) -> RouteDef | None:
    """The pinned route, or ``None`` when its package is gone or no longer gives the same hash."""
    return read_pinned(
        pinned.route_package,
        pinned.route_id,
        pinned.route_version,
        pinned.route_hash,
        pinned.steps,
    )


def _in_ids(statement: str) -> TextClause:
    """``statement`` with its ``:ids`` list parameter."""
    return text(statement).bindparams(bindparam("ids", expanding=True))


def cited_evidence(
    conn: Connection,
    traveler_id: str,
    cited: Mapping[str, Sequence[Citation]],
    *,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> dict[str, Cited]:
    """Per step key of ``cited`` (the facts of the attempt, oldest first), what ``viewer`` may
    open: the cited submissions that are readable, numbered and stand, not returned since the
    newest fact that cites them, and how many of the cited files are current files of the
    traveler. At most three statements for any number of steps, none when nothing is cited."""
    facts = [c for given in cited.values() for c in given]
    sheets = list({c.submission_id for c in facts if c.submission_id})
    files = list({i for c in facts for i in c.file_ids})
    keys: dict[str, str] = {}
    returned: dict[str, int] = {}  # sheet -> the position of its latest return
    at: dict[str, int] = {}  # fact -> its position
    if sheets:
        visible, extra = confidentiality.not_hidden_each("r.id", viewer)
        found = conn.execute(
            text(
                "SELECT r.id, r.key, (SELECT MAX(e.seq) FROM events e WHERE e.stream_id = r.id "
                "AND e.event_type = 'Submission.Returned') AS returned FROM cur_core_record r "
                "WHERE r.id IN :ids AND r.type = :type AND r.voided = :no "
                f"AND r.key IS NOT NULL AND r.status IN :standing AND {visible}"
            ).bindparams(bindparam("ids", expanding=True), bindparam("standing", expanding=True)),
            {"ids": sheets, "type": SUBMISSION, "no": False, "standing": SHEET_STANDS, **extra},
        )
        for sheet_id, key, seq in found:
            keys[str(sheet_id)] = str(key)
            if seq is not None:
                returned[str(sheet_id)] = int(seq)
    if returned:  # sent again since: was that after the fact?
        asked = [c.fact_id for c in facts if c.submission_id in returned]
        found = conn.execute(
            text("SELECT event_id, seq FROM events WHERE event_id IN :ids").bindparams(
                bindparam("ids", expanding=True)
            ),
            {"ids": asked},
        )
        at = {str(r[0]): int(r[1]) for r in found}
    listed: set[str] = set()
    if files:
        visible, extra = confidentiality.not_hidden_each("f.record_id", viewer)
        found = conn.execute(
            _in_ids(
                "SELECT f.file_id FROM cur_files f WHERE f.file_id IN :ids "
                "AND f.record_id = :traveler AND f.status = 'available' "
                f"AND f.superseded_by IS NULL AND {visible}"
            ),
            {"ids": files, "traveler": traveler_id, **extra},
        )
        listed = {str(r[0]) for r in found}
    out: dict[str, Cited] = {}
    for step_key, given in cited.items():
        newest = {c.submission_id: c.fact_id for c in given if c.submission_id}
        shown: dict[str, CitedSheet] = {}  # in the order recorded, without doubles
        for c in given:
            sheet = c.submission_id
            if sheet is None or sheet not in keys:
                continue
            if sheet in returned and returned[sheet] > at[newest[sheet]]:
                continue
            shown[sheet] = CitedSheet(sheet, keys[sheet])
        out[step_key] = Cited(
            sheets=list(shown.values()),
            files=len(listed.intersection(i for c in given for i in c.file_ids)),
        )
    return out


def _citations(
    conn: Connection,
    traveler_id: str,
    steps: Sequence[StepRow],
    latest: Mapping[str, Mapping[str, Any]],
) -> dict[str, list[Citation]]:
    """What each step's current attempt cited. One fact: the stored ``evidence_json``. More: the
    facts of the ledger, as the confirm reads them (``facts_of``), once for all those steps."""
    out: dict[str, list[Citation]] = {}
    several: list[StepRow] = []
    for step in steps:
        row = latest.get(f"{traveler_id}/{step.step_key}")
        if row is None:
            continue
        fact_ids = readiness.parse_json(row.get("fact_event_ids_json"), [])
        if len(fact_ids) > 1:
            several.append(step)
        elif fact_ids and row.get("evidence_json") is not None:
            given = readiness.parse_json(row.get("evidence_json"), {})
            sheet = given.get("submission_id")
            out[step.step_key] = [
                Citation(
                    str(fact_ids[0]),
                    None if not sheet else str(sheet),
                    tuple(str(i) for i in given.get("file_ids") or ()),
                )
            ]
    if several:
        facts = facts_of(conn, traveler_id)
        for step in several:
            out[step.step_key] = [
                Citation(f.event_id, f.submission_id, f.file_ids)
                for f in attempt_facts(facts, step.step_key, step.attempt)
            ]
    return out


def steps_of(
    conn: Connection,
    travelers: Sequence[Pinned],
    *,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> dict[str, list[StepRow]]:
    """The included steps of each traveler in file order, with their effective state.

    Three statements for any number of travelers (the stored steps with the key of the assignment,
    the linked inspections, the open blocking constraints) and one call of the blocker of each
    subject type that has one; the caller has already read each traveler as ``viewer``. An
    assignment or inspection the viewer may not read gives no key."""
    return _read_steps(conn, travelers, viewer)[0]


def _read_steps(
    conn: Connection, travelers: Sequence[Pinned], viewer: confidentiality.Viewer
) -> tuple[dict[str, list[StepRow]], dict[str, Collection[str]], dict[str, dict[str, Any]]]:
    """``steps_of``, with the steps a linked record holds by subject id and the newest stored
    attempt of each step by ``traveler id/step key``."""
    if not travelers:
        return {}, {}, {}
    ids = [t.id for t in travelers]
    visible, extra = confidentiality.not_hidden_each("ar.id", viewer)
    latest: dict[str, dict[str, Any]] = {}  # traveler id + step key -> the newest attempt
    steps_sql = _in_ids(_STEPS_SQL.format(visible=visible))
    for raw in conn.execute(steps_sql, {"ids": ids, **extra}).mappings():
        latest[f"{raw['traveler_id']}/{raw['step_key']}"] = dict(raw)  # ordered: last is newest
    inspection_ids = {i for t in travelers for i in t.gate_inspections.values()}
    visible, extra = confidentiality.not_hidden_each("i.id", viewer)
    current = readiness.current_of(readiness.read_chains(conn, inspection_ids, visible, extra))
    facts = {i: readiness.InspectionFact(c.state, c.result) for i, c in current.items()}
    keys = {i: c.key for i, c in current.items()}
    asked = {
        "ids": ids,
        "phase": START_PHASE,
        "blocking": SEVERITY_BLOCKING,
        "no": False,
        "open": OPEN_STATES[0],
        "assigned": OPEN_STATES[1],
    }
    blocked = {str(r[0]) for r in conn.execute(_BLOCKED_SQL, asked)}
    subject_ids: dict[str, list[str]] = {}
    for traveler in travelers:
        subject_ids.setdefault(traveler.subject_type, []).append(traveler.subject_id)
    linked: dict[str, Collection[str]] = {}
    for subject_type, asked_ids in subject_ids.items():
        linked.update(readiness.linked_steps(conn, subject_type, asked_ids))
    found_steps: dict[str, list[StepRow]] = {}
    for traveler in travelers:
        found_steps[traveler.id] = _steps_of_one(
            traveler,
            latest,
            facts,
            keys,
            traveler.id in blocked,
            linked.get(traveler.subject_id, ()),
        )
    return found_steps, linked, latest


def _with_evidence(
    conn: Connection,
    traveler_id: str,
    steps: list[StepRow],
    latest: Mapping[str, Mapping[str, Any]],
    viewer: confidentiality.Viewer,
) -> list[StepRow]:
    given = _citations(conn, traveler_id, steps, latest)
    found = cited_evidence(conn, traveler_id, given, viewer=viewer)
    return [
        replace(s, sheets=c.sheets, files=c.files)
        if (c := found.get(s.step_key)) is not None
        else s
        for s in steps
    ]


def _steps_of_one(
    traveler: Pinned,
    latest: Mapping[str, Mapping[str, Any]],
    facts: Mapping[str, readiness.InspectionFact],
    keys: Mapping[str, str | None],
    blocked: bool,
    linked: Collection[str],
) -> list[StepRow]:
    configured = {str(s["key"]): s for s in traveler.steps}
    included = [k for k, s in configured.items() if s.get("included")]
    route = _route(traveler)
    stored: dict[str, Mapping[str, Any]] = {
        k: row for k in included if (row := latest.get(f"{traveler.id}/{k}")) is not None
    }
    names: dict[str, tuple[str, str, str | None]] = {}
    needs: dict[str, StepFormNeed] = {}
    if route is not None:
        specs = specs_for(route, set(included))
        rows = {
            k: readiness.StepRow(int(r["attempt"]), str(r["state"]), bool(r["disagrees"]))
            for k, r in stored.items()
        }
        inspections = {k: facts[i] for k, i in traveler.gate_inspections.items() if i in facts}
        views = readiness.effective_states(specs, rows, inspections, blocked, linked)
        for step in route.steps:
            unit = None if step.quantity is None else step.quantity.unit
            names[step.key] = (step.name, step.instruction, unit)
            if step.evidence is not None:
                need = step.evidence
                needs[step.key] = StepFormNeed(need.form, need.version, need.min_photos)
    else:  # the route cannot be read: the stored states, in the order the traveler holds
        views = [
            readiness.StepView(
                key=k,
                attempt=int(stored[k]["attempt"]) if k in stored else 1,
                state=str(stored[k]["state"]) if k in stored else NOT_READY,
                stored=str(stored[k]["state"]) if k in stored else NOT_READY,
                why=None,
                disagrees=bool(stored[k]["disagrees"]) if k in stored else False,
            )
            for k in included
        ]
    out: list[StepRow] = []
    for view in views:
        row = stored.get(view.key, {})
        name, instruction, unit = names.get(view.key, (view.key, "", None))
        gate = traveler.gate_inspections.get(view.key)
        out.append(
            StepRow(
                step_key=view.key,
                name=name,
                instruction=instruction,
                attempt=view.attempt,
                state=view.state,
                quantity=_text(row.get("quantity")),
                quantity_planned=_text(configured[view.key].get("quantity_planned")),
                unit=unit,
                done_at=_text(row.get("done_at")),
                recorders=len(readiness.parse_json(row.get("recorded_by_json"), [])),
                disagrees=view.disagrees,
                held_reason=_text(row.get("held_reason")),
                refused_reason=_text(row.get("refused_reason")),
                assignment_key=_text(row.get("assignment_key")),
                inspection_key=None if gate is None else keys.get(gate),
                evidence=needs.get(view.key),
            )
        )
    return out


def _row(raw: RowMapping, steps: Sequence[StepRow]) -> TravelerRow:
    return TravelerRow(
        id=str(raw["id"]),
        key=str(raw["key"]),
        subject_id=str(raw["subject_id"]),
        subject_key=_text(raw["subject_key"]),
        subject_title=_text(raw["subject_title"]),
        route_id=str(raw["route_id"]),
        route_version=int(raw["route_version"]),
        state=str(raw["state"]),
        location_ref=_text(raw["location_ref"]),
        route_package=str(raw["route_package"]),
        steps_total=len(steps),
        steps_confirmed=sum(1 for s in steps if s.state == CONFIRMED),
    )


def traveler_list(
    conn: Connection,
    scope: str,
    *,
    state: str | None = None,
    subject_key: str | None = None,
    limit: int = 200,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> TravelerPage:
    """Visible travelers of ``scope`` by key; ``total`` counts the visible matches before
    ``limit`` (at most five statements). ``ValueError`` for a state that is not one. The traveler
    of an issue is in neither: the issue register shows it (ADR-0051; its detail still reads)."""
    if state is not None and state not in STATES:
        raise ValueError(MSG_STATE)
    if subject_key is not None and "\0" in subject_key:  # no key holds one; Postgres refuses it
        return TravelerPage(rows=[], total=0)
    params: dict[str, Any] = {
        "open": OPEN,
        "scope": scope,
        "no": False,
        "limit": max(1, min(int(limit), MAX_LIMIT)),
    }
    conds = ["r.scope = :scope", "r.voided = :no", "t.subject_type <> :issue"]
    params["issue"] = ISSUE
    if state is not None:
        conds.append("COALESCE(r.status, :open) = :state")
        params["state"] = state
    if subject_key is not None:
        conds.append("sr.key = :subject_key")
        params["subject_key"] = subject_key
    visible, extra = confidentiality.not_hidden("r.id", viewer)
    conds.append(visible)
    params.update(extra)
    where = " AND ".join(conds)
    total = conn.execute(text(f"SELECT COUNT(*) AS n {_FROM} WHERE {where}"), params).scalar_one()
    raws = (
        conn.execute(
            text(f"SELECT {_COLUMNS} {_FROM} WHERE {where} ORDER BY r.key, r.id LIMIT :limit"),
            params,
        )
        .mappings()
        .all()
    )
    steps = steps_of(conn, [_pinned(raw) for raw in raws], viewer=viewer)
    return TravelerPage(rows=[_row(raw, steps[str(raw["id"])]) for raw in raws], total=int(total))


def _with_codes(
    conn: Connection, pinned: Pinned, steps: list[StepRow], held: Collection[str]
) -> list[StepRow]:
    """``steps`` with the sign code of each one a signer may be shown now. A code that cannot be
    worked out is left out: the traveler still reads, and the confirm refuses."""
    route = _route(pinned)
    if route is None or all(s.state != DONE for s in steps):
        return steps
    found: list[StepRow] = []
    for row in steps:
        step = step_def(route, row.step_key)
        if row.state == DONE and step is not None and row.step_key not in held:
            try:
                code = attestation(conn, pinned.subject_type, pinned.subject_id, step)
            except RouteStateError:
                code = None
            row = replace(row, attest=code)
        found.append(row)
    return found


def traveler_detail(
    conn: Connection,
    scope: str,
    key: str,
    *,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
    codes: bool = True,
    cited: bool = True,
) -> TravelerDetail | None:
    """One traveler with its steps; ``None`` when it is absent, in another project or hidden.
    ``codes=False`` for a caller that shows no sign code, ``cited=False`` for one that shows no
    evidence: none is worked out."""
    if "\0" in key:  # no key holds one; Postgres refuses it
        return None
    visible, extra = confidentiality.not_hidden_each("r.id", viewer)
    statement = text(
        f"SELECT {_COLUMNS} {_FROM} WHERE r.scope = :scope AND r.key = :key AND r.voided = :no "
        f"AND {visible}"
    )
    raw = (
        conn.execute(statement, {"open": OPEN, "scope": scope, "key": key, "no": False, **extra})
        .mappings()
        .first()
    )
    if raw is None:
        return None
    pinned = _pinned(raw)
    read, held, latest = _read_steps(conn, [pinned], viewer)
    steps = read[pinned.id]
    if cited:
        steps = _with_evidence(conn, pinned.id, steps, latest, viewer)
    if codes:
        steps = _with_codes(conn, pinned, steps, held.get(pinned.subject_id, ()))
    return TravelerDetail(
        row=_row(raw, steps),
        steps=steps,
        route_package=pinned.route_package,
        route_hash=pinned.route_hash,
        version=int(raw["version"]),
    )


def traveler_detail_for(
    conn: Connection,
    scope: str,
    key: str,
    actor: str,
    *,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> TravelerDetail | None:
    """``traveler_detail`` as ``actor`` is answered. For an agent the traveler of an issue is
    missing too: issues are closed to agents (ADR-0051), and it carries the key and title of one.
    An agent gets no cited submission either: it holds no ``forms.read``. Every role a person can
    hold carries ``forms.view``."""
    found = traveler_detail(conn, scope, key, viewer=viewer)
    if found is None:
        return None
    # the kind is the account's: a dev token may name an agent after a person's account
    if not actor.startswith("agent:") and holder_for_actor(conn, actor).kind != "agent":
        return found
    if is_issue_traveler(conn, found.row.id):
        return None
    steps = [replace(s, sheets=[]) for s in found.steps]
    return replace(found, steps=steps)


def next_ready_step(
    conn: Connection,
    scope: str,
    key: str,
    *,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> StepRow | None:
    """The first ``ready`` step in file order; ``None`` when none is, or the traveler is absent,
    in another project or hidden."""
    found = traveler_detail(conn, scope, key, viewer=viewer, codes=False, cited=False)
    if found is None:
        return None
    return next((s for s in found.steps if s.state == READY), None)


__all__ = [
    "MAX_LIMIT",
    "Attestation",
    "Citation",
    "Cited",
    "CitedSheet",
    "Pinned",
    "StepFormNeed",
    "StepRow",
    "TravelerDetail",
    "TravelerPage",
    "TravelerRow",
    "cited_evidence",
    "next_ready_step",
    "steps_of",
    "traveler_detail",
    "traveler_list",
]
