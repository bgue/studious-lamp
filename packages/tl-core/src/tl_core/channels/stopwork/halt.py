"""``HALT <permit key or area>``: plan, tell the parties, echo (ADR-0037 d9; README D8, D13).

Order at receipt, all in the one unit of ``receive``:

1. the standing of the binding (kill switch, ended, opted out: a stop-work from an opted-out
   binding gets the single opt-out line and nothing else, ADR-0037 d9);
2. the target text is cleaned and read as the sender (``plan.resolve_target``); no text asks the one
   question ``halt.which``; no permit says ``halt.none`` and nothing else happens (no row, no
   fan-out); more than the cap of permits says ``halt.toomany``;
3. a binding that has had ``MAX_PER_HOUR`` echoes in the last hour gets the fixed line
   ``halt.limit`` (essential) and nothing else (no plan, no fan-out) when the ``HALT`` is a repeat:
   every permit it names has parties and all of them were told already. A ``HALT`` that names a
   permit with somebody not yet told is never refused by the cap;
4. the plan row is stored (ten minutes by the injected clock; a plan the binding held before is
   replaced, and an earlier echo's button no longer fits);
5. ``fanout.safety`` tells the parties on their own routes (``issued_by`` and the holders of
   ``permits.suspend``, less the sender): one notice per permit per party inside
   ``channel.inbound_dedupe_hours``, whoever sends the ``HALT`` and however often, so a repeat, a
   ``NO`` first or a second sender tells nobody again; a new permit, or a window that has passed,
   tells them;
6. the echo goes to the sender with the two chat buttons where the adapter has buttons, and its
   provider ref is recorded in the plan (the one message a press may answer). When every named
   permit's parties were told already, the fixed line ``halt.told`` goes to the sender just before
   the echo, so the echo stays the last message.

The parties are told before the echo, as the spec orders it, so the fan-out is the last write that
tells anyone but the sender; the echo and the ref follow it and raise nothing a caller rolls back
for (a send that cannot be made answers ``Sent.reason``). An echo that could not be sent voids the
plan: a ``Y`` confirms only what the sender was shown.
"""

from __future__ import annotations

import unicodedata
from datetime import timedelta

from tl_core.channels.grammar import MAX_TARGET_CHARS, Parsed
from tl_core.channels.inbound import lines as inbound_lines
from tl_core.channels.inbound.handlers import (
    ACTION_CONFIRM,
    ACTION_DECLINE,
    InboundContext,
    Reply,
)
from tl_core.channels.inbound.post import clean_body
from tl_core.channels.notify import fanout
from tl_core.channels.notify.templates import OPTOUT_CONFIRM
from tl_core.channels.reserved import normalise_word
from tl_core.channels.stopwork import answer, lines, store
from tl_core.channels.stopwork.plan import PermitRef, TooManyPermits, resolve_target
from tl_core.channels.types import ChannelAction
from tl_core.integration.actor_access import viewer_of
from tl_core.uow import UnitOfWork


def _buttons(ctx: InboundContext) -> tuple[ChannelAction, ...]:
    adapter = ctx.env.adapters.get(ctx.binding.adapter)
    if adapter is None or "buttons" not in adapter.capabilities.actions:
        return ()
    return (
        ChannelAction(id=ACTION_CONFIRM, label=lines.LABEL_SUSPEND),
        ChannelAction(id=ACTION_DECLINE, label=lines.LABEL_CANCEL),
    )


#: How many echoes (plans shown) a binding may have in an hour; a small fixed cap, no setting.
MAX_PER_HOUR = 5
_HOUR = timedelta(hours=1)
_VERB = "HALT"
_AFTER_VERB = " ,:;.-\t\n"


def typed_target(ctx: InboundContext, parsed: Parsed) -> str:
    """The words the sender typed after ``HALT``, cleaned (``clean_body``), nothing else changed.

    The parse folds its target (accents and edge marks gone), which would match more than the
    area the sender named; the typed words are matched exactly instead (README D13). Without the
    text (a handler called directly) the parse's target stands.
    """
    if ctx.text is None:
        return clean_body(parsed.target or "")
    raw = clean_body(ctx.text)
    letters = ""
    for i, char in enumerate(raw):
        letters += normalise_word(char)  # nothing for a mark, a space or a format character
        if len(letters) >= len(_VERB):
            if letters != _VERB:
                break
            rest = raw[i + 1 :]
            while rest and (
                rest[0] in _AFTER_VERB
                or unicodedata.combining(rest[0])
                or unicodedata.category(rest[0]) == "Cf"
            ):
                rest = rest[1:]
            return rest.strip()[:MAX_TARGET_CHARS]
    return clean_body(parsed.target or "")


def handle_halt(uow: UnitOfWork, ctx: InboundContext, parsed: Parsed) -> Reply:
    """Plan a stop-work for the permits ``parsed.target`` names; see the module text."""
    why = answer.standing(uow, ctx)
    if why == "opted_out":
        return answer.say(uow, ctx, (OPTOUT_CONFIRM, inbound_lines.text_of(OPTOUT_CONFIRM)))
    if why is not None:
        return answer.silent(lines.WHICH, why)
    conn = uow.conn()
    typed = typed_target(ctx, parsed)  # cleaned, before any database use
    if not typed:
        return answer.say(uow, ctx, lines.fixed(lines.WHICH))
    try:
        found = resolve_target(conn, viewer_of(conn, ctx.account), typed)
    except TooManyPermits:
        return answer.say(uow, ctx, lines.fixed(lines.TOOMANY))
    if not found:
        return answer.say(uow, ctx, lines.fixed(lines.NONE))
    if store.echoes_since(conn, ctx.binding.id, ctx.at - _HOUR) >= MAX_PER_HOUR and not (
        fanout.untold(conn, ctx.env.notice, [p.id for p in found], ctx.account)
    ):  # the cap holds back repeats only: a first notice about a permit is never refused
        return answer.say(uow, ctx, lines.fixed(lines.LIMIT))
    store.save(conn, ctx.binding.id, [p.id for p in found], ctx.at)
    plan = store.live_plan(conn, ctx.binding.id, ctx.at)
    assert plan is not None
    # the parties first, in the same unit, before the echo; each is told once per permit per window
    told = fanout.safety(uow, ctx.env.notice, [p.id for p in found], ctx.account)
    if all(p.id in told.already for p in found):  # the site was told earlier: say so, then the echo
        answer.say(uow, ctx, lines.fixed(lines.TOLD))
    return _echo(uow, ctx, plan, found)


def _echo(uow: UnitOfWork, ctx: InboundContext, plan: store.Plan, found: list[PermitRef]) -> Reply:
    sent = answer.say(uow, ctx, lines.echo([p.key for p in found]), _buttons(ctx))
    conn = uow.conn()
    if sent.sent and sent.ref is not None:
        store.set_echo_ref(conn, ctx.binding.id, plan, sent.ref)
    else:  # the sender was not shown the plan: it confirms nothing
        store.claim(conn, ctx.binding.id, plan, ctx.at)
    return sent
