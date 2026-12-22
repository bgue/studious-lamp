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
5. the reserved words, in core, before the grammar (an opt-out also voids a waiting stop-work and
   says so first): an opt-out word (or a STOP press) is only an
   opt-out of EVERY live binding on the sender's address (a number shared by two accounts is one
   phone) and gets one confirmation, nothing else of the message is read; ``START`` re-opts in
   those that a STOP (word or press) silenced, never a web or blocked opt-out; a second STOP
   changes nothing and says nothing; an ended binding changes nothing;
6. the binding of the sender: none (unbound, pending, ambiguous) is one fixed ``unknown_key`` line;
7. the grammar: ``HELP``; ``HALT``, ``Y`` and ``NO`` go to the handlers of S6b behind the seam;
   ``YES <code>`` and the form buttons go to the form handlers, the other form verbs to one more
   (P2-SITEFORMS-S5; a handler left ``None`` answers ``help``);
8. an answer to a form being filled by message (a live fill, a live form plan, or an idle fill)
   is routed to the form handlers and is never a thread post: the routing table is ``_fill_route``
   (P2-SITEFORMS-S6; an opt-out word still wins, and deletes the fill and its answers);
9. a key in the text, or the record in focus, makes a thread post as the person.

A key the sender cannot read, a key that does not exist, an unknown number and every refusal of the
post answer with the same ``unknown_key`` line and the same count of writes: hidden equals missing,
and the reason of a refusal is never sent. A binding that is ``notices_only``, opted out or ended
posts nothing and runs nothing.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from datetime import datetime
from enum import StrEnum
from typing import Final

from tl_core.channels.formfill import store as fill_store
from tl_core.channels.grammar import Parsed, parse_line
from tl_core.channels.inbound import lines, post, replay, session
from tl_core.channels.inbound.env import ReceiveEnv
from tl_core.channels.inbound.handlers import (
    ACTION_CONFIRM,
    ACTION_DECLINE,
    ACTION_STOP,
    FORM_ACTIONS,
    FORM_VERB_KINDS,
    By,
    Handler,
    InboundContext,
)
from tl_core.channels.inbound.sender import Sender, address_hashes, find_live, find_sender
from tl_core.channels.notify import caps
from tl_core.channels.notify.reply import Sent, reply
from tl_core.channels.notify.templates import (
    FORM_IDLE,
    HALT_CANCELLED,
    HELP,
    OPTOUT_CONFIRM,
    OPTOUT_FILL,
    UNKNOWN_KEY,
    render,
)
from tl_core.channels.reserved import first_word, normalise_word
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

log = logging.getLogger(__name__)
KEY_REPLY_HOURS: Final = "channel.reply_max_hours"
KEY_DEDUPE_HOURS: Final = "channel.inbound_dedupe_hours"
#: Replies are metered and counted under the company: the scope of a record would tell where it is.
REPLY_SCOPE: Final = "company"
#: Words of the grammar (ADR-0037 d2) whose acts are not built here: never posted as text.
CONTROL_WORDS: Final = frozenset({"EDIT", "CLEAR"})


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
    from tl_core.channels.stopwork import store as halt_store  # a cycle if read at the top

    conn = uow.conn()
    now = env.clock()
    if caps.killed(conn) or kill_switch_on(conn):
        return _killed(uow, env, adapter, item, now)
    replay_key = replay_id(item.adapter, item.provider_message_id)
    if not replay.first_seen(
        conn, item.adapter, replay_key, now, int(value_of(conn, KEY_DEDUPE_HOURS))
    ):
        return Received.DUPLICATE
    halt_store.lapse(conn, now)  # before the prune: a late ``Y`` must still be told
    session.prune(conn, now)
    if item.sender_is_bot:
        return Received.BOT
    if item.room_kind == "room":
        return Received.ROOM
    hashes = address_hashes(conn, item.adapter, item.sender, now)  # once: one warning per text
    swept = _sweep(uow, env, adapter, item, now, hashes)
    if swept is not None:
        return swept
    found = find_sender(conn, item.adapter, item.sender, now, hashes)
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
        focus=session.focus(conn, found.binding.id, now, hours).record_id or None,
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
    if _word(adapter, item) != "opt_out":
        return Received.KILLED
    if _stop_all(uow, env, item, now, confirm=False) is None:  # no live binding: not a sender
        return Received.KILLED
    return Received.OPTED_OUT


