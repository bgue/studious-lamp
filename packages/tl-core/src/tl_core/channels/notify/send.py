"""The send path of the notifier: one notice to one person, judged alone (ADR-0038 d3 to d9).

The notifier worker (``notify/worker.py``) and the safety fan-out (``notify/fanout.py``) both call
:func:`send_notice` inside their unit of work. For one recipient it decides, in this order: the
recipient may read the record (else nothing at all); the kill switch; the class (``fyi`` is feed
only); the bindings (opted out and unbound are feed only, safety included: stop wins); the caps; the
record window; quiet hours (a ``blocking`` notice is held, ``safety`` is not); the spend and volume
stops (``safety`` is exempt and counted). A send is retried within a budget and waits on the
injected clock; a ``Blocked`` answer opts the binding out. Every outcome but "may not read" leaves
one line in the web feed.

``Channel.MessageSent`` carries ids and a body MAC only (D4); the record id and key live in
``ch_notice``. The binding's ledger events are appended here with the same shape the channel module
uses, because core does not import a module.

One notice is made once. Its id comes from the event and the binding (:func:`notice_id_for`), so an
event handled again finds its notice and does not send it again; a held notice is claimed by a
conditional update (``held`` to ``queued``), so two runs cannot both release it. A notice is
recorded and counted (state ``queued``, its units in the meter) before the send; the worker sends
outside any transaction and settles afterwards. A crash between the two leaves a ``queued`` row that
the next run marks ``failed`` ("unknown, not sent again"): at most once, never twice (F1). The
worker is single (D7, like ``RulesWorker``); the fan-out sends inline in its caller's transaction.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final
from urllib.parse import quote
from zoneinfo import ZoneInfo

from sqlalchemy import Connection, text
from ulid import ULID

from tl_core import sitetime
from tl_core.channels.limits import in_quiet, segments, window_open
from tl_core.channels.notify import caps, feed, meter
from tl_core.channels.notify.classes import (
    KIND_OF_ADDRESS,
    PREFERRED_ORDER,
    REASON_TEXT,
    ROUTE_OF_KIND,
    NoticeClass,
    Route,
    RouteName,
)
from tl_core.channels.notify.templates import render
from tl_core.channels.types import (
    Address,
    Blocked,
    ChannelAdapter,
    OutboundMessage,
    RateLimited,
)
from tl_core.confidentiality import is_hidden
from tl_core.integration.actor_access import viewer_of
from tl_core.integration.killswitch import kill_switch_on
from tl_core.integration.secrets import live_secrets
from tl_core.ledger import NewEvent
from tl_core.services.errors import RetryableTransactionError
from tl_core.settings.resolver import value_of
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid
from tl_core.webhooks.base import UowFactory, iso_z

log = logging.getLogger(__name__)

#: The default of ``project.time_zone``, for a caller that needs a zone with no ledger.
DEFAULT_ZONE: Final = sitetime.DEFAULT_ZONE
BINDING_STREAM: Final = "channel.Binding"
#: The label of the body MAC: the same as ``tl_mod_channel.handlers.hashing.LABEL_BODY`` (a test
#: holds them equal). The server key is read, never issued: no key means no send.
LABEL_BODY: Final = b"tl-channel-body-v1"
SECRET_KIND: Final = "action"
KEY_PUBLIC_BASE_URL: Final = "api.public_base_url"
KIND_BY_TYPE: Final = {"quality.PunchItem": "punch item", "permits.Permit": "permit"}


@dataclass(frozen=True)
class NoticeEnv:
    """What a notice needs from outside: the adapters, the clock and the wait are injected."""

    adapters: Mapping[str, ChannelAdapter]
    clock: Callable[[], datetime]
    #: ``sleep(seconds)``: a test moves its clock; the default really waits.
    sleep: Callable[[float], None] = time.sleep
    #: A zone to use in place of the project's setting (a test or a demo); ``None`` reads it.
    zone_of: Callable[[str], str] | None = None
    #: The send budget: tries per message, default 3.
    tries: int = 3

    def zone(self, conn: Connection, scope: str) -> str:
        """The IANA zone of the project of ``scope`` (``project.time_zone``)."""
        return self.zone_of(scope) if self.zone_of else sitetime.zone_of(conn, scope).key


@dataclass(frozen=True)
class NoticeRequest:
    """A notice about one record: key, kind word and link are all a line may hold."""

    record_id: str
    record_key: str
    kind_word: str
    scope: str
    klass: NoticeClass
    template_id: str
    #: The event the notice answers; with the binding it makes the notice id (``None``: a new id).
    event_id: str | None = None


@dataclass(frozen=True)
class Bound:
    """One binding of the recipient, with the address it is sent to (never logged)."""

    id: str
    adapter: str
    address_kind: str
    hash_key_id: int
    state: str
    consent: str
    address: str | None

    @property
    def kind(self) -> str:
        return KIND_OF_ADDRESS[self.address_kind]

    @property
    def eligible(self) -> bool:
        return (
            self.state in ("active", "notices_only")
            and self.consent == "opted_in"
            and self.address is not None
        )


_BINDINGS = text(
    "SELECT b.id, b.adapter, b.address_kind, b.hash_key_id, b.state, b.consent, a.address "
    "FROM cur_channel_binding b LEFT JOIN ch_address a ON a.binding_id = b.id "
    "WHERE b.account = :account AND b.state <> 'ended' ORDER BY b.id"
)
_ONE_BINDING = text(
    "SELECT b.id, b.adapter, b.address_kind, b.hash_key_id, b.state, b.consent, a.address "
    "FROM cur_channel_binding b LEFT JOIN ch_address a ON a.binding_id = b.id WHERE b.id = :id"
)


def _bound(row: Any) -> Bound:
    return Bound(
        id=str(row.id),
        adapter=str(row.adapter),
        address_kind=str(row.address_kind),
        hash_key_id=int(row.hash_key_id),
        state=str(row.state),
        consent=str(row.consent),
        address=None if row.address is None else str(row.address),
    )


def bindings_of(conn: Connection, account: str) -> list[Bound]:
    return [_bound(r) for r in conn.execute(_BINDINGS, {"account": account})]


def binding(conn: Connection, binding_id: str) -> Bound | None:
    row = conn.execute(_ONE_BINDING, {"id": binding_id}).first()
    return None if row is None else _bound(row)


# --- the pieces of a send ------------------------------------------------------------------------


def link_of(conn: Connection, scope: str, key: str) -> str:
    """The web page of the record, or ``""`` when ``api.public_base_url`` is not set."""
    base = value_of(conn, KEY_PUBLIC_BASE_URL)
    project = caps.project_of(scope)
    if not isinstance(base, str) or not base or project is None:
        return ""
    return f"{base.rstrip('/')}/web/p/{quote(project, safe='')}/records/{quote(key, safe='')}"


def body_mac(conn: Connection, key_id: int, body: str, now: datetime) -> str | None:
    """MAC of ``body`` under the server key ``key_id``, or ``None`` when that key is not there."""
    found = live_secrets(conn, SECRET_KIND, f"{key_id:026d}", now=now)
    if not found:
        return None
    derived = hmac.new(found[0].key(), LABEL_BODY, hashlib.sha256).digest()
    return hmac.new(derived, body.encode("utf-8"), hashlib.sha256).hexdigest()


def deliver(
    env: NoticeEnv,
    adapter: ChannelAdapter,
    to: Bound,
    body: str,
    check: Callable[[], str | None],
) -> str:
    """Hand ``body`` to the adapter within the budget: ``ok``, ``blocked`` or ``send_failed``.

    ``check`` is asked before every try, after any wait, and answers a reason to stop (the binding
    is no longer opted in, the kill switch is on): that reason is the outcome and nothing is sent.
    A rate limit waits ``retry_after_s`` on the injected wait and tries again; it is not a failure
    until the budget is gone. Any other failure backs off 1, 2, 4 seconds. ``Blocked`` stops at
    once: it is an opt-out, not a retry.
    """
    assert to.address is not None
    message = OutboundMessage(to=Address(kind=to.address_kind, value=to.address), body=body)  # type: ignore[arg-type]
    for attempt in range(env.tries):
        stop = check()
        if stop is not None:
            return stop
        try:
            adapter.send(message)
            return "ok"
        except Blocked:
            return "blocked"
        except RateLimited as exc:
            wait = float(exc.retry_after_s)
        except Exception as exc:  # SendFailed, or an adapter that broke its contract
            log.warning("a send failed: %s", type(exc).__name__)
            wait = float(2**attempt)
        if attempt + 1 < env.tries:
            env.sleep(wait)
    return "send_failed"


def stop_reason(conn: Connection, scope: str, binding_id: str) -> str | None:
    """Why a send on this binding must not go now, read fresh; ``None`` when it may."""
    if caps.killed(conn, scope) or kill_switch_on(conn):
        return "kill_switch"
    now = binding(conn, binding_id)
    if now is None or not now.eligible:
        return "opted_out" if now is not None and now.consent == "opted_out" else "no_binding"
    return None


def notice_id_for(event_id: str, binding_id: str) -> str:
    """The id of the notice an event makes on a binding: a ULID-shaped hash, the same every time."""
    digest = hashlib.sha256(f"{event_id}|{binding_id}".encode()).digest()
    return str(ULID.from_int(int.from_bytes(digest[:16], "big")))


def project_key(scope: str) -> str:
    """The key of ``ch_meter.project``: the bare project id (the company scope stays as it is)."""
    return caps.project_of(scope) or scope


def append_binding_events(uow: UnitOfWork, binding_id: str, events: list[NewEvent]) -> None:
    version = (
        uow.conn()
        .execute(text("SELECT version FROM cur_core_record WHERE id = :id"), {"id": binding_id})
        .scalar_one()
    )
    uow.append(
        stream_id=binding_id,
        stream_type=BINDING_STREAM,
        scope="company",
        expected_version=int(version),
        events=events,
        actor=feed.ACTOR,
        source=f"channel:{binding_id}",
        correlation_id=new_ulid(),
        causation_id=None,
    )


def _event(event_type: str, now: datetime, **payload: Any) -> NewEvent:
    return NewEvent(
        event_type=event_type, payload={**payload, "feed_policy": "none"}, effective_at=now
    )


def write_notice(
    conn: Connection,
    notice_id: str,
    req: NoticeRequest,
    to: Bound,
    state: str,
    units: int,
    now: datetime,
) -> None:
    """Set the notice's row: made on the first write, moved by a later one (it counts from then)."""
    done = conn.execute(
        text("UPDATE ch_notice SET state = :s, units = :u, created_at = :at WHERE notice_id = :n"),
        {"s": state, "u": units, "n": notice_id, "at": iso_z(now)},
    )
    if done.rowcount == 0:
        conn.execute(
            text(
                "INSERT INTO ch_notice (notice_id, binding_id, record_id, record_key, template_id, "
                "class, kind, state, units, created_at) VALUES (:n, :b, :r, :k, :t, :c, :kind, "
                ":s, :u, :at)"
            ),
            {
                "n": notice_id,
                "b": to.id,
                "r": req.record_id,
                "k": req.record_key,
                "t": req.template_id,
                "c": req.klass,
                "kind": to.kind,
                "s": state,
                "u": units,
                "at": iso_z(now),
            },
        )


