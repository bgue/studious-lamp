"""The relay send path: each recipient judged alone, at send time, within the caps (ADR-0038 B).

For one candidate, in this order: the recipient still reads the record, which is still ``internal``,
and the binding is still proved, active, opted in to notices and to relay (otherwise nothing at all,
and nothing in the sender's count: these are access and consent); a relay already made for this
message and binding (idempotent: the notice id comes from the message id and the binding); the kill
switch; the per-person day cap and the record window, as for a blocking notice; quiet hours (a
relay is not held: it is not sent); the spend and volume hard stops. The safety exemption and the
safety cap never apply. A relay that passes is recorded and counted (``ch_notice`` state ``queued``,
its units in ``ch_meter``) before the text goes out, then settled: ``Channel.MessageSent`` with
``relay: true`` (ids and the body MAC only) and the row ``sent``, or the count taken back.

The send is made inside the caller's unit of work: a command handler has no hook after its commit.
A rollback after a send would repeat the text on a retry, as it does for the safety fan-out (D32);
the handler therefore appends nothing after this call and the feed line is its last write.
A relayed text cannot be recalled; nothing here edits or deletes one.

The sender's feed line and the result are counts by route and reason, never a name or an address;
a recipient who got nothing for access or consent reasons is not counted at all.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Final

from sqlalchemy import Connection, text

from tl_core.channels.limits import in_quiet, segments, window_open
from tl_core.channels.notify import caps, feed, meter
from tl_core.channels.notify.classes import REASON_TEXT
from tl_core.channels.notify.send import (
    BINDING_STREAM,
    Bound,
    NoticeEnv,
    binding,
    body_mac,
    deliver,
    notice_id_for,
    project_key,
    report_fallbacks,
    stop_reason,
)
from tl_core.channels.relay.plan import Candidate, internal_only, person_of, relay_opted_in, usable
from tl_core.channels.relay.text import RELAY_TEMPLATE
from tl_core.integration.killswitch import kill_switch_on
from tl_core.ledger import NewEvent
from tl_core.services.errors import RetryableTransactionError
from tl_core.threads.visibility import can_read_record
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid
from tl_core.webhooks.base import iso_z

log = logging.getLogger(__name__)

#: The class of a relay on ``ch_notice``: it counts toward the day cap and the record window like a
#: blocking notice. The event is labelled ``fyi`` (D28).
NOTICE_CLASS: Final = "blocking"
EVENT_CLASS: Final = "fyi"
#: Reasons the sender's count may show. Access and consent never appear (hidden equals missing).
SHOWN: Final = frozenset(
    {
        "day_cap",
        "record_window",
        "quiet_hours",
        "budget",
        "kill_switch",
        "send_failed",
        "no_key",
        "error",
        "done",
    }
)


@dataclass(frozen=True)
class RelayRequest:
    """One relay: the line (already cut), the record it is about and who sends it."""

    record_id: str
    record_key: str
    kind_word: str
    scope: str
    message_id: str
    sender: str
    line: str
    correlation_id: str | None = None


@dataclass
class RelayOutcome:
    """The sender's count: texts by route, and the others by reason. No names, no addresses."""

    by_route: dict[str, int] = field(default_factory=lambda: {})
    not_sent: dict[str, int] = field(default_factory=lambda: {})

    @property
    def reached(self) -> int:
        return sum(self.by_route.values())

    def sent(self, route: str) -> None:
        self.by_route[route] = self.by_route.get(route, 0) + 1

    def stopped(self, reason: str) -> None:
        self.not_sent[reason] = self.not_sent.get(reason, 0) + 1


def _write_notice(
    conn: Connection,
    notice_id: str,
    req: RelayRequest,
    to: Bound,
    state: str,
    units: int,
    now: datetime,
) -> None:
    """Set the row of a relay: made on the first write, moved by a later one (counted from then).

    The same shape as the notifier's row (``notify.send._write_notice``, private there)."""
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
                "t": RELAY_TEMPLATE,
                "c": NOTICE_CLASS,
                "kind": to.kind,
                "s": state,
                "u": units,
                "at": iso_z(now),
            },
        )


