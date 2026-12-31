"""What holds the certificate of a subsystem (ADR-0090 d5, d8, d9).

``checks_of`` computes it once; ``blockers`` turns it into the step keys the route holds, so a
table and a refusal cannot disagree.

Every read here is the lowest viewer's, whoever asks: a reader, a recorder, a signer and an agent
get one answer. A record that filter drops holds, and nothing about it leaves this module but that
one flag (``readable``): no id, key, type or number.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any, Final, NamedTuple

from sqlalchemy import Connection, bindparam, text
from tl_core import confidentiality
from tl_core.modules import ModuleHookError
from tl_mod_quality.api import OpenItems, open_category_a
from tl_mod_quality.handlers.issue_shown import form_changed
from tl_mod_quality.insp_rules import failed_questions
from tl_mod_route.handlers.common import Fact, attempt_facts, facts_of
from tl_mod_route.names import (
    CONFIRMED,
    DONE,
    SHEET_STANDS,
    STEP_RECORDED,
    SUBMISSION_TABLE,
    TEMPLATE_TABLE,
    WAIVED,
)
from tl_mod_route.route_source import step_def
from tl_mod_route.subject_reads import SubjectTraveler
from tl_schema.registry import PackageError

from tl_mod_completions import members as tagged
from tl_mod_completions.names import SYSTEM_TABLE

_LOWEST: Final = confidentiality.LOWEST
MSG_UNREAD: Final = "what holds the certificate cannot be read"
#: The member states whose ITRs are counted; ``no_route`` (a class without an ITR) is not.
COUNTED: Final = ("itrs", "due", "other_route", "ambiguous", "no_class")

_SYSTEMS = f"FROM {SYSTEM_TABLE} s JOIN cur_core_record r ON r.id = s.id WHERE s.id IN :ids"
#: A count over the links alone: it meets the members the filter drops and names none.
_LINKS = text(
    "SELECT to_id, COUNT(*) AS n FROM cur_links WHERE to_id IN :ids "
    "AND relation = 'belongs_to' AND source = 'module' AND status <> 'retracted' GROUP BY to_id"
).bindparams(bindparam("ids", expanding=True))
_SHEET = text(
    f"SELECT s.template_id, s.answers_json, r.status FROM {SUBMISSION_TABLE} s "
    "JOIN cur_core_record r ON r.id = s.id WHERE s.id = :id AND r.voided = :no"
)
_FIELDS = text(f"SELECT form_fields_json FROM {TEMPLATE_TABLE} WHERE id = :id")
# the check sheets of the ITR steps, for any number of travelers in a fixed number of statements
_RECORDS = text(
    "SELECT stream_id, event_id, seq, payload FROM events "
    "WHERE stream_id IN :ids AND event_type = :kind "
    "ORDER BY stream_id, stream_version"
).bindparams(bindparam("ids", expanding=True))
_STANDING = text(
    f"SELECT s.id, r.status FROM {SUBMISSION_TABLE} s JOIN cur_core_record r ON r.id = s.id "
    "WHERE s.id IN :ids AND r.voided = :no"
).bindparams(bindparam("ids", expanding=True))
_LAST_CHANGE = text(
    "SELECT stream_id, MAX(seq) AS seq FROM events WHERE stream_id IN :ids AND event_type IN "
    "('Submission.Submitted', 'Submission.Returned', 'Submission.Voided') GROUP BY stream_id"
).bindparams(bindparam("ids", expanding=True))


class Check(NamedTuple):
    name: str
    label: str
    ok: bool
    done: int | None = None  # a number of its own when ``total`` is ``None``
    total: int | None = None
    items: tuple[str, ...] = ()  # tag numbers or item keys that hold, all of them


LABELS: Final = {
    "readable": "Every tag and item can be checked",
    "tags": "Tags in the subsystem",
    "current": "Tags replaced or deleted",
    "itrs": "ITRs complete",
    "sheets": "Check sheets still stand",
    "category_a": "Category A items open",
    "walkdown": "Walkdown has no failed answer",
}
_Found = tuple[tuple[Check, ...], set[str]]  # the checks, and the step keys they hold


def checks_of(conn: Connection, system_ids: Sequence[str]) -> dict[str, tuple[Check, ...]]:
    """The checks of each subsystem, in a fixed order; a system (``kind``) has none. When
    ``readable`` does not hold, no check has a number or an item."""
    return {system: checks for system, (checks, _) in _assess(conn, system_ids)[0].items()}


def blockers(conn: Connection, system_ids: Sequence[str]) -> dict[str, set[str]]:
    """The signed steps of each subsystem's traveler while a check of it does not pass
    (``TravelerSubject.blockers``).

    A system the lowest viewer does not read cannot be checked, so every signed step of its
    traveler is held; the CURRENT viewer finds that traveler. ``ModuleHookError`` when that viewer
    does not get it either: its steps are unknown and "nothing holds" would be a guess. Only a
    person who reads the traveler asks, so the error tells nobody else that it exists."""
    found, unread = _assess(conn, system_ids)
    held = {system: keys for system, (_, keys) in found.items() if keys}
    own = tagged.travelers_of(conn, unread)
    if len(own) != len(unread):
        raise ModuleHookError(MSG_UNREAD)
    return held | {system: set(signed_steps(traveler)) for system, traveler in own.items()}


def _assess(conn: Connection, system_ids: Sequence[str]) -> tuple[dict[str, _Found], list[str]]:
    """The subsystems the lowest viewer reads, and the ids it does not."""
    with confidentiality.use_viewer(_LOWEST):
        asked = sorted(set(system_ids))
        read = systems_of(conn, asked)
        subsystems = [i for i, (_, kind) in read.items() if kind == "subsystem"]
        linked: dict[str, int] = {}
        for start in range(0, len(subsystems), tagged.BATCH):
            for row in conn.execute(_LINKS, {"ids": subsystems[start : start + tagged.BATCH]}):
                linked[str(row.to_id)] = int(row.n)
        joined = tagged.members_of(conn, subsystems)
        routes = {scope: _routes(scope) for scope in {read[i][0] for i in subsystems}}
        ids = [m.tag_id for found in joined.values() for m in found]
        tags = tagged.travelers_of(conn, ids)
        own = tagged.travelers_of(conn, subsystems)
        items = open_category_a(conn, subsystems, link_source="module", viewer=_LOWEST)
        found: dict[str, _Found] = {}
        for system in subsystems:
            in_force, members = routes[read[system][0]], joined[system]
            readable = (
                linked.get(system, 0) == len(members)
                and items[system].complete
                and in_force is not None
            )
            plan = tagged.planned(members, tags, in_force or {})
            found[system] = _subsystem(conn, plan, own.get(system), items[system], readable)
        return found, [i for i in asked if i not in read]


def systems_of(conn: Connection, ids: Sequence[str]) -> dict[str, tuple[str, str]]:
    """``(scope, kind)`` of each system the viewer reads."""
    found: dict[str, tuple[str, str]] = {}
    for start in range(0, len(ids), tagged.BATCH):
        params = {"ids": list(ids[start : start + tagged.BATCH])}
        clause, bound = confidentiality.not_hidden_for(conn, "r.id", _SYSTEMS, params)
        statement = text(f"SELECT r.id, r.scope, s.kind {_SYSTEMS} AND {clause}")
        statement = statement.bindparams(bindparam("ids", expanding=True))
        for row in conn.execute(statement, {**params, **bound}):
            found[str(row.id)] = (str(row.scope), str(row.kind))
    return found


def _routes(scope: str) -> tagged.Routes | None:
    """The ITR routes in force; ``None`` when a package of the scope cannot be read."""
    try:
        return tagged.itr_routes(scope, strict=True)
    except PackageError:
        return None


def _subsystem(
    conn: Connection,
    plan: Sequence[tagged.Planned],
    traveler: SubjectTraveler | None,
    items: OpenItems,
    readable: bool,
) -> _Found:
    ended = tuple(p.member.number for p in plan if p.state == "ended")
    counted = [p for p in plan if p.state in COUNTED]
    waiting = tuple(
        p.member.number for p in counted if p.state != "itrs" or not finished(p.traveler)
    )
    signed = [] if traveler is None else signed_steps(traveler)
    unsigned = [
        s for s in (traveler.steps if traveler else ()) if s.state == DONE and s.key in signed
    ]
    failed = False
    if traveler and unsigned:
        facts = facts_of(conn, traveler.traveler_id)
        failed = any(_failed(conn, attempt_facts(facts, s.key, s.attempt)) for s in unsigned)
    ended_sheets, sheets_read = _sheets(conn, counted)
    readable = readable and sheets_read
    keys = tuple(i.key for i in items.items)
    itrs_ok = not waiting and any(p.state == "itrs" for p in plan)
    values: dict[str, tuple[bool, int | None, int | None, tuple[str, ...]]] = {
        "readable": (readable, None, None, ()),
        "tags": (bool(plan), len(plan), None, ()),
        "current": (not ended, len(ended), None, ended),
        "itrs": (itrs_ok, len(counted) - len(waiting), len(counted), waiting),
        "sheets": (not ended_sheets, len(ended_sheets), None, ended_sheets),
        "category_a": (not keys, len(keys), None, keys),
        "walkdown": (not failed, None, None, ()),
    }
    checks = tuple(Check(name, LABELS[name], *value) for name, value in values.items())
    held = set[str]() if all(c.ok for c in checks) else set(signed)
    if not readable:
        checks = tuple(Check(c.name, c.label, c.ok) for c in checks)
    return checks, held


def _sheets(conn: Connection, counted: Sequence[tagged.Planned]) -> tuple[tuple[str, ...], bool]:
    """The tags with a confirmed step whose check sheet no longer stands (the newest fact of the
    attempt names it), and whether every such sheet can be read. A waived step and a step with no
    sheet are skipped (Q41)."""
    steps = [
        (p.member.number, p.traveler.traveler_id, s.key, s.attempt)
        for p in counted
        if p.traveler is not None
        for s in p.traveler.steps
        if s.state == CONFIRMED
    ]
    newest = newest_records(conn, [traveler for _, traveler, _, _ in steps])
    named = [
        (number, found.sheet, found.seq)
        for number, traveler, key, attempt in steps
        if (found := newest.get((traveler, key, attempt))) is not None and found.sheet is not None
    ]
    sheets = sorted({sheet for _, sheet, _ in named})
    if confidentiality.hidden_among(conn, sheets, _LOWEST):
        return (), False
    states = sheet_states(conn, sheets)
    ended = (
        number for number, sheet, seq in named if sheet_ended(*states.get(sheet, (None, 0)), seq)
    )
    return tuple(dict.fromkeys(ended)), True


class Recorded(NamedTuple):
    """The newest fact of an attempt, as the traveler's own stream holds it."""

    event_id: str
    seq: int
    sheet: str | None


