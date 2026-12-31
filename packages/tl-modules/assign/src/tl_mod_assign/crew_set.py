"""Who is in a crew, and whom an assignment bars (ADR-0070 decision 2 and its amendment of d2).

Everything here is folded from the ledger events of the crew and of the assignment, never from a
projection, and no viewer narrows it: a refusal built on it names nobody.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Any, Final

from sqlalchemy import Connection, text
from tl_core import sitetime
from tl_core.util import utcnow
from tl_mod_route.handlers.common import facts_of

from tl_mod_assign.names import (
    ASSIGNMENT_ACCEPTED,
    ASSIGNMENT_CANCELLED,
    ASSIGNMENT_COUNTER_ANSWERED,
    ASSIGNMENT_COUNTERED,
    ASSIGNMENT_DECLINED,
    ASSIGNMENT_DONE,
    ASSIGNMENT_MISSED,
    ASSIGNMENT_OFFERED,
    ASSIGNMENT_ON_SITE,
    ASSIGNMENT_ON_THE_WAY,
    CREW_DISBANDED_EVENT,
    CREW_FOREMAN_SET,
    CREW_MEMBER_ADDED,
    CREW_MEMBER_ENDED,
    LINE_STEP,
    PERSON,
)

#: Whether an offer withdrawn before anyone accepted it still bars whom it was offered to. An open
#: owner question; until it is answered it does.
WITHDRAWN_OFFER_BARS: Final = True

_EVENTS_SQL = text(
    "SELECT event_type, scope, payload FROM events WHERE stream_id = :id ORDER BY stream_version"
)


#: The events of an assignment that name who acted, and the field that names them.
_ACTOR_FIELDS: Final = {
    ASSIGNMENT_ACCEPTED: "accepted_by",
    ASSIGNMENT_DONE: "done_by",
    ASSIGNMENT_CANCELLED: "cancelled_by",
    ASSIGNMENT_DECLINED: "declined_by",
    ASSIGNMENT_MISSED: "missed_by",
    ASSIGNMENT_ON_THE_WAY: "marked_by",
    ASSIGNMENT_ON_SITE: "marked_by",
}


@dataclass(frozen=True)
class Span:
    account: str
    first: str
    last: str | None  # the last day in it; None while open

    def meets(self, first: str, last: str) -> bool:
        return self.first <= last and (self.last is None or self.last >= first)


@dataclass(frozen=True)
class CrewSpans:
    members: tuple[Span, ...] = ()
    foremen: tuple[Span, ...] = ()

    def members_on(self, day: str) -> frozenset[str]:
        return frozenset(s.account for s in self.members if s.meets(day, day))

    def foreman_on(self, day: str) -> frozenset[str]:
        """The foreman on ``day``: one account, or none."""
        return frozenset(s.account for s in self.foremen if s.meets(day, day))

    def anyone_within(self, first: str, last: str) -> frozenset[str]:
        """Every account that was a member or the foreman on any day of ``first`` to ``last``."""
        return frozenset(s.account for s in (*self.members, *self.foremen) if s.meets(first, last))


def today(conn: Connection, scope: str, now: datetime | None = None) -> str:
    """The day on the project's site now, or at ``now`` (the moment an event is stamped with)."""
    return sitetime.site_day(conn, scope, utcnow() if now is None else now).isoformat()


def _events(conn: Connection, stream_id: str) -> Iterable[tuple[str, str, dict[str, Any]]]:
    for row in conn.execute(_EVENTS_SQL, {"id": stream_id}):
        raw = row.payload
        payload = json.loads(raw) if isinstance(raw, str | bytes) else raw
        yield str(row.event_type), str(row.scope), dict(payload)


def _day_before(day: str) -> str:
    return (date.fromisoformat(day) - timedelta(days=1)).isoformat()


def _until(span: Span, day: str) -> Span:
    """``span`` ending on ``day`` at the latest."""
    return span if span.last is not None and span.last <= day else replace(span, last=day)


