"""The computed tables of a subsystem's record page (ADR-0090 d7, d9).

``read_register`` calls ``system_sections`` after the system has passed the reader's filter, inside
``use_viewer`` of the reader. The tags and the signatures are the reader's own reads. What holds the
certificate is ``holds.checks_of`` and is never computed again here, so the page and the hold cannot
disagree. A table with no row is left out.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from typing import Any, Final

from sqlalchemy import Connection, bindparam, text
from tl_core import confidentiality, sitetime
from tl_core.kit.reads import KitSection
from tl_mod_engineering.names import TAG_TABLE
from tl_mod_quality.handlers.issue_shown import name_of, plain
from tl_mod_route.handlers.common import attempt_facts, facts_of
from tl_mod_route.names import CONFIRMED, STEP_CONFIRMED, STEP_WAIVED, WAIVED
from tl_mod_route.route_source import step_def
from tl_mod_route.subject_reads import live_step_states

from tl_mod_completions import attest, holds
from tl_mod_completions.members import Planned, plan_itrs
from tl_mod_completions.names import CERTIFICATE_WITHDRAWN, KIND_SUBSYSTEM

MAX_TAGS: Final = 200
MAX_ITEMS: Final = 20
TAGS_NOTE: Final = f"the first {MAX_TAGS} tags"
NO_NUMBER: Final = "n/a"
NO_CHANGE: Final = "no change"
CHANGED: Final = "changed since signing"
#: The rows of what a signature covered, with the count each of the first three shows.
_COVERED: Final = (
    ("Tags covered", "tags"),
    ("ITR steps verified", "itr_steps_confirmed"),
    ("ITR steps waived", "itr_steps_waived"),
)
_STATUS: Final = {
    "due": "ITRs not generated",
    "no_route": "no ITR for this class",
    "no_class": "no class",
    "other_route": "on another route",
    "ambiguous": "more than one ITR route",
    "ended": "replaced or deleted",
}

_WITHDRAWALS = text(
    "SELECT seq, actor, payload, recorded_at FROM events "
    "WHERE stream_id = :id AND event_type = :withdrawn ORDER BY seq"
)
_SIGNATURES = text(
    "SELECT seq, event_type, payload, recorded_at FROM events "
    "WHERE stream_id = :id AND event_type IN (:confirmed, :waived) ORDER BY seq"
)
#: Every member link the subsystem ever had, with the place of its ``Link.Added`` in the ledger.
_JOINED = (
    f"FROM cur_links l JOIN {TAG_TABLE} t ON t.id = l.from_id "
    "JOIN cur_core_record s ON s.id = l.to_id AND s.scope = l.scope "
    "JOIN events e ON e.stream_id = l.link_id AND e.stream_version = 1 "
    "WHERE l.to_id IN :systems AND l.relation = 'belongs_to' AND l.source = 'module'"
)


def system_sections(conn: Connection, scope: str, row: Mapping[str, Any]) -> list[KitSection]:
    """``row`` is the system's register row (``id``, ``kind``); a system (``kind``) has none."""
    if row["kind"] != KIND_SUBSYSTEM:
        return []
    system = str(row["id"])
    checks = holds.checks_of(conn, [system]).get(system)
    by_name = {c.name: c for c in checks or ()}
    made = (
        _tags(plan_itrs(conn, scope, system)),
        _before(checks),
        _certificate(conn, scope, system, by_name.get("category_a")),
    )
    return [section for section in made if section.rows]


def _tags(plan: Sequence[Planned]) -> KitSection:
    rows = tuple(
        (
            plain(p.member.number),
            plain(p.member.class_code or ""),
            _steps(p),
            status_of(p),
        )
        for p in plan[:MAX_TAGS]
    )
    note = TAGS_NOTE if len(plan) > MAX_TAGS else ""
    return KitSection("tags", "Tags", note, ("Tag", "Class", "ITR steps", "Status"), rows)


def status_of(planned: Planned) -> str:
    """The word for where a member tag's ITRs stand (the Tags table and ``tl report``)."""
    return _STATUS.get(planned.state) or (
        "complete" if holds.finished(planned.traveler) else "in progress"
    )


def _steps(planned: Planned) -> str:
    if planned.state != "itrs" or planned.traveler is None:
        return ""
    steps = planned.traveler.steps
    return f"{sum(s.state in (CONFIRMED, WAIVED) for s in steps)} of {len(steps)}"


def _before(checks: Sequence[holds.Check] | None) -> KitSection:
    """No entry: the lowest viewer does not read the subsystem, so only that is said."""
    if checks is None:
        checks = (holds.Check("readable", holds.LABELS["readable"], False),)
    rows = tuple(
        (c.label, "ok" if c.ok else "blocked", _count(c), _capped(c.items, ", "))
        for c in checks
        if c.name != "readable" or not c.ok
    )
    columns = ("Check", "State", "Count", "Items")
    return KitSection("before-mc", "Before mechanical completion", "", columns, rows)


def _count(check: holds.Check) -> str:
    if check.done is None:
        return NO_NUMBER
    return str(check.done) if check.total is None else f"{check.done} of {check.total}"


def _capped(names: Sequence[str], joint: str) -> str:
    shown = [plain(n) for n in names[:MAX_ITEMS]]
    if len(names) > MAX_ITEMS:
        shown.append(f"and {len(names) - MAX_ITEMS} more")
    return joint.join(shown)