def newest_records(
    conn: Connection, travelers: Sequence[str]
) -> dict[tuple[str, str, int], Recorded]:
    """``(traveler, step key, attempt)`` to its newest fact. The caller read each traveler."""
    newest: dict[tuple[str, str, int], Recorded] = {}
    for batch in _batches(sorted(set(travelers))):
        for row in conn.execute(_RECORDS, {"ids": batch, "kind": STEP_RECORDED}):
            body = row.payload
            body = json.loads(body) if isinstance(body, str | bytes) else body
            sheet = (body.get("evidence") or {}).get("submission_id")
            at = (str(row.stream_id), str(body["step_key"]), int(body["attempt"]))
            newest[at] = Recorded(str(row.event_id), int(row.seq), sheet)
    return newest


def sheet_states(conn: Connection, sheets: list[str]) -> dict[str, tuple[str | None, int]]:
    """Each sheet's status (``None``: voided) and the place of its last change in the ledger. The
    caller has asked the class filter of every sheet."""
    status: dict[str, str | None] = {}
    changed: dict[str, int] = {}
    for batch in _batches(sheets):
        for row in conn.execute(_STANDING, {"ids": batch, "no": False}):
            status[str(row.id)] = row.status
        for row in conn.execute(_LAST_CHANGE, {"ids": batch}):
            changed[str(row.stream_id)] = int(row.seq)
    return {sheet: (status.get(sheet), changed.get(sheet, 0)) for sheet in sheets}