# --- one binding ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Pending:
    """A notice that is judged, recorded and counted, and whose send is still to come."""

    notice_id: str
    request: NoticeRequest
    account: str
    role: str | None
    to: Bound
    body: str
    units: int
    usd_micro: int
    month: str
    mac: str


def _plan(
    uow: UnitOfWork,
    env: NoticeEnv,
    req: NoticeRequest,
    account: str,
    to: Bound,
    limits: caps.Limits,
    now: datetime,
    *,
    nid: str,
    releasing: bool,
    role: str | None,
) -> tuple[RouteName, str | None] | Pending:
    """Judge a notice; write its row (``queued`` and counted, ``held`` or ``feed_only``)."""
    conn = uow.conn()
    safety = req.klass == "safety"
    zone = env.zone(conn, req.scope)
    kind = to.kind

    def refuse(reason: str, state: str = "feed_only") -> tuple[RouteName, str | None]:
        write_notice(conn, nid, req, to, state, 0, now)
        if reason == "safety_cap":
            feed.alert(
                uow,
                req.scope,
                f"{account} has used the safety notice cap of the day on {kind}; further safety "
                "notices reach them in the web feed only.",
            )
        return "feed_only", reason

    since = caps.day_start(now, zone)
    if safety:
        cap, safety_only = limits.number(caps.KEY_SAFETY_PER_DAY), True
    else:
        cap, safety_only = limits.number(caps.KEY_PER_DAY), False
    exclude = nid if releasing else None
    sent = caps.notices_since(conn, account, kind, since, safety_only=safety_only, exclude=exclude)
    if sent >= cap:
        return refuse("safety_cap" if safety else "day_cap")
    if req.klass == "blocking" and not releasing:
        last = caps.last_blocking(conn, account, req.record_id)
        if not window_open(last, now, limits.number(caps.KEY_RECORD_WINDOW)):
            return refuse("record_window")
    if not safety and not releasing and in_quiet(limits.quiet(kind), now, zone):
        write_notice(conn, nid, req, to, "held", 0, now)
        return "held", "quiet_hours"

    body = render(
        req.template_id,
        key=req.record_key,
        kind=req.kind_word,
        url=link_of(conn, req.scope, req.record_key),
    )
    units = segments(body, kind)  # by the core count, not the adapter's receipt
    usd = meter.cost_micro(units, limits.price(to.adapter))
    month = caps.month_of(now, zone)
    project = project_key(req.scope)
    if not meter.allow(conn, limits, project, month, units=units, usd_micro=usd, safety=safety):
        return refuse("budget")
    mac = body_mac(conn, to.hash_key_id, body, now)
    if mac is None:
        return refuse("no_key", "failed")
    # Recorded and counted before the send: a crash after the send leaves a count, not a gap.
    write_notice(conn, nid, req, to, "queued", units, now)
    for crossed in meter.record(conn, limits, project, month, kind, units=units, usd_micro=usd):
        feed.alert(
            uow,
            req.scope,
            f"the {crossed} of channel messages reached {limits.alert_percent} percent of its "
            "monthly cap; at the cap only safety notices are still sent.",
        )
    return Pending(nid, req, account, role, to, body, units, usd, month, mac)