def _word(adapter: ChannelAdapter, item: InboundMessage | InboundInteraction) -> str | None:
    """``opt_out`` (a STOP word or press) or ``start`` (a START text); else ``None``."""
    if isinstance(item, InboundMessage):
        kind = parse_line(item.text, adapter.capabilities.reserved_optout_words).kind
        return kind if kind in ("opt_out", "start") else None
    return "opt_out" if item.kind == "button" and item.action_id == ACTION_STOP else None


def _live(
    uow: UnitOfWork,
    item: InboundMessage | InboundInteraction,
    now: datetime,
    hashes: list[str] | None = None,
) -> list[Sender]:
    """Every live binding on the sender's address, the writing one (``active``) first."""
    found = find_live(uow.conn(), item.adapter, item.sender, now, hashes)
    return sorted(found, key=lambda s: (s.binding.state != "active", s.binding.id))


def _by(item: InboundMessage | InboundInteraction, who: Sender) -> By:
    return By(who.account, f"channel:{who.binding.id}", f"channel:{item.provider_message_id}")


def _confirm(
    uow: UnitOfWork, env: ReceiveEnv, item: InboundMessage | InboundInteraction, to: Sender, t: str
) -> None:
    """The one essential reply, to the first live binding, whatever the day cap and the budget."""
    reply(
        uow,
        env.notice,
        to.binding,
        item.sender,
        t,
        adapter=to.binding.adapter,
        scope=REPLY_SCOPE,
        body=lines.text_of(t),
        essential=True,
    )


def _say_cancelled(
    uow: UnitOfWork, env: ReceiveEnv, item: InboundMessage | InboundInteraction, to: Sender
) -> None:
    """``halt.cancelled`` before the opt-out line. The opt-out never waits for it or fails with it:
    one try and no wait, in a savepoint of its own."""
    try:
        with uow.conn().begin_nested():
            reply(
                uow,
                replace(env.notice, tries=1),
                to.binding,
                item.sender,
                HALT_CANCELLED,
                adapter=to.binding.adapter,
                scope=REPLY_SCOPE,
                body=render(HALT_CANCELLED),
                essential=True,
            )
    except RetryableTransactionError:
        raise
    except Exception as exc:
        log.warning("the stop-work line of an opt-out was not sent: %s", type(exc).__name__)


def _stop_all(
    uow: UnitOfWork,
    env: ReceiveEnv,
    item: InboundMessage | InboundInteraction,
    now: datetime,
    *,
    confirm: bool,
    hashes: list[str] | None = None,
) -> bool | None:
    """Opt out every live binding of the address: ``None`` when there is none, else whether any
    changed. One confirmation when something changed; a repeated STOP changes and says nothing. A
    stop-work that waits for its answer is voided with it, and the person is told so just before
    the confirmation (P2-SITEFORMS-S10)."""
    from tl_core.channels.stopwork import store as halt_store  # a cycle if read at the top

    live = _live(uow, item, now, hashes)
    if not live:
        return None
    reason = "word" if isinstance(item, InboundMessage) else "press"
    changed = False
    filled = False
    stopped = False
    for who in live:  # one OptedOut event per binding that was still opted in
        changed |= env.opt_out(uow, who.binding.id, reason, _by(item, who)).changed
        # stop wins over a form being filled: its answers go in the same unit, changed or not
        filled |= fill_store.delete(uow.conn(), who.binding.id)
        plan = halt_store.live_plan(uow.conn(), who.binding.id, now)
        if plan is not None:  # no later ``Y`` may act on it, not even after a START
            stopped |= halt_store.claim(uow.conn(), who.binding.id, plan, now)
    if changed and confirm:
        if stopped:
            _say_cancelled(uow, env, item, live[0])
        _confirm(uow, env, item, live[0], OPTOUT_FILL if filled else OPTOUT_CONFIRM)
    return changed


#: What a START may undo: the person's own STOP. A web opt-out (a signed-in choice) and a
#: provider block are not the phone's to reverse, and not another account's to reverse either.
START_UNDOES = ("word", "press")


def _start_all(
    uow: UnitOfWork,
    env: ReceiveEnv,
    item: InboundMessage,
    now: datetime,
    hashes: list[str],
) -> Received | None:
    """START re-opts in every live binding of the address that a STOP silenced, with one
    confirmation."""
    live = _live(uow, item, now, hashes)
    if not live:
        return None
    changed = False
    for who in live:
        if who.binding.consent == "opted_out" and who.opt_out_reason in START_UNDOES:
            changed |= env.opt_in(uow, who.binding.id, _by(item, who)).changed
    if not changed:
        return Received.DROPPED
    _confirm(uow, env, item, live[0], lines.START_CONFIRM)
    return Received.STARTED


