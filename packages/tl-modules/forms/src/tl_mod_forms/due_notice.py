"""The "form due" text (P2-SITEFORMS-S7b; design 5.7; ADR-0037 d17).

``run_due`` is called by the world after the clock moves, as ``NoticeWorker.run_once`` is: no
scheduler exists in P2 (a DEFERRED row is the orchestrator's). For every active distribution of a
project that lists ``message`` among its surfaces and has a ``due_time``, at or after the due time
of the current period in the project's zone, each person of its audience who still has the form
due (``my_forms`` decides, with the period rule of the distribution: a person who already
submitted in the period is not asked again) and holds a live message binding gets ONE notice, class
``blocking``, the template ``notice.form_due``, by ``send_notice``. So the day cap, the record
window, quiet hours, the budget, the kill switch and an opt-out are the notifier's; this module
adds no way round any of them.

The notice id is made from the event id ``due:<distribution id>:<period>`` and the binding, so a
second run, or a second process, sends nothing again. At most ``MAX_RECIPIENTS`` people are
reached in one run, the rest in the next. An approver and a permit crew are never in an audience
unless a controller named them. The line names the distribution key and nothing a controller
typed: no heading, no form title.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Final
from zoneinfo import ZoneInfo

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.auth.queries import list_accounts
from tl_core.channels.formfill import limits
from tl_core.channels.notify.send import NoticeEnv, NoticeRequest, bindings_of, send_notice
from tl_core.channels.notify.templates import NOTICE_FORM_DUE
from tl_core.settings.layers import project_of_scope
from tl_core.settings.resolver import value_of
from tl_core.webhooks.base import UowFactory

from tl_mod_forms.audience import resolve_audience
from tl_mod_forms.distribution_views import DistributionRow, distribution_list
from tl_mod_forms.my_forms import SHIFT_HOURS, SHIFT_START, my_forms, period_of
from tl_mod_forms.names import DISTRIBUTION_VIEW
from tl_mod_forms.views import MAX_LIMIT

#: The most people one run reaches (the rest wait for the next run).
MAX_RECIPIENTS: Final = 200
KIND_WORD: Final = "form"
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class DueStats:
    """What one run did: distributions that were due, notices sent or judged, people left over."""

    due: int = 0
    reached: int = 0
    left: int = 0


def period_key(
    row: DistributionRow, local: datetime, start: str, hours: int
) -> tuple[str, datetime] | None:
    """``(period, due moment)`` of ``row`` at ``local`` (an aware time in the project's zone), or
    ``None`` when it has no due time. The period is the day, the shift (by its first instant) or
    ``once``; the due moment is the ``HH:MM`` of the distribution on the first day of the period,
    never before the period begins (a shift that starts after 06:30 is due when it starts)."""
    if row.due_time is None:
        return None
    hour, minute = (int(part) for part in row.due_time.split(":"))
    window = period_of(row.cadence, local.date(), local, start, hours)
    zone = local.tzinfo
    first: date = window[0].date() if window is not None else date.fromisoformat(row.active_from)
    due = datetime.combine(first, time(hour, minute), tzinfo=zone)
    if window is None:
        return "once", due
    return window[0].isoformat(), max(due, window[0])


def _scopes(conn: Connection) -> list[str]:
    rows = conn.execute(
        text(
            f"SELECT DISTINCT v.scope AS scope FROM {DISTRIBUTION_VIEW} v "
            "WHERE v.voided = :no AND v.withdrawn_at IS NULL AND v.due_time IS NOT NULL "
            "AND v.scope LIKE 'project:%' ORDER BY v.scope"
        ),
        {"no": False},
    )
    return [str(r.scope) for r in rows]


def _due_rows(
    conn: Connection, scope: str, local: datetime, start: str, hours: int
) -> list[tuple[DistributionRow, str]]:
    """The active distributions of ``scope`` that are due now, with their period, in key order."""
    rows: list[DistributionRow] = []
    total = 1
    while len(rows) < total:  # every page: a list cut at one page would never be asked for
        page = distribution_list(
            conn, scope, today=local.date(), active=True, limit=MAX_LIMIT, offset=len(rows)
        )
        rows += page.rows
        total = page.total if page.rows else 0
    out: list[tuple[DistributionRow, str]] = []
    for row in rows:
        if "message" not in row.surfaces or not row.key:
            continue
        keyed = period_key(row, local, start, hours)
        if keyed is not None and local >= keyed[1]:
            out.append((row, keyed[0]))
    return sorted(out, key=lambda r: (r[0].key or "", r[0].id))


def _audience(conn: Connection, row: DistributionRow, scope: str) -> list[str]:
    """The people (actor texts) of ``row``'s audience, in name order. Cheap: names only."""
    names = resolve_audience(conn, row.audience, scope, accounts=list_accounts(conn))
    return [f"user:{name}" for name in sorted(names)]


def _owes(conn: Connection, actor: str, row: DistributionRow, scope: str, local: datetime) -> bool:
    """Whether ``actor`` has ``row`` due now and holds a binding a notice can reach. ``my_forms`` is
    the one reader of "still due" (the period, the submissions). Read per person, inside the capped
    send loop, so a run that stops at the cap or sends nothing does not read the whole audience."""
    if not any(b.eligible for b in bindings_of(conn, actor)):
        return False
    viewer = confidentiality.viewer_for_actor(conn, actor)
    offset, total = 0, 1
    while offset < total:
        page = my_forms(
            conn, viewer, local.date(), local, scope=scope, limit=MAX_LIMIT, offset=offset
        )
        if any(
            r.kind == "distribution" and r.key == row.key and r.links.message for r in page.rows
        ):
            return True
        offset += len(page.rows)
        total = page.total if page.rows else 0
    return False


def run_due(open_uow: UowFactory, env: NoticeEnv, now: datetime) -> DueStats:
    """Send the due notices of every project at ``now`` (an aware time; the injected clock). Safe
    to call as often as the world likes. With ``forms.message.enabled`` off nothing is started or
    sent by message, so nothing is sent here either. ``DueStats.left`` counts the people of an
    audience not yet looked at when the cap was reached (an upper bound: they are read next run)."""
    due = reached = left = 0
    with open_uow(readonly=True) as uow:
        if not limits.enabled(uow.conn()):
            return DueStats()
        scopes = _scopes(uow.conn())
    for scope in scopes:
        with open_uow(readonly=True) as uow:
            conn = uow.conn()
            zone = ZoneInfo(env.zone(conn, scope))
            local = now.astimezone(zone)
            project = project_of_scope(scope)
            start = str(value_of(conn, SHIFT_START, project=project))
            hours = int(value_of(conn, SHIFT_HOURS, project=project))
            todo = [
                (row, period, _audience(conn, row, scope))
                for row, period in _due_rows(conn, scope, local, start, hours)
            ]
        for row, period, audience in todo:
            request = NoticeRequest(
                record_id=row.id,
                record_key=str(row.key),
                kind_word=KIND_WORD,
                scope=scope,
                klass="blocking",
                template_id=NOTICE_FORM_DUE,
                event_id=f"due:{row.id}:{period}",
            )
            counted = False
            for at, actor in enumerate(audience):
                if reached >= MAX_RECIPIENTS:
                    left += len(audience) - at
                    break
                with open_uow(readonly=True) as uow:
                    owes = _owes(uow.conn(), actor, row, scope, local)
                if not owes:
                    continue
                if not counted:
                    due += 1
                    counted = True
                with open_uow() as uow:
                    route = send_notice(uow, env, request, actor)
                if route.route != "none":  # none: sent before, or hidden from them
                    reached += 1
    return DueStats(due, reached, left)