def spans_of(conn: Connection, crew_id: str) -> CrewSpans:
    """The spans of a crew, folded from its events; a span that covers no day is no span."""
    members: list[Span] = []
    foremen: list[Span] = []
    for kind, _, payload in _events(conn, crew_id):
        if kind == CREW_MEMBER_ADDED:
            members.append(Span(payload["account_id"], payload["from_day"], None))
        elif kind == CREW_MEMBER_ENDED:
            account, day = payload["account_id"], payload["to_day"]
            members = [
                replace(s, last=day) if s.account == account and s.meets(day, day) else s
                for s in members
            ]
        elif kind == CREW_FOREMAN_SET:
            day = payload["from_day"]
            foremen = [_until(s, _day_before(day)) for s in foremen if s.first < day]
            foremen.append(Span(payload["account_id"], day, None))
        elif kind == CREW_DISBANDED_EVENT:
            day = payload["to_day"]
            members = [_until(s, day) for s in members if s.first <= day]
            foremen = [_until(s, day) for s in foremen if s.first <= day]
    return CrewSpans(tuple(members), tuple(foremen))


def members_on(conn: Connection, crew_id: str, day: str) -> frozenset[str]:
    return spans_of(conn, crew_id).members_on(day)


def foreman_on(conn: Connection, crew_id: str, day: str) -> frozenset[str]:
    return spans_of(conn, crew_id).foreman_on(day)


def _work(
    conn: Connection, assignment_id: str, scope: str, offered: dict[str, Any], crew: CrewSpans
) -> tuple[list[str], frozenset[str]]:
    """The site days on which work recorded under the assignment was done (a late record names a
    day that may lie before the offer), and who was in the crew on each day one of them did a
    step of the assignment and recorded it under none: nobody can name an offer still open."""
    steps = {
        (str(line["traveler_id"]), str(line["step_key"]))
        for line in offered["lines"]
        if line["kind"] == LINE_STEP
    }
    days: list[str] = []
    beside: frozenset[str] = frozenset()
    for traveler_id in sorted({traveler for traveler, _ in steps}):
        for fact in facts_of(conn, traveler_id):
            if not fact.done_at:
                continue
            done = datetime.fromisoformat(fact.done_at)
            day = sitetime.site_day_then(conn, scope, done).isoformat()
            if fact.assignment_id == assignment_id:
                days.append(day)
            elif fact.assignment_id is None and (traveler_id, fact.step_key) in steps:
                there = crew.anyone_within(day, day)
                if fact.recorded_by in there:
                    beside |= there
    return days, beside


