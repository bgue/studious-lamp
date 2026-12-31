"""Read views of assignments (P2-RT1 S4; ADR-0040 decisions 23 and 27; ADR-0016).

Every read takes keyword-only ``viewer=`` (default ``confidentiality.LOWEST``) and joins the hidden
filter before ``LIMIT`` and before counting. An assignment is hidden with its traveler (hop one) and
so with the traveler's scope item (hop two); one with no traveler is its own subject. A hidden
assignment is absent from lists, not counted, and ``None`` in a detail. No read of
rows reads the clock (``my_work_today`` takes ``today``) or asks a question for each row: at most
five statements a call (the assignments, their lines, and the three reads of the step states).
``acts_of`` alone reads the site's day of now and the ledger: a crew once, and an assignment's own
events for a row that waits for the offerer or a controller.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Final

from sqlalchemy import Connection, bindparam, text
from sqlalchemy.engine import RowMapping
from tl_core import confidentiality
from tl_core.auth.access_words import table_word
from tl_core.auth.module_roles import effective_roles, holder_for_actor
from tl_mod_route import views as route_views

from tl_mod_assign import crew_set
from tl_mod_assign.names import (
    ACCEPTED,
    ASSIGNMENT_TABLE,
    CANCELLED,
    CONFIRMED,
    COUNTERED,
    CREW_KIND,
    CREW_MEMBER_TABLE,
    DECLINED,
    DONE,
    LINE_TABLE,
    MISSED,
    OFFERED,
    ON_SITE,
    ON_THE_WAY,
    PERSON,
    WORKING_STATES,
)

#: The most rows one list returns.
MAX_LIMIT: Final = 500
MSG_STATE: Final = "unknown assignment state"
MSG_DAY: Final = "a day is YYYY-MM-DD"
STATES: Final = (
    OFFERED,
    COUNTERED,
    DECLINED,
    ACCEPTED,
    ON_THE_WAY,
    ON_SITE,
    MISSED,
    DONE,
    CONFIRMED,
    CANCELLED,
)
#: The states of an assignment that still waits for someone.
OPEN_STATES: Final = (OFFERED, COUNTERED, *WORKING_STATES, DONE)


@dataclass(frozen=True)
class AssignmentRow:
    id: str  # the record id, for commands; no screen or line prints it
    key: str
    state: str
    assignee_id: str  # an account, or the record id of a crew: no screen or line prints that
    window_start: str
    window_end: str
    shift: str | None
    place: str | None
    traveler_key: str | None
    lines_total: int
    # with defaults, so the API's response schema gains them as additions
    assignee_kind: str = PERSON
    assignee_name: str = ""  # the account id text of a person; key and name of a crew


@dataclass(frozen=True)
class LineRow:
    line_no: int
    kind: str
    traveler_key: str | None
    step_key: str | None
    step_name: str | None
    step_state: str | None  # the effective state of the step (S3)
    text: str | None
    qty: str | None
    unit: str | None


@dataclass(frozen=True)
class AssignmentDetail:
    row: AssignmentRow
    lines: list[LineRow]
    offered_by: str
    accepted_at: str | None
    done_at: str | None
    confirmed_by: str | None
    confirmed_at: str | None
    cancel_reason: str | None
    version: int
    # with defaults, so the API's response schema gains them as additions
    decline_reason: str | None = None
    counter_start: str | None = None
    counter_end: str | None = None
    counter_shift: str | None = None
    counter_reason: str | None = None
    reassigned_from_key: str | None = None  # None too when the viewer may not read that one
    missed_reason: str | None = None
    on_the_way_at: str | None = None
    on_site_at: str | None = None


@dataclass(frozen=True)
class AssignmentPage:
    rows: list[AssignmentRow]
    total: int


_FROM = (
    f"FROM {ASSIGNMENT_TABLE} a JOIN cur_core_record r ON r.id = a.id "
    "LEFT JOIN cur_core_record tr ON tr.id = a.traveler_id AND {traveler_visible} "
    "LEFT JOIN cur_route_traveler t ON t.id = tr.id "
    "LEFT JOIN cur_core_record cr ON cr.id = a.assignee_id AND {crew_visible} "
    "LEFT JOIN cur_core_record rf ON rf.id = a.reassigned_from AND {from_visible} "
)
_COLUMNS = (
    "r.id, r.key, r.version, COALESCE(r.status, :offered) AS state, a.assignee_id, "
    "a.assignee_kind, cr.key AS crew_key, cr.title AS crew_name, "
    "a.window_start, a.window_end, a.shift, a.place, tr.key AS traveler_key, a.offered_by, "
    "a.accepted_at, a.done_at, a.confirmed_by, a.confirmed_at, a.cancel_reason, "
    "a.decline_reason, a.counter_start, a.counter_end, a.counter_shift, a.counter_reason, "
    "rf.key AS reassigned_from_key, a.missed_reason, a.on_the_way_at, a.on_site_at, "
    f"(SELECT COUNT(*) FROM {LINE_TABLE} n WHERE n.assignment_id = a.id) AS lines_total, "
    "t.id AS t_id, t.subject_id, t.subject_type, t.route_package, t.route_id, t.route_version, "
    "t.route_hash, t.steps_json, "
    "t.gate_inspections_json"
)
_LINES_SQL = text(
    f"SELECT assignment_id, line_no, kind, step_key, text, qty, unit FROM {LINE_TABLE} "
    "WHERE assignment_id IN :ids ORDER BY assignment_id, line_no"
).bindparams(bindparam("ids", expanding=True))


#: The acts of whoever the work is offered to (the foreman of a crew), by state.
_ASSIGNEE_ACTS: Final = {OFFERED: ("accept", "decline", "counter"), COUNTERED: ("decline",)}
#: The acts of whoever does the work (any member of a crew), by state.
_REPORT_ACTS: Final = {
    ACCEPTED: ("on_the_way", "on_site", "done"),
    ON_THE_WAY: ("on_site", "done"),
    ON_SITE: ("done",),
}
#: The states ``CancelAssignment`` takes: work on site is not cancelled.
_CANCELLABLE: Final = (OFFERED, COUNTERED, ACCEPTED, ON_THE_WAY, DONE)
#: The module role word that decides like the offerer (``handlers.life.CONTROLLER_WORD``).
_CONTROLLER: Final = "controller"
_OFFERED_BY_SQL = text(
    f"SELECT id, offered_by FROM {ASSIGNMENT_TABLE} WHERE id IN :ids"
).bindparams(bindparam("ids", expanding=True))


def _text(value: Any) -> str | None:
    return None if value is None else str(value)


def _name(raw: RowMapping) -> str:
    if str(raw["assignee_kind"]) != CREW_KIND:
        return str(raw["assignee_id"])
    return f"{raw['crew_key'] or ''} {raw['crew_name'] or ''}".strip()


def _row(raw: RowMapping) -> AssignmentRow:
    return AssignmentRow(
        id=str(raw["id"]),
        key=str(raw["key"]),
        state=str(raw["state"]),
        assignee_id=str(raw["assignee_id"]),
        assignee_kind=str(raw["assignee_kind"]),
        assignee_name=_name(raw),
        window_start=str(raw["window_start"]),
        window_end=str(raw["window_end"]),
        shift=_text(raw["shift"]),
        place=_text(raw["place"]),
        traveler_key=_text(raw["traveler_key"]),
        lines_total=int(raw["lines_total"]),
    )


def _day(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        raise ValueError(MSG_DAY) from None


def _filtered(
    viewer: confidentiality.Viewer, extra: Mapping[str, Any]
) -> tuple[str, dict[str, Any]]:
    """The join text of ``_FROM`` with the viewer's filter on the traveler key, and its parameters
    (an assignment shows the key of its traveler only when the viewer may read it)."""
    visible, found = confidentiality.not_hidden_each("tr.id", viewer)
    crew_visible, more = confidentiality.not_hidden_each("cr.id", viewer)
    from_visible, third = confidentiality.not_hidden_each("rf.id", viewer)
    source = _FROM.format(
        traveler_visible=visible, crew_visible=crew_visible, from_visible=from_visible
    )
    return source, {**found, **more, **third, **extra}


def _details(
    conn: Connection,
    heads: Sequence[RowMapping],
    *,
    viewer: confidentiality.Viewer,
) -> list[AssignmentDetail]:
    """The details of already read (visible) assignment rows: the lines in one statement, the
    step states of their travelers in three."""
    if not heads:
        return []
    lines_of: dict[str, list[RowMapping]] = {}
    for raw in conn.execute(_LINES_SQL, {"ids": [str(h["id"]) for h in heads]}).mappings():
        lines_of.setdefault(str(raw["assignment_id"]), []).append(raw)
    pinned = {
        str(h["t_id"]): route_views.Pinned(
            id=str(h["t_id"]),
            route_package=str(h["route_package"]),
            route_id=str(h["route_id"]),
            route_version=int(h["route_version"]),
            route_hash=str(h["route_hash"]),
            steps=list(_json(h["steps_json"], [])),
            gate_inspections=dict(_json(h["gate_inspections_json"], {})),
            subject_id=str(h["subject_id"]),
            subject_type=str(h["subject_type"]),
        )
        for h in heads
        if h["t_id"] is not None
    }
    steps = route_views.steps_of(conn, list(pinned.values()), viewer=viewer)
    details: list[AssignmentDetail] = []
    for head in heads:
        row = _row(head)
        traveler = None if head["t_id"] is None else str(head["t_id"])
        by_key = {} if traveler is None else {s.step_key: s for s in steps[traveler]}
        lines: list[LineRow] = []
        for raw in lines_of.get(row.id, []):
            step = by_key.get(str(raw["step_key"])) if raw["step_key"] is not None else None
            lines.append(
                LineRow(
                    line_no=int(raw["line_no"]),
                    kind=str(raw["kind"]),
                    traveler_key=row.traveler_key if raw["kind"] == "step" else None,
                    step_key=_text(raw["step_key"]),
                    step_name=None if step is None else step.name,
                    step_state=None if step is None else step.state,
                    text=_text(raw["text"]),
                    qty=_text(raw["qty"]),
                    unit=_text(raw["unit"]),
                )
            )
        details.append(
            AssignmentDetail(
                row=row,
                lines=lines,
                offered_by=str(head["offered_by"]),
                accepted_at=_text(head["accepted_at"]),
                done_at=_text(head["done_at"]),
                confirmed_by=_text(head["confirmed_by"]),
                confirmed_at=_text(head["confirmed_at"]),
                cancel_reason=_text(head["cancel_reason"]),
                version=int(head["version"]),
                decline_reason=_text(head["decline_reason"]),
                counter_start=_text(head["counter_start"]),
                counter_end=_text(head["counter_end"]),
                counter_shift=_text(head["counter_shift"]),
                counter_reason=_text(head["counter_reason"]),
                reassigned_from_key=_text(head["reassigned_from_key"]),
                missed_reason=_text(head["missed_reason"]),
                on_the_way_at=_text(head["on_the_way_at"]),
                on_site_at=_text(head["on_site_at"]),
            )
        )
    return details


def _json(value: Any, default: Any) -> Any:
    from tl_mod_route.readiness import parse_json

    return parse_json(value, default)


def assignment_list(
    conn: Connection,
    scope: str,
    *,
    state: str | None = None,
    assignee_id: str | None = None,
    on: str | None = None,
    limit: int = 200,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> AssignmentPage:
    """Visible assignments of ``scope`` by key; ``total`` counts the visible matches before
    ``limit`` (two statements). ``on`` is a day (``YYYY-MM-DD``) inside the window. ``ValueError``
    for a state that is not one or a day that is not a date."""
    if state is not None and state not in STATES:
        raise ValueError(MSG_STATE)
    if assignee_id is not None and "\0" in assignee_id:  # no id holds one; Postgres refuses it
        return AssignmentPage(rows=[], total=0)
    params: dict[str, Any] = {
        "offered": OFFERED,
        "scope": scope,
        "no": False,
        "limit": max(1, min(int(limit), MAX_LIMIT)),
    }
    conds = ["r.scope = :scope", "r.voided = :no"]
    if state is not None:
        conds.append("COALESCE(r.status, :offered) = :state")
        params["state"] = state
    if assignee_id is not None:
        conds.append("a.assignee_id = :assignee")
        params["assignee"] = assignee_id
    if on is not None:
        conds.append("a.window_start <= :on AND a.window_end >= :on")
        params["on"] = _day(on)
    visible, extra = confidentiality.not_hidden("r.id", viewer)
    conds.append(visible)
    params.update(extra)
    where = " AND ".join(conds)
    source, found = _filtered(viewer, params)
    total = conn.execute(text(f"SELECT COUNT(*) AS n {source} WHERE {where}"), found).scalar_one()
    raws = conn.execute(
        text(f"SELECT {_COLUMNS} {source} WHERE {where} ORDER BY r.key, r.id LIMIT :limit"), found
    ).mappings()
    return AssignmentPage(rows=[_row(raw) for raw in raws], total=int(total))


def assignment_detail(
    conn: Connection,
    scope: str,
    key: str,
    *,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> AssignmentDetail | None:
    """One assignment with its lines; ``None`` when it is absent, in another project or hidden
    (at most five statements)."""
    if "\0" in key:  # no key holds one; Postgres refuses it
        return None
    visible, extra = confidentiality.not_hidden_each("r.id", viewer)
    source, found = _filtered(
        viewer, {"offered": OFFERED, "scope": scope, "key": key, "no": False, **extra}
    )
    raw = (
        conn.execute(
            text(
                f"SELECT {_COLUMNS} {source} WHERE r.scope = :scope AND r.key = :key "
                f"AND r.voided = :no AND {visible}"
            ),
            found,
        )
        .mappings()
        .first()
    )
    if raw is None:
        return None
    return _details(conn, [raw], viewer=viewer)[0]


def my_work_today(
    conn: Connection,
    scope: str,
    assignee_id: str,
    today: str,
    *,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> list[AssignmentDetail]:
    """The open assignments (``OPEN_STATES``; never ``Declined`` or ``Missed``) of
    ``assignee_id`` whose window holds ``today`` (``YYYY-MM-DD``, a parameter: nothing here reads
    the clock), by window start then key; at most ``MAX_LIMIT`` of them, at most five statements.
    Those of a crew the account is in on that day are theirs too."""
    day = _day(today)
    visible, extra = confidentiality.not_hidden("r.id", viewer)
    source, found = _filtered(
        viewer,
        {
            "offered": OFFERED,
            "scope": scope,
            "no": False,
            "assignee": assignee_id,
            "day": day,
            "limit": MAX_LIMIT,
            **extra,
        },
    )
    states = ", ".join(f"'{s}'" for s in OPEN_STATES)  # names of this module, never input
    raws = (
        conn.execute(
            text(
                f"SELECT {_COLUMNS} {source} WHERE r.scope = :scope AND r.voided = :no "
                f"AND (a.assignee_id = :assignee OR (a.assignee_kind = '{CREW_KIND}' AND EXISTS ("
                f"SELECT 1 FROM {CREW_MEMBER_TABLE} m WHERE m.crew_id = a.assignee_id "
                "AND m.account = :assignee AND m.from_day <= :day "
                "AND (m.to_day IS NULL OR m.to_day >= :day)))) "
                f"AND COALESCE(r.status, :offered) IN ({states}) "
                f"AND a.window_start <= :day AND a.window_end >= :day AND {visible} "
                "ORDER BY a.window_start, r.key, r.id LIMIT :limit"
            ),
            found,
        )
        .mappings()
        .all()
    )
    return _details(conn, raws, viewer=viewer)


def working_steps(
    conn: Connection,
    scope: str,
    traveler_id: str,
    account: str,
    *,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> dict[str, str]:
    """By step key of ``traveler_id``, the key of the assignment being worked that ``account`` may
    record it under: their own, or that of a crew they are in today. Its window does not matter:
    work is also recorded before it and after it. One statement."""
    visible, extra = confidentiality.not_hidden("r.id", viewer)
    states = ", ".join(f"'{s}'" for s in WORKING_STATES)  # names of this module, never input
    raws = conn.execute(
        text(
            f"SELECT l.step_key, r.key FROM {LINE_TABLE} l "
            f"JOIN {ASSIGNMENT_TABLE} a ON a.id = l.assignment_id "
            "JOIN cur_core_record r ON r.id = a.id "
            f"WHERE l.kind = 'step' AND l.traveler_id = :traveler AND r.scope = :scope "
            f"AND r.voided = :no AND r.status IN ({states}) "
            f"AND (a.assignee_id = :account OR (a.assignee_kind = '{CREW_KIND}' AND EXISTS ("
            f"SELECT 1 FROM {CREW_MEMBER_TABLE} m WHERE m.crew_id = a.assignee_id "
            "AND m.account = :account AND m.from_day <= :day "
            "AND (m.to_day IS NULL OR m.to_day >= :day)))) "
            f"AND {visible} ORDER BY r.key DESC"
        ),
        {
            "traveler": traveler_id,
            "scope": scope,
            "no": False,
            "account": account,
            "day": crew_set.today(conn, scope),
            **extra,
        },
    )
    return {str(step): str(key) for step, key in raws}


def acts_of(
    conn: Connection, scope: str, rows: Sequence[AssignmentRow], actor: str
) -> dict[str, tuple[str, ...]]:
    """By key, what ``actor`` may do now with each of ``rows`` (already read as them); a row with
    no act is left out. Advisory: the command decides (an answer to a crew's proposal is also
    checked against the proposed days)."""
    day = crew_set.today(conn, scope)
    crews: dict[str, crew_set.CrewSpans] = {}  # each crew is folded once
    words: frozenset[str] | None = None

    def holds(word: str) -> bool:
        nonlocal words
        if words is None:  # one look at the roles, and only when a row asks
            holder = holder_for_actor(conn, actor)
            words = effective_roles(conn, holder, scope=scope, module="assign").words
        return word in words

    def awaits_decider(row: AssignmentRow) -> bool:
        return row.state == COUNTERED or (row.state in WORKING_STATES and day > row.window_end)

    asked = [row.id for row in rows if row.state in _CANCELLABLE or awaits_decider(row)]
    offerer: dict[str, str] = {}
    if asked:
        offerer = {str(i): str(who) for i, who in conn.execute(_OFFERED_BY_SQL, {"ids": asked})}
    found: dict[str, tuple[str, ...]] = {}
    for row in rows:
        acts: tuple[str, ...] = ()
        theirs = _ASSIGNEE_ACTS.get(row.state) or _REPORT_ACTS.get(row.state)
        if theirs is not None:
            if row.assignee_kind == PERSON:
                mine = row.assignee_id == actor
            else:
                if row.assignee_id not in crews:
                    crews[row.assignee_id] = crew_set.spans_of(conn, row.assignee_id)
                spans = crews[row.assignee_id]
                hears = row.state in _ASSIGNEE_ACTS  # the foreman's; reporting is any member's
                mine = actor in (spans.foreman_on(day) if hears else spans.members_on(day))
            acts = theirs if mine else ()
        if (
            row.id in offerer
            and holds(table_word("assign.offer"))
            and (offerer[row.id] == actor or holds(_CONTROLLER))
        ):
            # who the work bars may cancel it, not answer it or mark it missed
            if awaits_decider(row) and actor not in crew_set.refused_set(conn, row.id, crews=crews):
                acts += ("answer",) if row.state == COUNTERED else ("missed",)
            if row.state in _CANCELLABLE:
                acts += ("cancel",)
        if row.state in (DECLINED, MISSED, CANCELLED) and row.traveler_key:
            if holds(table_word("assign.offer")):
                acts = ("offer_again",)
        if acts:
            found[row.key] = acts
    return found


def open_step_keys(conn: Connection, scope: str, traveler_id: str) -> frozenset[str]:
    """The step keys of ``traveler_id`` on a line of an open assignment of ``scope``. No viewer:
    the caller has read the traveler, and such an assignment is hidden only with it."""
    states = ", ".join(f"'{s}'" for s in OPEN_STATES)  # names of this module, never input
    raws = conn.execute(
        text(
            f"SELECT l.step_key FROM {LINE_TABLE} l "
            f"JOIN {ASSIGNMENT_TABLE} a ON a.id = l.assignment_id "
            "JOIN cur_core_record r ON r.id = a.id "
            "WHERE l.kind = 'step' AND l.traveler_id = :traveler AND r.scope = :scope "
            f"AND r.voided = :no AND COALESCE(r.status, :offered) IN ({states})"
        ),
        {"traveler": traveler_id, "scope": scope, "no": False, "offered": OFFERED},
    )
    return frozenset(str(raw[0]) for raw in raws)


__all__ = [
    "MAX_LIMIT",
    "AssignmentDetail",
    "AssignmentPage",
    "AssignmentRow",
    "LineRow",
    "acts_of",
    "assignment_detail",
    "assignment_list",
    "my_work_today",
    "open_step_keys",
    "working_steps",
]