_NOTICE_STATE = text("SELECT state FROM ch_notice WHERE notice_id = :n")
_CLAIM = text("UPDATE ch_notice SET state = 'queued' WHERE notice_id = :n AND state = 'held'")


def attempt(
    uow: UnitOfWork,
    env: NoticeEnv,
    req: NoticeRequest,
    account: str,
    to: Bound,
    limits: caps.Limits,
    now: datetime,
    *,
    notice_id: str,
    releasing: bool = False,
    role: str | None = None,
    stage: list[Pending] | None = None,
) -> tuple[RouteName, str | None]:
    """Judge and send ``req`` on one binding, once: ``("none", "done")`` for a notice already made.

    With ``stage`` the send is left to the caller (:func:`send_pending`, outside a transaction) and
    the answer is ``queued``; without it the send is made here, inside ``uow``. ``releasing`` is a
    held notice: it is claimed by a conditional update, so a second run finds it taken.
    """
    conn = uow.conn()
    if releasing:
        if conn.execute(_CLAIM, {"n": notice_id}).rowcount == 0:
            return "none", "done"
    elif conn.execute(_NOTICE_STATE, {"n": notice_id}).first() is not None:
        return "none", "done"  # an event handled again never sends again
    planned = _plan(
        uow, env, req, account, to, limits, now, nid=notice_id, releasing=releasing, role=role
    )
    if not isinstance(planned, Pending):
        return planned
    if stage is not None:
        stage.append(planned)
        return "queued", None
    outcome = deliver(
        env,
        env.adapters[to.adapter],
        to,
        planned.body,
        lambda: stop_reason(conn, req.scope, to.id),
    )
    route = settle(uow, env, planned, outcome)
    return route.route, route.reason