def sheet_ended(status: str | None, changed: int, recorded: int) -> bool:
    """The sheet no longer stands, or changed (sent, returned, voided) after the fact."""
    return status not in SHEET_STANDS or changed > recorded


def _batches(ids: list[str]) -> list[list[str]]:
    return [ids[start : start + tagged.BATCH] for start in range(0, len(ids), tagged.BATCH)]


def finished(traveler: SubjectTraveler | None) -> bool:
    """Every step confirmed or waived, and the traveler read in full."""
    return (
        traveler is not None
        and traveler.complete
        and bool(traveler.steps)
        and all(s.state in (CONFIRMED, WAIVED) for s in traveler.steps)
    )


def signed_steps(traveler: SubjectTraveler) -> list[str]:
    """The included steps a signature is on: those its route gives a sign word, and every step
    when the route (or the step in it) no longer resolves. Never a key by name."""
    route = traveler.route
    return [
        s.key
        for s in traveler.steps
        if route is None or (step := step_def(route, s.key)) is None or step.sign
    ]


def _failed(conn: Connection, facts: Sequence[Fact]) -> bool:
    """Whether the newest fact of an attempt does not show a walkdown without a failed answer: it
    names no sheet, the sheet or its template cannot be read, the sheet stands returned or voided or
    was sent again since, or an answer fails."""
    sheet = facts[-1].submission_id if facts else None
    if sheet is None or confidentiality.hidden_among(conn, [sheet], _LOWEST):
        return True
    row = conn.execute(_SHEET, {"id": sheet, "no": False}).first()
    if row is None or row.status not in SHEET_STANDS:
        return True
    if confidentiality.hidden_among(conn, [str(row.template_id)], _LOWEST):
        return True
    fields = conn.execute(_FIELDS, {"id": row.template_id}).scalar_one_or_none()
    if fields is None or form_changed(conn, [facts[-1]]):
        return True
    return bool(failed_questions(_json(fields), _json(row.answers_json)))


def _json(value: Any) -> list[dict[str, Any]]:
    """A JSON column (SQLite gives text, Postgres a parsed value)."""
    return json.loads(value) if isinstance(value, str | bytes) else value
