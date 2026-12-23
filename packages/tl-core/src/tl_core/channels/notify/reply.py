"""The one way a reply to a person's own text is sent (ADR-0038 d3; README D24).

``send_notice`` of S3 is about a record and a recipient account, so it cannot answer a sender about
no record, or a sender with no account. :func:`reply` is that: it sends one fixed line to an
address through the same ``deliver`` (retry budget, injected clock and wait, the kill switch read
before every try), counts the units in ``ch_meter`` and the day's count, and for a bound person
writes ``Channel.MessageSent`` (ids and the body MAC only).

* A reply to a bound person is a ``blocking`` notice with no record: its row in ``ch_notice`` has an
  empty record id and key, so it counts toward the person's cap of the day; it is not held by it
  unless it is not ``essential``. The opt-out confirmation, the ``START`` line and the stop-work
  echo are ``essential``: the day cap and the budget stop never keep them from the person. A
  prompt of a live form fill passes ``day_cap=False``: it is a reply in a conversation the person
  started, so the cap of the day does not hold it, but the budget and the kill switch do.
* A reply to a sender with no binding is the fixed ``unknown_key`` line, metered under the scope
  ``company``. Nothing limits replies per address: no inbound route exists (D2), so a reply cannot
  be provoked from outside (DEFERRED row with the route).
* The send happens in the caller's unit of work, so a rollback after it repeats the send; callers
  send last. The provider message ref is returned (the stop-work press needs it).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from sqlalchemy import text

from tl_core.channels.limits import segments
from tl_core.channels.notify import caps, feed, meter
from tl_core.channels.notify.classes import KIND_OF_ADDRESS
from tl_core.channels.notify.send import (
    Bound,
    NoticeEnv,
    NoticeRequest,
    append_binding_events,
    binding,
    body_mac,
    deliver,
    project_key,
    write_notice,
)
from tl_core.channels.notify.templates import render
from tl_core.channels.types import (
    Address,
    ChannelAction,
    ChannelAdapter,
    OutboundMessage,
    SendReceipt,
)
from tl_core.integration.killswitch import kill_switch_on
from tl_core.ledger import NewEvent
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid

MAX_REPLY_ACTIONS = 3


@dataclass(frozen=True)
class Sent:
    """How a reply went. ``ref`` is the provider message ref when it was sent."""

    template_id: str
    sent: bool
    units: int = 0
    ref: str | None = None
    #: Why it was not sent: ``kill_switch``, ``day_cap``, ``budget``, ``no_key``, ``blocked``,
    #: ``send_failed`` or ``no_adapter``.
    reason: str | None = None


class _Recorder:
    """The adapter, adding the buttons and remembering the receipt (``deliver`` returns a word)."""

    def __init__(self, inner: ChannelAdapter, actions: tuple[ChannelAction, ...]) -> None:
        self._inner = inner
        self._actions = actions
        self.receipt: SendReceipt | None = None

    def send(self, message: OutboundMessage) -> SendReceipt:
        if self._actions:
            message = message.model_copy(update={"actions": self._actions})
        self.receipt = self._inner.send(message)
        return self.receipt


def _blocked_out(uow: UnitOfWork, to: Bound, now: datetime) -> None:
    """A block is an opt-out (ADR-0036 d14), once, and never on an ended binding."""
    now_bound = binding(uow.conn(), to.id)
    if now_bound is not None and now_bound.state != "ended" and now_bound.consent != "opted_out":
        event = NewEvent(
            event_type="Binding.OptedOut",
            payload={"binding_id": to.id, "reason": "blocked", "feed_policy": "none"},
            effective_at=now,
        )
        append_binding_events(uow, to.id, [event])


def reply(
    uow: UnitOfWork,
    env: NoticeEnv,
    to: Bound | None,
    address: Address,
    template_id: str,
    *,
    adapter: str,
    scope: str,
    body: str | None = None,
    actions: Sequence[ChannelAction] = (),
    essential: bool = False,
    day_cap: bool = True,
) -> Sent:
    """Send the fixed line ``template_id`` (or ``body``, already rendered) to ``address``.

    ``to`` is the sender's binding, or ``None`` for a sender with no binding. ``adapter`` is the
    adapter name the message came in on. Nothing is raised for a refusal; ``Sent.reason`` says it.
    ``day_cap=False`` skips only the per-person cap of the day (a prompt of a fill the person
    started); the kill switch and the monthly budget still stop the line, and it is still counted.
    """
    conn = uow.conn()
    chosen = env.adapters.get(adapter)
    if chosen is None:
        return Sent(template_id, False, reason="no_adapter")
    line = render(template_id) if body is None else body
    kind = KIND_OF_ADDRESS[address.kind]
    now = env.clock()
    limits = caps.Limits(conn, scope)
    if caps.killed(conn, scope) or kill_switch_on(conn):
        return Sent(template_id, False, reason="kill_switch")
    units = segments(line, kind)
    month = caps.month_of(now, env.zone(conn, scope))
    usd = meter.cost_micro(units, limits.price(adapter))
    account = None
    if to is not None:
        found = conn.execute(
            text("SELECT account FROM cur_channel_binding WHERE id = :b"), {"b": to.id}
        ).first()
        account = None if found is None else str(found.account)
    if not essential:
        if account is not None and day_cap:
            since = caps.day_start(now, env.zone(conn, scope))
            used = caps.notices_since(conn, account, kind, since)
            if used >= limits.number(caps.KEY_PER_DAY):
                return Sent(template_id, False, reason="day_cap")
        if not meter.allow(
            conn, limits, project_key(scope), month, units=units, usd_micro=usd, safety=False
        ):
            return Sent(template_id, False, reason="budget")
    mac = None
    if to is not None:
        mac = body_mac(conn, to.hash_key_id, line, now)
        if mac is None:
            return Sent(template_id, False, reason="no_key")
    peer = to or Bound("", adapter, address.kind, 1, "active", "opted_in", address.value)
    peer = replace(peer, address=address.value)  # the address of this message, not a stored one
    recorder = _Recorder(chosen, tuple(actions)[:MAX_REPLY_ACTIONS])

    def check() -> str | None:
        return "kill_switch" if caps.killed(conn, scope) or kill_switch_on(conn) else None

    outcome = deliver(env, recorder, peer, line, check)  # type: ignore[arg-type]
    if outcome != "ok" or recorder.receipt is None:
        if outcome == "blocked" and to is not None:
            _blocked_out(uow, to, now)
        return Sent(template_id, False, reason=outcome)
    for crossed in meter.record(
        conn, limits, project_key(scope), month, kind, units=units, usd_micro=usd
    ):
        feed.alert(
            uow,
            scope,
            f"the {crossed} of channel messages reached {limits.alert_percent} percent of its "
            "monthly cap; at the cap only safety notices are still sent.",
        )
    if to is not None:
        req = NoticeRequest("", "", "record", scope, "blocking", template_id)
        write_notice(conn, new_ulid(), req, to, "sent", units, now)
        sent_event = NewEvent(
            event_type="Channel.MessageSent",
            payload={
                "message_id": new_ulid(),
                "binding_id": to.id,
                "adapter": adapter,
                "direction": "outbound",
                "template_id": template_id,
                "channel_kind": kind,
                "relay": False,
                "body_mac": mac,
                "status": "sent",
                "feed_policy": "none",
            },
            effective_at=now,
        )
        append_binding_events(uow, to.id, [sent_event])
    return Sent(template_id, True, units, recorder.receipt.provider_message_id)