def settle(uow: UnitOfWork, env: NoticeEnv, pending: Pending, outcome: str) -> Route:
    """Close a notice after its send: the event and the ``sent`` row, or the count taken back."""
    conn = uow.conn()
    req, to = pending.request, pending.to
    now = env.clock()
    if outcome == "ok":
        append_binding_events(
            uow,
            to.id,
            [
                _event(
                    "Channel.MessageSent",
                    now,
                    message_id=new_ulid(),
                    notice_id=pending.notice_id,
                    binding_id=to.id,
                    adapter=to.adapter,
                    direction="outbound",
                    template_id=req.template_id,
                    notice_class=req.klass,
                    channel_kind=to.kind,
                    relay=False,
                    body_mac=pending.mac,
                    status="sent",
                )
            ],
        )
        write_notice(conn, pending.notice_id, req, to, "sent", pending.units, now)
        name = ROUTE_OF_KIND[to.kind]
        return Route(pending.account, name, None, pending.role, (name,))  # type: ignore[arg-type]
    meter.unrecord(
        conn,
        project_key(req.scope),
        pending.month,
        to.kind,
        units=pending.units,
        usd_micro=pending.usd_micro,
    )
    if outcome == "blocked":  # a block is an opt-out (ADR-0036 d14), once, and never on an end
        now_bound = binding(conn, to.id)
        if (
            now_bound is not None
            and now_bound.state != "ended"
            and now_bound.consent != "opted_out"
        ):
            append_binding_events(
                uow, to.id, [_event("Binding.OptedOut", now, binding_id=to.id, reason="blocked")]
            )
    state = "failed" if outcome in ("blocked", "send_failed") else "feed_only"
    write_notice(conn, pending.notice_id, req, to, state, 0, now)
    return Route(pending.account, "feed_only", outcome, pending.role)