def _append(
    uow: UnitOfWork, to: Bound, actor: str, events: list[NewEvent], correlation_id: str | None
) -> None:
    """Append ``events`` to the binding's stream (the shape of ``notify.send._append``)."""
    version = (
        uow.conn()
        .execute(text("SELECT version FROM cur_core_record WHERE id = :id"), {"id": to.id})
        .scalar_one()
    )
    uow.append(
        stream_id=to.id,
        stream_type=BINDING_STREAM,
        scope="company",
        expected_version=int(version),
        events=events,
        actor=actor,
        source=f"channel:{to.id}",
        correlation_id=correlation_id or new_ulid(),
        causation_id=None,
    )


def _append_sent(uow: UnitOfWork, req: RelayRequest, to: Bound, mac: str, now: datetime) -> None:
    """``Channel.MessageSent`` with ``relay: true``, by the sender: ids and the body MAC only."""
    payload: dict[str, Any] = {
        "message_id": new_ulid(),
        "binding_id": to.id,
        "adapter": to.adapter,
        "direction": "outbound",
        "template_id": RELAY_TEMPLATE,
        "notice_class": EVENT_CLASS,
        "channel_kind": to.kind,
        "relay": True,
        "body_mac": mac,
        "status": "sent",
        "feed_policy": "none",
    }
    event = NewEvent(event_type="Channel.MessageSent", payload=payload, effective_at=now)
    _append(uow, to, req.sender, [event], req.correlation_id)


def _blocked(uow: UnitOfWork, to: Bound, now: datetime) -> None:
    """A ``Blocked`` answer is an opt-out (ADR-0036 d14), once, and never on an end."""
    now_bound = binding(uow.conn(), to.id)
    if now_bound is None or now_bound.state == "ended" or now_bound.consent == "opted_out":
        return
    payload = {"binding_id": to.id, "reason": "blocked", "feed_policy": "none"}
    event = NewEvent(event_type="Binding.OptedOut", payload=payload, effective_at=now)
    _append(uow, to, feed.ACTOR, [event], None)


def _still_allowed(
    uow: UnitOfWork, env: NoticeEnv, req: RelayRequest, who: Candidate
) -> Bound | None:
    """The binding to send to, when the recipient may still be sent to *now*; else ``None``.

    The check made at send time (test 2): a reader who lost access, a record that left the
    ``internal`` class, an account that was disabled, an opt-out or a relay opt-out all stop it.
    """
    conn = uow.conn()
    to = binding(conn, who.binding_id)
    if (
        not usable(to, env.adapters)
        or not person_of(conn, who.account)
        or not can_read_record(uow, req.record_id, who.account)
        or not internal_only(conn, req.record_id)
        or not relay_opted_in(conn, who.binding_id)
    ):
        return None
    return to


def _check(conn: Connection, req: RelayRequest, to: Bound) -> Callable[[], str | None]:
    """Asked before every try of a send: consent, relay opt-in and the kill switches, read fresh."""

    def check() -> str | None:
        if not relay_opted_in(conn, to.id):
            return "opted_out"
        return stop_reason(conn, req.scope, to.id)

    return check


