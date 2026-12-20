"""``receive``: the one door of text into Throughline in this slice (ADR-0035 d4, ADR-0036 d4,
ADR-0037 d1, d2, d9, d17; README D2, D8; Sec-1, 3, 4, 5, 12).

Nothing authenticates a sender beyond the adapter's parse, so no route, tool, CLI group or module
may call this (a test scans the tree). One call is one unit of work, in this order:

1. the adapter's parse (a request that is none of its own is ``unparsed``);
2. the kill switch (on: stop wins, so an opt-out word from a bound sender is still recorded, with no
   send and no other routing; everything else, ``HALT`` included, is not read, stored or acted on
   and nothing is consumed: the provider's redelivery after the switch is off is handled);
3. dedupe by the replay row, written in this unit (a duplicate answers as success, writes nothing);
4. a bot, and a message from a room (rooms are not built), are dropped;
5. the binding of the sender: none (unbound, pending, ambiguous) is one fixed ``unknown_key`` line;
6. the reserved words, in core, before the grammar: an opt-out word is only an opt-out and gets one
   confirmation, nothing else of the message is read; ``START`` re-opts in (the one act of an
   opted-out binding); an ended binding changes nothing;
7. the grammar: ``HELP``; ``HALT``, ``Y`` and ``NO`` go to the handlers of S6b behind the seam;
8. a key in the text, or the record in focus, makes a thread post as the person.

A key the sender cannot read, a key that does not exist, an unknown number and every refusal of the
post answer with the same ``unknown_key`` line and the same count of writes: hidden equals missing,
and the reason of a refusal is never sent. A binding that is ``notices_only``, opted out or ended
posts nothing and runs nothing.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from enum import StrEnum
from typing import Final

from tl_core.channels.grammar import Parsed, parse_line
from tl_core.channels.inbound import lines, post, replay, session
from tl_core.channels.inbound.env import ReceiveEnv
from tl_core.channels.inbound.handlers import (
    ACTION_CONFIRM,
    ACTION_DECLINE,
    ACTION_STOP,
    By,
    Handler,
    InboundContext,
)
from tl_core.channels.inbound.sender import Sender, find_sender
from tl_core.channels.notify import caps
from tl_core.channels.notify.reply import Sent, reply
from tl_core.channels.notify.templates import HELP, OPTOUT_CONFIRM, UNKNOWN_KEY
from tl_core.channels.reserved import first_word
from tl_core.channels.types import (
    ChannelAdapter,
    ChannelRequest,
    InboundInteraction,
    InboundMessage,
    replay_id,
)
from tl_core.integration.killswitch import kill_switch_on
from tl_core.services.errors import RetryableTransactionError
from tl_core.settings.resolver import value_of
from tl_core.uow import UnitOfWork

KEY_REPLY_HOURS: Final = "channel.reply_max_hours"
KEY_DEDUPE_HOURS: Final = "channel.inbound_dedupe_hours"
#: Replies are metered and counted under the company: the scope of a record would tell where it is.
REPLY_SCOPE: Final = "company"
#: Words of the grammar (ADR-0037 d2) whose acts are not built here: never posted as text.
CONTROL_WORDS: Final = frozenset({"YES", "EDIT", "CLEAR"})


class Received(StrEnum):
    """What ``receive`` did with a request (for tests and the caller's log; never sent)."""

    UNPARSED = "unparsed"
    KILLED = "killed"
    DUPLICATE = "duplicate"
    BOT = "bot"
    ROOM = "room"
    UNKNOWN_SENDER = "unknown_sender"
    DROPPED = "dropped"
    OPTED_OUT = "opted_out"
    STARTED = "started"
    HELPED = "helped"
    POSTED = "posted"
    FOCUSED = "focused"
    REFUSED = "refused"
    STALE = "stale"
    HANDLED = "handled"
    IGNORED = "ignored"


def receive(env: ReceiveEnv, adapter_name: str, request: ChannelRequest) -> Received:
    """Read one inbound request of ``adapter_name`` and act on it, in one unit of work."""
    adapter = env.adapters.get(adapter_name)
    if adapter is None:
        return Received.UNPARSED
    item = adapter.parse_inbound(request)
    if item is None or item.adapter != adapter_name:
        return Received.UNPARSED
    with env.open_uow() as uow:
        return _receive(uow, env, adapter, item)


def _receive(
    uow: UnitOfWork,
    env: ReceiveEnv,
    adapter: ChannelAdapter,
    item: InboundMessage | InboundInteraction,
) -> Received:
    conn = uow.conn()
    now = env.clock()
    if caps.killed(conn) or kill_switch_on(conn):
        return _killed(uow, env, adapter, item, now)
    replay_key = replay_id(item.adapter, item.provider_message_id)
    if not replay.first_seen(
        conn, item.adapter, replay_key, now, int(value_of(conn, KEY_DEDUPE_HOURS))
    ):
        return Received.DUPLICATE
    session.prune(conn, now)
    if item.sender_is_bot:
        return Received.BOT
    if item.room_kind == "room":
        return Received.ROOM
    found = find_sender(conn, item.adapter, item.sender, now)
    if found is None or found.binding.state == "ended":
        return _stranger(uow, env, item, found)
    by = By(found.account, f"channel:{found.binding.id}", f"channel:{item.provider_message_id}")
    hours = int(value_of(conn, KEY_REPLY_HOURS))
    ctx = InboundContext(
        env=env,
        binding=found.binding,
        account=found.account,
        address=item.sender,
        message_id=item.provider_message_id,
        replay_id=replay_key,
        at=now,
        focus=session.focus(conn, found.binding.id, now, hours).record_id,
        interaction=item if isinstance(item, InboundInteraction) else None,
        by=by,
    )
    if isinstance(item, InboundInteraction):
        return _press(uow, ctx, item)
    parsed = parse_line(item.text, adapter.capabilities.reserved_optout_words)
    return _text(uow, ctx, item, parsed, hours)


def _killed(
    uow: UnitOfWork,
    env: ReceiveEnv,
    adapter: ChannelAdapter,
    item: InboundMessage | InboundInteraction,
    now: datetime,
) -> Received:
    """The kill switch is on: stop wins. An opt-out from a bound sender is recorded (no send, no
    replay row, no other routing); everything else is not read, stored or acted on."""
    if item.sender_is_bot or item.room_kind == "room":
        return Received.KILLED
    if isinstance(item, InboundMessage):
        words = adapter.capabilities.reserved_optout_words
        stop = parse_line(item.text, words).kind == "opt_out"
    else:
        stop = item.kind == "button" and item.action_id == ACTION_STOP
    if not stop:
        return Received.KILLED
    found = find_sender(uow.conn(), item.adapter, item.sender, now)
    if found is None or found.binding.state not in ("active", "notices_only"):
        return Received.KILLED
    by = By(found.account, f"channel:{found.binding.id}", f"channel:{item.provider_message_id}")
    env.opt_out(uow, found.binding.id, "word" if isinstance(item, InboundMessage) else "press", by)
    return Received.OPTED_OUT


def _say(
    uow: UnitOfWork, ctx: InboundContext, template_id: str, *, essential: bool = False
) -> Sent:
    return reply(
        uow,
        ctx.env.notice,
        ctx.binding,
        ctx.address,
        template_id,
        adapter=ctx.binding.adapter,
        scope=REPLY_SCOPE,
        body=lines.text_of(template_id),
        essential=essential,
    )


def _stranger(
    uow: UnitOfWork,
    env: ReceiveEnv,
    item: InboundMessage | InboundInteraction,
    found: Sender | None,
) -> Received:
    """An unbound sender, or an ended binding: one fixed line, and nothing else is looked up."""
    if isinstance(item, InboundInteraction):
        return Received.UNKNOWN_SENDER
    template = UNKNOWN_KEY
    if found is not None:  # an ended binding: a STOP changes nothing, a START says to link again
        parsed = parse_line(
            item.text, env.adapters[item.adapter].capabilities.reserved_optout_words
        )
        by = By(found.account, f"channel:{found.binding.id}", f"channel:{item.provider_message_id}")
        if parsed.kind == "opt_out":
            env.opt_out(uow, found.binding.id, "word", by)  # changed=False: nothing is written
            return Received.DROPPED
        if parsed.kind == "start":
            template = lines.START_ENDED
    reply(
        uow,
        env.notice,
        None,
        item.sender,
        template,
        adapter=item.adapter,
        scope=REPLY_SCOPE,
        body=lines.text_of(template),
    )
    return Received.UNKNOWN_SENDER


def _opt_out(uow: UnitOfWork, ctx: InboundContext, reason: str) -> Received:
    """An opt-out is exactly one confirmation; a second one (already out) says nothing."""
    done = ctx.env.opt_out(uow, ctx.binding.id, reason, ctx.by)
    if not done.changed:
        return Received.DROPPED
    _say(uow, ctx, OPTOUT_CONFIRM, essential=True)
    return Received.OPTED_OUT


def _text(
    uow: UnitOfWork, ctx: InboundContext, item: InboundMessage, parsed: Parsed, hours: int
) -> Received:
    binding = ctx.binding
    if parsed.kind == "opt_out":  # first, whatever the state: stop wins
        return _opt_out(uow, ctx, "word")
    if parsed.kind == "start":  # one confirmation when it changed something, else nothing
        if binding.consent != "opted_out":
            return Received.DROPPED
        if ctx.env.opt_in(uow, binding.id, ctx.by).changed:
            _say(uow, ctx, lines.START_CONFIRM, essential=True)
            return Received.STARTED
        return Received.DROPPED
    if binding.consent == "opted_out":  # nothing runs; a stop-work gets the one opt-out line
        if parsed.kind == "halt":
            _say(uow, ctx, OPTOUT_CONFIRM, essential=True)
        return Received.DROPPED
    if binding.state != "active" or binding.consent != "opted_in":
        return Received.DROPPED  # a crew phone (notices only) posts and runs nothing
    if parsed.kind == "help":
        _say(uow, ctx, HELP)
        return Received.HELPED
    if parsed.kind in ("halt", "confirm", "decline"):
        if parsed.kind == "halt":  # the area is matched on the typed words, not the folded parse
            ctx = replace(ctx, text=item.text)
        handler = getattr(ctx.env, parsed.kind)
        return _handled(uow, ctx, handler, parsed)
    if first_word(item.text) in CONTROL_WORDS:  # grammar of the later slices: control, not text
        _say(uow, ctx, HELP)
        return Received.HELPED
    return _thread(uow, ctx, item, parsed, hours)


def _press(uow: UnitOfWork, ctx: InboundContext, item: InboundInteraction) -> Received:
    if item.kind != "button":  # a reaction is not built, a leave never opts out a direct binding
        return Received.IGNORED
    if item.action_id == ACTION_STOP:
        return _opt_out(uow, ctx, "press")
    binding = ctx.binding
    if binding.state != "active" or binding.consent != "opted_in":
        return Received.DROPPED
    if item.action_id == ACTION_CONFIRM:
        return _handled(uow, ctx, ctx.env.confirm, Parsed("confirm"))
    if item.action_id == ACTION_DECLINE:
        return _handled(uow, ctx, ctx.env.decline, Parsed("decline"))
    return Received.IGNORED


def _refuse(uow: UnitOfWork, ctx: InboundContext) -> Received:
    """The one answer to every refusal: the line of a key nobody may read. Never the reason."""
    _say(uow, ctx, UNKNOWN_KEY)
    return Received.REFUSED


def _handled(
    uow: UnitOfWork, ctx: InboundContext, handler: Handler | None, parsed: Parsed
) -> Received:
    if handler is None:  # S6b is not wired: the one fixed help line
        _say(uow, ctx, HELP)
        return Received.HELPED
    try:
        with uow.conn().begin_nested():  # a handler that raises takes its own writes with it
            handler(uow, ctx, parsed)
    except RetryableTransactionError:
        raise
    except Exception:  # any refusal, ActAsPersonRefused included: no reason leaves the server
        return _refuse(uow, ctx)
    if ctx.focus is not None:  # the one system line of a grammar act, in the thread in focus
        try:
            with uow.conn().begin_nested():
                post.post_system(uow, ctx, ctx.focus, lines.SYSTEM_LINES[parsed.kind])
        except RetryableTransactionError:
            raise
        except Exception:  # the thread is off or the record is gone: the act stands
            pass
    return Received.HANDLED


def _thread(
    uow: UnitOfWork, ctx: InboundContext, item: InboundMessage, parsed: Parsed, hours: int
) -> Received:
    conn = uow.conn()
    now = ctx.at
    if parsed.kind == "key":
        assert parsed.target is not None
        target = post.find_by_key(uow, ctx.account, parsed.target)
        if target is None:
            return _refuse(uow, ctx)
        session.set_focus(conn, ctx.binding.id, target.id, now, hours)
        body = post.clean_body(item.text)
        if body.upper().strip(" .,:;!?-") == parsed.target:  # a bare key only sets the focus
            return Received.FOCUSED
    else:
        current = session.focus(conn, ctx.binding.id, now, hours)
        if current.record_id is None:
            _say(uow, ctx, lines.REPLY_STALE if current.stale else HELP)
            return Received.STALE if current.stale else Received.HELPED
        target = post.find_by_id(uow, ctx.account, current.record_id)
        if target is None:
            return _refuse(uow, ctx)
        body = post.clean_body(item.text)
    if not body:  # nothing a thread can hold is left of the text: the one help line
        _say(uow, ctx, HELP)
        return Received.HELPED
    try:
        with conn.begin_nested():
            post.post_as_person(uow, ctx, target, body)
    except RetryableTransactionError:
        raise
    except Exception:  # ActAsPersonRefused, a thread that is off, a record gone: one line
        return _refuse(uow, ctx)
    return Received.POSTED