def _guarded(
    uow: UnitOfWork,
    env: NoticeEnv,
    req: NoticeRequest,
    account: str,
    to: Bound,
    limits: caps.Limits,
    now: datetime,
    *,
    notice_id: str | None = None,
    releasing: bool = False,
    role: str | None = None,
    stage: list[Pending] | None = None,
) -> tuple[RouteName, str | None]:
    """:func:`attempt` in a savepoint: a fault marks this notice ``failed`` and goes no further."""
    if notice_id is None:
        notice_id = notice_id_for(req.event_id, to.id) if req.event_id else new_ulid()
    conn = uow.conn()
    kept = 0 if stage is None else len(stage)
    try:
        with conn.begin_nested():
            return attempt(
                uow,
                env,
                req,
                account,
                to,
                limits,
                now,
                notice_id=notice_id,
                releasing=releasing,
                role=role,
                stage=stage,
            )
    except RetryableTransactionError:
        raise
    except Exception as exc:  # TemplateError or anything else: this notice only
        log.warning("a notice fault: %s", type(exc).__name__)
        if stage is not None:
            del stage[kept:]
        write_notice(conn, notice_id, req, to, "failed", 0, now)
        return "feed_only", "error"


# --- one recipient -------------------------------------------------------------------------------


def line_of(req: NoticeRequest, route: Route) -> str:
    """The feed line of a notice: who, what, and how it went."""
    about = feed.ref(req.kind_word, req.record_key)
    who = route.recipient
    if route.route == "held":
        return f"{req.klass.capitalize()} notice about {about} for {who} is held for quiet hours."
    if route.reached:
        by = " and ".join(route.routes)
        return f"{req.klass.capitalize()} notice about {about} sent to {who} by {by}."
    why = REASON_TEXT.get(route.reason or "", "it was not sent")
    return f"{req.klass.capitalize()} notice about {about} for {who} was not sent: {why}."


def _decide(
    uow: UnitOfWork,
    env: NoticeEnv,
    req: NoticeRequest,
    recipient: str,
    role: str | None,
    limits: caps.Limits,
    now: datetime,
    stage: list[Pending] | None,
) -> Route:
    conn = uow.conn()
    if caps.killed(conn, req.scope) or kill_switch_on(conn):
        return Route(recipient, "feed_only", "kill_switch", role)
    if req.klass == "fyi":
        return Route(recipient, "feed_only", "fyi", role)
    live = [b for b in bindings_of(conn, recipient) if b.state in ("active", "notices_only")]
    eligible = [b for b in live if b.eligible and b.adapter in env.adapters]
    if not eligible:
        opted_out = any(b.consent == "opted_out" for b in live)  # stop wins, safety included
        return Route(recipient, "feed_only", "opted_out" if opted_out else "no_binding", role)
    chosen = [
        next(b for b in eligible if b.kind == k)
        for k in PREFERRED_ORDER
        if any(b.kind == k for b in eligible)
    ]
    if req.klass != "safety":
        chosen = chosen[:1]  # one route, the preferred active kind
    results = [
        _guarded(uow, env, req, recipient, b, limits, now, role=role, stage=stage) for b in chosen
    ]
    reached = tuple(r for r, _ in results if r == "sms" or r == "chat")
    if reached:
        return Route(recipient, "sms" if reached[0] == "sms" else "chat", None, role, reached)
    for name, why in results:
        if name in ("held", "queued"):
            return Route(recipient, name, why, role)
    made = [r for r in results if r[0] != "none"]
    if not made:  # every notice of this event was made before: nothing is said twice
        return Route(recipient, "none", "done", role)
    return Route(recipient, "feed_only", made[0][1], role)