def _one(
    uow: UnitOfWork,
    env: NoticeEnv,
    req: RelayRequest,
    who: Candidate,
    limits: caps.Limits,
    now: datetime,
    past_access: list[Bound],
) -> tuple[str | None, str | None]:
    """Judge and send to one candidate: ``(route, None)`` when it went, ``(None, reason)`` when
    not (``reason`` ``None`` when the recipient is silent: access and consent).

    ``past_access`` receives the binding once the recipient has passed the access check, so that a
    fault later on can still be recorded for that recipient and no one else."""
    conn = uow.conn()
    to = _still_allowed(uow, env, req, who)
    if to is None:
        return None, None
    past_access.append(to)
    nid = notice_id_for(req.message_id, to.id)
    if conn.execute(text("SELECT 1 FROM ch_notice WHERE notice_id = :n"), {"n": nid}).first():
        return None, "done"  # once per message and recipient, however often it is asked
    if caps.killed(conn, req.scope) or kill_switch_on(conn):
        return None, "kill_switch"
    kind, zone = to.kind, env.zone(conn, req.scope)
    sent_today = caps.notices_since(conn, who.account, kind, caps.day_start(now, zone))
    if sent_today >= limits.number(caps.KEY_PER_DAY):
        return None, "day_cap"
    last = caps.last_blocking(conn, who.account, req.record_id)
    if not window_open(last, now, limits.number(caps.KEY_RECORD_WINDOW)):
        return None, "record_window"
    if in_quiet(limits.quiet(kind), now, zone):
        return None, "quiet_hours"  # a relay is not held: it is not sent
    units = segments(req.line, kind)  # by the core count, not the adapter's receipt
    usd = meter.cost_micro(units, limits.price(to.adapter))
    month, project = caps.month_of(now, zone), project_key(req.scope)
    if not meter.allow(conn, limits, project, month, units=units, usd_micro=usd, safety=False):
        return None, "budget"
    mac = body_mac(conn, to.hash_key_id, req.line, now)
    if mac is None:
        return None, "no_key"
    _write_notice(conn, nid, req, to, "queued", units, now)  # recorded and counted before the send
    for crossed in meter.record(conn, limits, project, month, kind, units=units, usd_micro=usd):
        feed.alert(
            uow,
            req.scope,
            f"the {crossed} of channel messages reached {limits.alert_percent} percent of its "
            "monthly cap; at the cap only safety notices are still sent.",
        )
    outcome = deliver(env, env.adapters[to.adapter], to, req.line, _check(conn, req, to))
    if outcome == "ok":
        _append_sent(uow, req, to, mac, env.clock())
        _write_notice(conn, nid, req, to, "sent", units, env.clock())
        return ("sms" if kind == "sms" else "chat"), None
    meter.unrecord(conn, project, month, kind, units=units, usd_micro=usd)
    if outcome == "blocked":
        _blocked(uow, to, env.clock())
    if outcome in ("send_failed", "blocked"):
        _write_notice(conn, nid, req, to, "failed", 0, env.clock())
        return None, "send_failed"
    # stopped before the text went out (a switch, an opt-out): nothing was sent, so no row stays
    # and the relay may be asked for again
    conn.execute(
        text("DELETE FROM ch_notice WHERE notice_id = :n AND state = 'queued'"), {"n": nid}
    )
    return None, outcome


def _remember_fault(uow: UnitOfWork, env: NoticeEnv, req: RelayRequest, to: Bound) -> None:
    """After a fault rolled this recipient's savepoint back, a ``failed`` row (units 0) for the
    message and binding: a text may have gone out before the fault, and a text cannot be recalled,
    so a second command must not send it again. Written in its own savepoint; a fault here is lost
    (the log has the first one). Access and consent reasons are never recorded: only a recipient
    who was past the access check gets a row."""
    nid = notice_id_for(req.message_id, to.id)
    try:
        with uow.conn().begin_nested():
            _write_notice(uow.conn(), nid, req, to, "failed", 0, env.clock())
    except Exception as exc:
        log.warning("a relay fault could not be recorded: %s", type(exc).__name__)


def relay(
    uow: UnitOfWork, env: NoticeEnv, req: RelayRequest, chosen: list[Candidate]
) -> RelayOutcome:
    """Send ``req.line`` to each candidate that still may be sent to; one line to the sender's feed.

    ``chosen`` is read when the choice was made; each one is judged again here. A fault with one
    recipient is counted as ``error`` and the others go on.
    """
    conn = uow.conn()
    limits = caps.Limits(conn, req.scope)
    now = env.clock()
    outcome = RelayOutcome()
    for who in chosen:
        past_access: list[Bound] = []
        try:
            with conn.begin_nested():
                route, reason = _one(uow, env, req, who, limits, now, past_access)
        except RetryableTransactionError:
            raise
        except Exception as exc:  # this recipient only
            log.warning("a relay fault: %s", type(exc).__name__)
            route, reason = None, "error"
            if past_access:
                _remember_fault(uow, env, req, past_access[0])
        if route is not None:
            outcome.sent(route)
        elif reason in SHOWN:
            assert reason is not None
            outcome.stopped(reason)
    report_fallbacks(uow, env, req.scope, limits, now)
    feed.post(uow, req.scope, line_of(req, outcome), record_id=req.record_id)
    return outcome


def line_of(req: RelayRequest, outcome: RelayOutcome) -> str:
    """The feed line of a relay: counts by route and by reason, never a person."""
    about = feed.ref(req.kind_word, req.record_key)
    head = f"Thread message about {about} sent as text: "
    if outcome.reached:
        by = ", ".join(f"{route} {n}" for route, n in sorted(outcome.by_route.items()))
        head += f"{outcome.reached} sent ({by})"
    else:
        head += "none sent"
    if outcome.not_sent:
        why = ", ".join(
            f"{n} {REASON_TEXT.get(reason, reason)}"
            for reason, n in sorted(outcome.not_sent.items())
        )
        head += f"; not sent: {why}"
    return head + "."