def _sweep(
    uow: UnitOfWork,
    env: ReceiveEnv,
    adapter: ChannelAdapter,
    item: InboundMessage | InboundInteraction,
    now: datetime,
    hashes: list[str],
) -> Received | None:
    """STOP and START act on the whole address; ``None`` leaves the message to the rest."""
    word = _word(adapter, item)
    if word == "opt_out":
        changed = _stop_all(uow, env, item, now, confirm=True, hashes=hashes)
        if changed is None:
            return None
        return Received.OPTED_OUT if changed else Received.DROPPED
    if word == "start" and isinstance(item, InboundMessage):
        return _start_all(uow, env, item, now, hashes)
    return None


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


def _text(
    uow: UnitOfWork, ctx: InboundContext, item: InboundMessage, parsed: Parsed, hours: int
) -> Received:
    binding = ctx.binding
    # an opt-out word and START never reach here: ``_sweep`` took them for the whole address
    if binding.consent == "opted_out":  # nothing runs; a stop-work gets the one opt-out line
        fill_store.delete(uow.conn(), binding.id)  # a web opt-out left a fill: its answers go
        if parsed.kind == "halt":
            _say(uow, ctx, OPTOUT_CONFIRM, essential=True)
        return Received.DROPPED
    if binding.state != "active" or binding.consent != "opted_in":
        return Received.DROPPED  # a crew phone (notices only) posts and runs nothing
    if parsed.kind == "help":
        _say(uow, ctx, HELP)
        return Received.HELPED
    if parsed.kind == "halt":  # the area is matched on the typed words, not the folded parse
        return _handled(uow, replace(ctx, text=item.text), ctx.env.halt, parsed)
    routed = _fill_route(uow, ctx, item, parsed)
    if routed is not None:
        return routed
    if parsed.kind in ("confirm", "decline"):
        return _handled(uow, ctx, getattr(ctx.env, parsed.kind), parsed)
    if parsed.kind == "yes":  # a form's keyed confirm: never posted, never a system line
        return _handled(uow, ctx, ctx.env.form_confirm, parsed, system=False)
    if parsed.kind in FORM_VERB_KINDS:
        return _handled(uow, ctx, ctx.env.form_verb, parsed, system=False)
    if first_word(item.text) in CONTROL_WORDS:  # grammar of the later slices: control, not text
        _say(uow, ctx, HELP)
        return Received.HELPED
    return _thread(uow, ctx, item, parsed, hours)


def _idle(uow: UnitOfWork, ctx: InboundContext) -> Received:
    """A message met an idle fill: the row and any review of it go, and the one line is the answer.
    Nothing is posted and nothing runs."""
    from tl_core.channels.formplan import store as plan_store  # a cycle if read at the top

    conn = uow.conn()
    fill_store.delete(conn, ctx.binding.id)
    plan = plan_store.live(conn, ctx.binding.id, ctx.at)
    if plan is not None:
        plan_store.void(conn, plan)
    _say(uow, ctx, FORM_IDLE, essential=True)
    return Received.HANDLED


#: What a message may be while a form is being filled, by the parse kind (P2-SITEFORMS-S6).
_ANSWER_KINDS: Final = frozenset({"free", "key"})
#: The only parse kinds that go their way while a stop-work waits (with a bare ``yes``). An allow
#: list, so a kind added to the grammar is held until somebody lets it through.
PASS_BY_STOP: Final = frozenset({"confirm", "decline", "halt", "help", "opt_out", "start"})
_IDLE_KINDS: Final = frozenset({"back", "skip", "save", "free", "key", "confirm", "decline", "yes"})