def send_notice(
    uow: UnitOfWork,
    env: NoticeEnv,
    req: NoticeRequest,
    recipient: str,
    *,
    role: str | None = None,
    post: bool = True,
    stage: list[Pending] | None = None,
) -> Route:
    """Send ``req`` to ``recipient`` (an actor text such as ``user:rgarcia``) and say how it went.

    ``post=False`` leaves the feed line to the caller (the safety fan-out writes one for all its
    recipients). A recipient who may not read the record gets nothing and the feed learns nothing.
    With ``stage`` (one binding, a non-safety notice) the send and its line are left to
    :func:`send_pending`; the route is then ``queued``.
    """
    conn = uow.conn()
    if is_hidden(conn, req.record_id, viewer_of(conn, recipient)):
        return Route(recipient, "none", "hidden", role)
    now = env.clock()
    limits = caps.Limits(conn, req.scope)
    route = _decide(uow, env, req, recipient, role, limits, now, stage)
    report_fallbacks(uow, env, req.scope, limits, now)
    if post and route.route not in ("none", "queued"):
        feed.post(uow, req.scope, line_of(req, route), record_id=req.record_id)
    return route


def report_fallbacks(
    uow: UnitOfWork, env: NoticeEnv, scope: str, limits: caps.Limits, now: datetime
) -> None:
    """One admin line per project per day for each setting that fell back (F2)."""
    day = now.astimezone(ZoneInfo(env.zone(uow.conn(), scope))).date().isoformat()
    for key in limits.fallbacks:
        feed.alert(
            uow,
            scope,
            f"the setting {key} is not usable; the safe fallback applies ({day}).",
            once=True,
        )


# --- the send, outside the transaction -----------------------------------------------------------


def send_pending(open_uow: UowFactory, env: NoticeEnv, pending: Pending) -> Route:
    """Send a staged notice with no transaction open, then settle it in a new one.

    Consent and the kill switch are read again before every try (after every wait). A fault before
    the send takes the count back and marks the notice ``failed``; a fault after a send that went
    out marks it ``failed`` with the count kept (the outcome is unknown, it is not sent again).
    """
    req, to = pending.request, pending.to

    def check() -> str | None:
        with open_uow() as fresh:
            return stop_reason(fresh.conn(), req.scope, to.id)

    try:
        outcome = deliver(env, env.adapters[to.adapter], to, pending.body, check)
    except Exception as exc:
        log.warning("a notice fault before the send: %s", type(exc).__name__)
        return _close(open_uow, env, pending.notice_id, req, pending.account, "error", pending)
    try:
        with open_uow() as uow:
            route = settle(uow, env, pending, outcome)
            feed.post(uow, req.scope, line_of(req, route), record_id=req.record_id)
        return route
    except Exception as exc:
        log.warning("a notice fault on settling: %s", type(exc).__name__)
        reason, refund = ("unknown", None) if outcome == "ok" else ("error", pending)
        return _close(open_uow, env, pending.notice_id, req, pending.account, reason, refund)


def _close(
    open_uow: UowFactory,
    env: NoticeEnv,
    notice_id: str,
    req: NoticeRequest,
    account: str,
    reason: str,
    refund: Pending | None,
) -> Route:
    """Mark a ``queued`` notice ``failed`` with a feed line; take its count back if ``refund``."""
    route = Route(account, "feed_only", reason)
    try:
        with open_uow() as uow:
            conn = uow.conn()
            done = conn.execute(
                text(
                    "UPDATE ch_notice SET state = 'failed'"
                    + (", units = 0" if refund is not None else "")
                    + " WHERE notice_id = :n AND state = 'queued'"
                ),
                {"n": notice_id},
            )
            if done.rowcount == 0:
                return route
            if refund is not None:
                meter.unrecord(
                    conn,
                    project_key(req.scope),
                    refund.month,
                    refund.to.kind,
                    units=refund.units,
                    usd_micro=refund.usd_micro,
                )
            feed.post(uow, req.scope, line_of(req, route), record_id=req.record_id)
    except Exception as exc:  # the row stays ``queued``; the next run marks it unknown
        log.warning("a notice could not be closed: %s", type(exc).__name__)
    return route


# --- a notice read back from its row -------------------------------------------------------------

