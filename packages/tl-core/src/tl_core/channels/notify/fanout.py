"""The safety fan-out (ADR-0038 d9; README D13): every notified party judged on their own.

``safety`` is called by the stop-work piece (S6b) inside the unit of work of the act, so the feed
entry is written in the same transaction as the act. The notified parties of a permit are, from
existing data only: the ``issued_by`` actor of the permit (role ``permit authority``) and every
project holder of the word ``permits.suspend`` (role ``area supervisor``), less the sender. Each is
sent the ``safety`` notice by their own routes; one route is recorded per recipient (``sms``,
``chat`` or ``feed_only`` with its reason). One feed line names every route. When a permit
authority, or every area supervisor, ended feed only (or there is nobody to tell), a second line
alerts the project admins with the role and the reason, so that a person can phone.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from sqlalchemy import Connection, text

from tl_core.auth.module_roles import holder_for_actor, holds_word, normalise_word
from tl_core.auth.names import actor_for
from tl_core.channels.notify import feed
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
    "SELECT r.id, r.key, r.type, r.scope, p.issued_by FROM cur_core_record r "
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


def safety(uow: UnitOfWork, env: NoticeEnv, permit_ids: list[str], actor: str) -> FanoutResult:
    """Tell the parties of the named permits that work was stopped; ``actor`` is the sender."""
    conn = uow.conn()
    routes: list[Route] = []
    alerts: list[str] = []
    for permit_id in dict.fromkeys(permit_ids):
        row = conn.execute(_PERMIT, {"id": permit_id, "no": False}).first()
        if row is None or row.key is None:
            continue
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
        mine = [
            send_notice(uow, env, req, name, role=role, post=False) for name, role in who.items()
        ]
        routes.extend(mine)
        # in the act's own transaction, whatever a route did
        feed.post(uow, scope, _entry(req, mine), record_id=req.record_id)
        for alert in _alerts(req, mine):
            feed.alert(uow, scope, alert, record_id=req.record_id)
            alerts.append(alert)
    return FanoutResult(tuple(routes), tuple(alerts))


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
