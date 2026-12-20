"""The safety fan-out (ADR-0038 d9; README D13): every notified party judged on their own.

``safety`` is called by the stop-work piece (S6b) inside the unit of work of the act, so the feed
entry is written in the same transaction as the act. The notified parties of a permit are, from
existing data only: the ``issued_by`` actor of the permit (role ``permit authority``) and every
project holder of the word ``permits.suspend`` (role ``area supervisor``), less the sender. Each is
sent the ``safety`` notice by their own routes; one route is recorded per recipient (``sms``,
``chat`` or ``feed_only`` with its reason). One feed line names every route. When a permit
authority, or every area supervisor, ended feed only (or there is nobody to tell), a second line
alerts the project admins with the role and the reason, so that a person can phone.

One safety notice per permit per party: a party who was reached (sent, queued or held) with a
``safety`` notice about the permit inside ``channel.inbound_dedupe_hours`` is not told again,
whoever sends the ``HALT`` and however often (README Q9, P2-FIELD fx4). A permit none of whose
parties is told is listed in ``FanoutResult.already``; it writes no feed line. A party that was
feed only, or whose send failed, is judged again, and a window that has passed tells everyone
again.

A notice counts as "told" only when it is newer than the permit's last change (``updated_at`` of
its record): a permit suspended and reinstated, or edited, wakes the parties once more (the safe
direction; an unrelated edit does the same).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

from sqlalchemy import Connection, text

from tl_core.auth.module_roles import holder_for_actor, holds_word, normalise_word
from tl_core.auth.names import actor_for
from tl_core.channels.limits import window_open
from tl_core.channels.notify import caps, feed
from tl_core.channels.notify.classes import REASON_TEXT, Route
from tl_core.channels.notify.send import KIND_BY_TYPE, NoticeEnv, NoticeRequest, send_notice
from tl_core.channels.notify.templates import NOTICE_SAFETY
from tl_core.uow import UnitOfWork

AUTHORITY: Final = "permit authority"
SUPERVISOR: Final = "area supervisor"
SUSPEND_WORD: Final = "permits.suspend"
PERMITS_MODULE: Final = "permits"
PERMIT_TABLE: Final = "cur_permits_permit"

_PERMIT = text(
    "SELECT r.id, r.key, r.type, r.scope, r.updated_at, p.issued_by FROM cur_core_record r "
    f"LEFT JOIN {PERMIT_TABLE} p ON p.id = r.id WHERE r.id = :id AND r.voided = :no"
)
_GRANTED = text(
    "SELECT DISTINCT a.username, a.kind FROM cur_account a "
    "JOIN cur_account_module_role g ON g.account_id = a.account_id "
    "WHERE g.project = :scope AND a.status = 'active' AND a.kind = 'person' ORDER BY a.username"
)


@dataclass(frozen=True)
class FanoutResult:
    """Each recipient's route, and the admin alerts that were raised (their texts)."""

    routes: tuple[Route, ...]
    alerts: tuple[str, ...]
    #: The permits that had parties, every one of them told already inside the window.
    already: tuple[str, ...] = ()


def suspend_holders(conn: Connection, scope: str) -> list[str]:
    """The actors of the project's holders of ``permits.suspend`` (explicit grants on it)."""
    found: list[str] = []
    for row in conn.execute(_GRANTED, {"scope": scope}):
        actor = actor_for(row.kind, str(row.username))
        holder = holder_for_actor(conn, actor)
        word = normalise_word(SUSPEND_WORD)  # the fine word is a word of the module role table
        if holds_word(conn, holder, scope=scope, module=PERMITS_MODULE, word=word):
            found.append(actor)
    return found


def parties(conn: Connection, scope: str, issued_by: list[str], sender: str) -> dict[str, str]:
    """Recipient actor to role; the authority first, the sender never."""
    chosen: dict[str, str] = {}
    for actor in issued_by:
        chosen.setdefault(actor, AUTHORITY)
    for actor in suspend_holders(conn, scope):
        chosen.setdefault(actor, SUPERVISOR)
    chosen.pop(sender, None)
    return chosen


def _says(route: Route) -> str:
    if route.reached:
        return f"{route.recipient} by {' and '.join(route.routes)}"
    if route.route == "none":
        return f"{route.recipient} not reached ({REASON_TEXT['hidden']})"
    return f"{route.recipient} by the feed only ({REASON_TEXT.get(route.reason or '', 'not sent')})"