_NOTICES = text(
    "SELECT n.notice_id, n.binding_id, n.record_id, n.record_key, n.template_id, "
    "n.class AS klass, n.kind, r.scope, r.type AS record_type, b.account "
    "FROM ch_notice n JOIN cur_channel_binding b ON b.id = n.binding_id "
    "JOIN cur_core_record r ON r.id = n.record_id "
    "WHERE n.state = :state ORDER BY n.created_at, n.notice_id LIMIT :limit"
)


@dataclass(frozen=True)
class Held:
    """A notice read back from ``ch_notice``: a ``held`` one (quiet hours) or a ``queued`` one."""

    notice_id: str
    binding_id: str
    kind: str
    account: str
    scope: str
    request: NoticeRequest


def _notices(conn: Connection, state: str, limit: int) -> list[Held]:
    return [
        Held(
            notice_id=str(r.notice_id),
            binding_id=str(r.binding_id),
            kind=str(r.kind),
            account=str(r.account),
            scope=str(r.scope),
            request=NoticeRequest(
                record_id=str(r.record_id),
                record_key=str(r.record_key),
                kind_word=KIND_BY_TYPE.get(str(r.record_type), "record"),
                scope=str(r.scope),
                klass=str(r.klass),  # type: ignore[arg-type]
                template_id=str(r.template_id),
            ),
        )
        for r in conn.execute(_NOTICES, {"state": state, "limit": limit})
    ]


def held_notices(conn: Connection, limit: int) -> list[Held]:
    return _notices(conn, "held", limit)


def queued_notices(conn: Connection, limit: int) -> list[Held]:
    """Notices recorded and counted whose send never settled (a run that stopped in between)."""
    return _notices(conn, "queued", limit)


def close_unknown(open_uow: UowFactory, env: NoticeEnv, left: Held) -> None:
    """Mark a notice a stopped run left ``queued`` as ``failed``: unknown, and never sent again."""
    _close(open_uow, env, left.notice_id, left.request, left.account, "unknown", None)


def fail_held(open_uow: UowFactory, held: Held) -> None:
    """A held notice whose release raised: ``failed`` with a feed line, never tried again."""
    req = held.request
    try:
        with open_uow() as uow:
            done = uow.conn().execute(
                text(
                    "UPDATE ch_notice SET state = 'failed' WHERE notice_id = :n AND state = 'held'"
                ),
                {"n": held.notice_id},
            )
            if done.rowcount:
                route = Route(held.account, "feed_only", "error")
                feed.post(uow, req.scope, line_of(req, route), record_id=req.record_id)
    except Exception as exc:
        log.warning("a held notice could not be closed: %s", type(exc).__name__)


def release(
    uow: UnitOfWork, env: NoticeEnv, held: Held, stage: list[Pending] | None = None
) -> Route | None:
    """Send a held notice when its quiet hours are over, within the caps; ``None`` while they last.

    The stops are read again here: the kill switch (it stays held), the binding (opted out, ended
    or unbound is feed only with its reason) and the right to read the record (hidden: feed only,
    no line). The caps and the spend stop apply as at the first judgement. A notice that cannot go
    now is feed only, with its reason, and is not held again.
    """
    conn = uow.conn()
    now = env.clock()
    req = held.request
    limits = caps.Limits(conn, req.scope)
    if caps.killed(conn, req.scope) or kill_switch_on(conn):
        return None
    if in_quiet(limits.quiet(held.kind), now, env.zone(conn, req.scope)):
        return None
    to = binding(conn, held.binding_id)
    if to is None:
        return None
    if is_hidden(conn, req.record_id, viewer_of(conn, held.account)):
        write_notice(conn, held.notice_id, req, to, "feed_only", 0, now)  # no line: it is hidden
        return None
    if not (to.eligible and to.adapter in env.adapters):
        write_notice(conn, held.notice_id, req, to, "feed_only", 0, now)
        route = Route(
            held.account, "feed_only", "opted_out" if to.consent == "opted_out" else "no_binding"
        )
    else:
        name, why = _guarded(
            uow,
            env,
            req,
            held.account,
            to,
            limits,
            now,
            notice_id=held.notice_id,
            releasing=True,
            stage=stage,
        )
        if name == "none":  # taken by another run
            return None
        route = Route(held.account, name, why, routes=(name,) if name in ("sms", "chat") else ())
    report_fallbacks(uow, env, req.scope, limits, now)
    if route.route != "queued":
        feed.post(uow, req.scope, line_of(req, route), record_id=req.record_id)
    return route