def refused_set(
    conn: Connection, assignment_id: str, *, crews: dict[str, CrewSpans] | None = None
) -> frozenset[str]:
    """Whom the assignment bars from confirming, refusing and waiving its work, and whose facts
    prove it done. A person assignee: that person. A crew: everyone who was a member or the
    foreman on any site day from the earliest of the window's start, the day it was accepted,
    the days its assignee was on the way or on site and the days its recorded work was done, to
    the later of the window's end and the day it was reported done, missed or cancelled (today
    while none), and whoever accepted it, reported it done or was on the way or on site. An
    accepted counter adds its window to the offered one (who left before the new days may have
    worked on the old ones), the day it was answered is the day it was accepted, and who
    countered counts as who accepted. A day it was declined ends the window like a day it was
    cancelled; an offer declined before anyone accepted it follows ``WITHDRAWN_OFFER_BARS``.
    Whoever was in the crew on a day one of them did a step of the assignment and recorded it
    under no assignment is always in the set, for a withdrawn offer whatever the switch says. The
    day of an act is the one its event names, so no later change or lock of the project's time
    zone moves anybody out; an event that names none is read in the zone that was in force then.
    ``crews`` keeps the crews already folded."""
    offered: dict[str, Any] = {}
    scope = ""
    acted: dict[str, str] = {}  # event type -> who
    days: dict[str, str] = {}  # event type -> the site day
    countered_by = ""
    for kind, where, payload in _events(conn, assignment_id):
        if kind == ASSIGNMENT_OFFERED:
            offered, scope = payload, where
            continue
        if kind == ASSIGNMENT_COUNTERED:
            countered_by = str(payload["countered_by"])
            continue
        if kind == ASSIGNMENT_COUNTER_ANSWERED:
            if not payload["accept"]:
                continue
            offered = {
                **offered,
                "window_start": min(str(offered["window_start"]), str(payload["window_start"])),
                "window_end": max(str(offered["window_end"]), str(payload["window_end"])),
            }
            kind, who = ASSIGNMENT_ACCEPTED, countered_by
        elif kind in _ACTOR_FIELDS:
            who = str(payload.get(_ACTOR_FIELDS[kind]))
        else:
            continue
        acted[kind] = who
        if day := payload.get("day"):
            days[kind] = str(day)
        elif at := payload.get("at"):  # an event from before it named its day
            moment = datetime.fromisoformat(str(at))
            days[kind] = sitetime.site_day_then(conn, where, moment).isoformat()
    ended = ASSIGNMENT_CANCELLED in acted or ASSIGNMENT_DECLINED in acted
    withdrawn = ended and ASSIGNMENT_ACCEPTED not in acted
    unbarred = withdrawn and not WITHDRAWN_OFFER_BARS
    assignee = str(offered["assignee_id"])
    if offered["assignee_kind"] == PERSON:
        return frozenset() if unbarred else frozenset({assignee})
    known = {} if crews is None else crews
    if assignee not in known:
        known[assignee] = spans_of(conn, assignee)
    cited, beside = _work(conn, assignment_id, scope, offered, known[assignee])
    if unbarred:
        return beside
    took_part = (ASSIGNMENT_ACCEPTED, ASSIGNMENT_ON_THE_WAY, ASSIGNMENT_ON_SITE, ASSIGNMENT_DONE)
    there = [days[k] for k in took_part if k in days]
    worked = [*cited, *there]
    first = min([str(offered["window_start"]), *worked])
    closing = (ASSIGNMENT_DONE, ASSIGNMENT_CANCELLED, ASSIGNMENT_DECLINED, ASSIGNMENT_MISSED)
    ends = [days[k] for k in closing if k in days]
    last = max([str(offered["window_end"]), *worked, *(ends or [today(conn, scope)])])
    took = {acted[k] for k in took_part if k in acted}
    return known[assignee].anyone_within(first, last) | took | beside


def _reassigned_from(conn: Connection, assignment_id: str) -> str | None:
    """The assignment its offer says it replaces."""
    for kind, _, payload in _events(conn, assignment_id):
        if kind == ASSIGNMENT_OFFERED:
            found = payload.get("reassigned_from")
            return None if found is None else str(found)
    return None


def refused_chain(
    conn: Connection,
    assignment_id: str,
    *,
    crews: dict[str, CrewSpans] | None = None,
    seen: set[str] | None = None,
) -> frozenset[str]:
    """``refused_set`` of the assignment and of each one it replaced, so the old assignee is barred
    from its work as the new one is. ``seen`` holds the links a caller asked before: they are left
    out."""
    known = {} if crews is None else crews
    barred: frozenset[str] = frozenset()
    seen = set() if seen is None else seen
    link: str | None = assignment_id
    while link is not None and link not in seen:  # an offer names an earlier one; no loop anyway
        seen.add(link)
        barred |= refused_set(conn, link, crews=known)
        link = _reassigned_from(conn, link)
    return barred


__all__ = [
    "CrewSpans",
    "Span",
    "foreman_on",
    "members_on",
    "refused_chain",
    "refused_set",
    "spans_of",
    "today",
]