def _told_lately(
    conn: Connection,
    account: str,
    permit_id: str,
    now: datetime,
    window_minutes: int,
    changed: datetime,
) -> bool:
    """Whether ``account`` was given a safety notice about the permit that still counts.

    It counts when it is inside the window and newer than the permit's last change (a permit
    suspended and reinstated, or edited, is a new situation: the parties are told again)."""
    last = caps.last_safety(conn, account, permit_id)
    if last is None or last <= changed:
        return False
    return not window_open(last, now, window_minutes)


def _judge(
    conn: Connection, env: NoticeEnv, row: Any, actor: str
) -> tuple[NoticeRequest, dict[str, str], dict[str, str]]:
    """The request for the permit of ``row``, its parties, and those of them told already."""
    scope = str(row.scope)
    req = NoticeRequest(
        record_id=str(row.id),
        record_key=str(row.key),
        kind_word=KIND_BY_TYPE.get(str(row.type), "permit"),
        scope=scope,
        klass="safety",
        template_id=NOTICE_SAFETY,
    )
    issued = [] if row.issued_by is None else [str(row.issued_by)]
    who = parties(conn, scope, issued, actor)
    window = caps.Limits(conn, scope).number(caps.KEY_DEDUPE_HOURS) * 60
    now, changed = env.clock(), caps.as_time(row.updated_at)
    heard = {
        n: r for n, r in who.items() if _told_lately(conn, n, req.record_id, now, window, changed)
    }
    return req, who, heard


def untold(conn: Connection, env: NoticeEnv, permit_ids: list[str], actor: str) -> list[str]:
    """The permits (of those named) that ``safety`` would tell somebody about, in order.

    A permit counts unless it has parties and every one of them was told already; the stop-work
    rate limit lets a notice about such a permit through (a first notice is never refused)."""
    found: list[str] = []
    for permit_id in dict.fromkeys(permit_ids):
        row = conn.execute(_PERMIT, {"id": permit_id, "no": False}).first()
        if row is None or row.key is None:
            continue
        _, who, heard = _judge(conn, env, row, actor)
        if any(n not in heard for n in who):
            found.append(permit_id)
    return found


def safety(uow: UnitOfWork, env: NoticeEnv, permit_ids: list[str], actor: str) -> FanoutResult:
    """Tell the parties of the named permits that work was stopped; ``actor`` is the sender.

    A party told about a permit inside the window is left out (see the module text)."""
    conn = uow.conn()
    routes: list[Route] = []
    alerts: list[str] = []
    already: list[str] = []
    for permit_id in dict.fromkeys(permit_ids):
        row = conn.execute(_PERMIT, {"id": permit_id, "no": False}).first()
        if row is None or row.key is None:
            continue
        req, who, heard = _judge(conn, env, row, actor)
        scope = req.scope
        fresh = {n: r for n, r in who.items() if n not in heard}
        if who and not fresh:  # everyone was told inside the window: nobody is woken again
            already.append(req.record_id)
            continue
        mine = [
            send_notice(uow, env, req, name, role=role, post=False) for name, role in fresh.items()
        ]
        routes.extend(mine)
        # in the act's own transaction, whatever a route did
        feed.post(uow, scope, _entry(req, mine), record_id=req.record_id)
        # a party told before counts as reached for the alert: a person did hear it
        stood = [Route(n, "sms", None, r, ("sms",)) for n, r in heard.items()]
        for alert in _alerts(req, mine + stood):
            feed.alert(uow, scope, alert, record_id=req.record_id)
            alerts.append(alert)
    return FanoutResult(tuple(routes), tuple(alerts), tuple(already))


def _entry(req: NoticeRequest, routes: list[Route]) -> str:
    head = f"Safety notice about {feed.ref(req.kind_word, req.record_key)}: "
    if not routes:
        return head + "no one was named to tell."
    return head + "; ".join(_says(r) for r in routes) + "."


def _alerts(req: NoticeRequest, routes: list[Route]) -> list[str]:
    about = feed.ref(req.kind_word, req.record_key)
    if not routes:
        return [
            f"safety notice about {about} had no one to tell: no {AUTHORITY} and no {SUPERVISOR}."
        ]
    found = [
        f"safety notice about {about}: {r.role} {_says(r)}; call them."
        for r in routes
        if r.role == AUTHORITY and not r.reached
    ]
    supervisors = [r for r in routes if r.role == SUPERVISOR]
    if supervisors and not any(r.reached for r in supervisors):
        reasons = ", ".join(sorted({r.reason or "not sent" for r in supervisors}))
        found.append(
            f"safety notice about {about}: every {SUPERVISOR} was reached by the feed only "
            f"({reasons}); call them."
        )
    return found