def _fill_route(
    uow: UnitOfWork, ctx: InboundContext, item: InboundMessage, parsed: Parsed
) -> Received | None:
    """The routing of a message while a stop-work waits or a form is filled, after ``HELP`` and
    ``HALT`` (``None``: the message goes the way it always went). ``form_answer`` left ``None``
    answers ``help``, never the thread. Stop wins (P2-SITEFORMS-S10): the first four rows come
    before the fill is even read, and every write unit is serialised, so no ``HALT`` can come in
    between this read and the act.

    ====================  ===============================================================
    stop-work waiting       ``confirm``, bare ``yes``: the stop-work is confirmed;
                            :data:`PASS_BY_STOP` goes its way; EVERY other kind, and every
                            form press, gets the stop question again and nothing else
    stop-work expired       ``confirm``, bare ``yes``: the confirm handler (nothing to stop);
                            ``decline`` forgets it
    ``confirm``, ``decline``  else a live fill or form plan:
                            ``form_answer``
    ``yes``                 a live form plan: ``form_confirm`` (unchanged); else a live fill and
                            no code: ``form_answer``; else ``form_confirm``
    ``free``, ``key``       a live fill, a live form plan: ``form_answer``, with the typed text
    an idle fill            ``back skip save free key confirm decline yes``: the row goes, one
                            line ``form.idle``; ``forms`` and ``fill``: the row goes silently
    ====================  ===============================================================
    """
    from tl_core.channels.formplan import store as plan_store  # a cycle if read at the top
    from tl_core.channels.stopwork import store as halt_store

    conn, now, kind = uow.conn(), ctx.at, parsed.kind
    # the word YES alone (an emoji or punctuation after it is trimmed), never ``YES-1234``
    bare_yes = kind == "yes" and parsed.target is None and normalise_word(item.text) == "YES"
    if halt_store.live_plan(conn, ctx.binding.id, now):
        if bare_yes:
            return _handled(uow, ctx, ctx.env.confirm, Parsed("confirm"))
        if kind not in PASS_BY_STOP:
            return _ask_stop(uow, ctx, parsed)
        return None  # the stop-work wins ``Y`` and ``NO``, before a fill, live or idle
    if (kind == "confirm" or bare_yes) and halt_store.lapsed(conn, ctx.binding.id, now):
        return _handled(uow, ctx, ctx.env.confirm, Parsed("confirm"), system=False)
    if kind == "decline":
        halt_store.clear_lapsed(conn, ctx.binding.id, now)
    held = fill_store.state(conn, ctx.binding.id, now)
    if held == "expired":
        if kind in ("forms", "fill"):
            fill_store.delete(conn, ctx.binding.id)  # the verb runs on a clean slate
            return None
        return _idle(uow, ctx) if kind in _IDLE_KINDS else None
    plan = plan_store.live(conn, ctx.binding.id, now) is not None
    if kind in ("confirm", "decline"):
        wanted = held == "live" or plan
    elif kind == "yes":
        wanted = held == "live" and not plan and parsed.target is None
    else:
        wanted = kind in _ANSWER_KINDS and (held == "live" or plan)
    if not wanted:
        return None
    # the typed words reach the form handler only; never a thread, never the focus
    return _handled(uow, replace(ctx, text=item.text), ctx.env.form_answer, parsed, system=False)


def _ask_stop(uow: UnitOfWork, ctx: InboundContext, parsed: Parsed) -> Received:
    from tl_core.channels.stopwork.confirm import ask_again  # a cycle if read at the top

    return _handled(uow, ctx, ask_again, parsed, system=False)


def _press(uow: UnitOfWork, ctx: InboundContext, item: InboundInteraction) -> Received:
    if item.kind != "button":  # a reaction is not built, a leave never opts out a direct binding
        return Received.IGNORED
    binding = ctx.binding
    if binding.state != "active" or binding.consent != "opted_in":
        return Received.DROPPED
    if item.action_id == ACTION_CONFIRM:
        return _handled(uow, ctx, ctx.env.confirm, Parsed("confirm"))
    if item.action_id == ACTION_DECLINE:
        return _handled(uow, ctx, ctx.env.decline, Parsed("decline"))
    base, _, press_id = (item.action_id or "").partition(":")
    if base in FORM_ACTIONS:  # the handler reads the button from ``ctx.interaction``
        from tl_core.channels.stopwork import store as halt_store  # a cycle if read at the top

        if halt_store.live_plan(uow.conn(), binding.id, ctx.at):
            return _ask_stop(uow, ctx, Parsed("yes"))
        return _handled(
            uow, ctx, ctx.env.form_press, Parsed("yes", press_id[:16] or None), system=False
        )
    return Received.IGNORED


def _refuse(uow: UnitOfWork, ctx: InboundContext) -> Received:
    """The one answer to every refusal: the line of a key nobody may read. Never the reason."""
    _say(uow, ctx, UNKNOWN_KEY)
    return Received.REFUSED


def _handled(
    uow: UnitOfWork,
    ctx: InboundContext,
    handler: Handler | None,
    parsed: Parsed,
    *,
    system: bool = True,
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
    if system and ctx.focus is not None:  # the one system line of a grammar act, in the focus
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
        if not current.record_id:  # none, or cleared by the purge of an idle fill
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