def _certificate(
    conn: Connection, scope: str, system: str, open_a: holds.Check | None
) -> KitSection:
    """Per signed step of the live traveler the reader reads. A signature counts only while the step
    stands on it: an earlier attempt's is superseded (ADR-0090 d5) and is not shown. A withdrawal
    with no standing signature after it is said, with who, when and why."""
    traveler = live_step_states(conn, [system]).get(system)
    rows: list[tuple[str, str, str]] = []
    if traveler is not None:
        newest = _signatures(conn, traveler.traveler_id)
        stands = {s.key: s.attempt for s in traveler.steps if s.state in (CONFIRMED, WAIVED)}
        recorded = facts_of(conn, traveler.traveler_id)
        open_now = NO_NUMBER if open_a is None else _count(open_a)
        withdrawn = _withdrawals(conn, system)
        for key in holds.signed_steps(traveler):
            step = None if traveler.route is None else step_def(traveler.route, key)
            by, label, signer, on, changed = "", "Signed by", "", "", ""
            event, body = newest.get(key, (None, {}))
            since = 0  # the place of a standing signature in the ledger
            covered: list[tuple[str, str]] = []
            if event is not None and stands.get(key) == int(body["attempt"]):
                since = int(event.seq)
                facts = attempt_facts(recorded, key, int(body["attempt"]))
                by = ", ".join(
                    plain(name_of(conn, a)) for a in dict.fromkeys(f.recorded_by for f in facts)
                )
                waived = event.event_type == STEP_WAIVED
                label = "Waived by" if waived else label
                signer = plain(name_of(conn, str(body["waived_by" if waived else "confirmed_by"])))
                on = _day(conn, scope, event.recorded_at)
                changed = _changed(conn, system, int(event.seq))
                covered = _covered(conn, system, key, since, body.get("attest"), open_now)
            said = [("Recorded by", by), (label, signer), ("Signed on", on)]
            said += [("Changed since signing", changed), *covered, ("Open now", open_now)]
            gone = withdrawn.get(key)
            if gone is not None and int(gone[0].seq) > since:
                said += [
                    ("Withdrawn by", plain(name_of(conn, str(gone[0].actor)))),
                    ("Withdrawn on", _day(conn, scope, gone[0].recorded_at)),
                    ("Reason", plain(str(gone[1]["reason"]))),
                ]
            name = key if step is None else step.name
            rows.extend((name, fact, value) for fact, value in said)
    return KitSection("certificate", "Certificate", "", ("Step", "Fact", "Value"), tuple(rows))


def _covered(
    conn: Connection,
    system: str,
    key: str,
    since: int,
    kept: Mapping[str, Any] | None,
    open_now: str,
) -> list[tuple[str, str]]:
    """What the signature kept, and whether those records are the same now. ``n/a`` for all of it
    when the lowest viewer cannot check the subsystem; nothing for a step no code covers."""
    if kept is None:
        return []
    now = None if open_now == NO_NUMBER else attest.covered(conn, system, key, since)
    if now is None:
        return [(label, NO_NUMBER) for label, _ in _COVERED] + [("Records covered", NO_NUMBER)]
    same = NO_CHANGE if now["hash"] == kept["hash"] else CHANGED
    counts = [(label, str(kept["counts"][name])) for label, name in _COVERED]
    return [*counts, ("Records covered", same)]


def _day(conn: Connection, scope: str, recorded_at: object) -> str:
    return sitetime.site_day(conn, scope, datetime.fromisoformat(str(recorded_at))).isoformat()


def _withdrawals(conn: Connection, system: str) -> dict[str, tuple[Any, Mapping[str, Any]]]:
    """Step key to its newest withdrawal and that event's payload."""
    params = {"id": system, "withdrawn": CERTIFICATE_WITHDRAWN}
    return _by_step(conn.execute(_WITHDRAWALS, params))


def _by_step(events: Iterable[Any]) -> dict[str, tuple[Any, Mapping[str, Any]]]:
    newest: dict[str, tuple[Any, Mapping[str, Any]]] = {}
    for event in events:
        payload = event.payload
        body = json.loads(payload) if isinstance(payload, str | bytes) else payload
        newest[str(body["step_key"])] = (event, body)
    return newest


def _signatures(conn: Connection, traveler_id: str) -> dict[str, tuple[Any, Mapping[str, Any]]]:
    """Step key to its newest confirm or waiver event and that event's payload."""
    params = {"id": traveler_id, "confirmed": STEP_CONFIRMED, "waived": STEP_WAIVED}
    return _by_step(conn.execute(_SIGNATURES, params))


def _changed(conn: Connection, system: str, signed: int) -> str:
    """The tags put in and taken out after the event at ``signed`` (ledger order), as the reader."""
    params = {"systems": [system]}
    clause, bound = confidentiality.not_hidden_for(conn, "l.from_id", _JOINED, params)
    statement = text(
        f"SELECT t.number, l.status, l.last_seq, e.seq AS added {_JOINED} AND {clause} "
        "ORDER BY t.number, l.from_id"
    ).bindparams(bindparam("systems", expanding=True))
    added: dict[str, None] = {}
    removed: dict[str, None] = {}
    for link in conn.execute(statement, {**params, **bound}):
        if link.status != "retracted":
            if link.added > signed:
                added[str(link.number)] = None
        elif link.added < signed < link.last_seq:  # nothing follows a retraction
            removed[str(link.number)] = None
    said = [
        f"{word}: {_capped(tuple(found), ', ')}"
        for word, found in (("added", added), ("removed", removed))
        if found
    ]
    return "; ".join(said) or NO_CHANGE
