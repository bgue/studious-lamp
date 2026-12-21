"""``YES <code>`` and the buttons of a form's review (P2-SITEFORMS-S5; ADR-0037 d5, d9, d14).

Core holds the confirm and no form logic. ``handle_yes`` and ``handle_press`` fit the
``form_confirm`` and ``form_press`` fields of ``ReceiveEnv`` once U4b2 binds the form's run
(``functools.partial``).
A text or a press confirms only the one live, unused form plan of the binding it came from, once,
within the plan's life, and only with the right keyed code (``code.py``). In this order:

1. ``answer.standing``: an opt-out, the kill switch or a binding that cannot act get the one fixed
   line of the stop-work (nothing counted, nothing run);
2. the lock: ten wrong tries in a UTC day answer ``form.locked`` to everything (``lock.py``);
3. the plan: none, used, expired, voided or of another kind answers ``form.expired`` and counts
   nothing; so does a message that already acted (an event of this binding with this message's
   correlation id: the message id is the dedupe, as in ``stopwork.confirm``);
4. the try is charged FIRST (``store.charge``: one conditional update that takes the plan's row
   lock, so a burst of guesses queues and is charged at most three times), then the code is
   checked. A press must be on the echo the plan recorded and carry its press id, else
   ``form.changed``; a text must carry the typed code, else ``form.wrong``. A wrong one keeps
   its charge and the third voids the plan (``form.void``); a right one is refunded. A press on
   another sender's review (the presser has no plan of their own) counts one wrong try on the
   PRESSER's own day and nothing else: the owner's plan and tries are never touched, and the
   presser gets the line a dead review gets (``form.expired``), so the answer says nothing of the
   other plan;
5. the claim and ``run`` in one savepoint. If ``run`` raises, returns ``refused`` or the claim is
   lost, the claim goes with the savepoint and the sender gets one fixed line, never the reason.

A bare ``Y`` or the halt buttons never reach a form plan (``stopwork.store.live_plan`` is blind to
it: the ``halt.nothing`` line, nothing changes). Back consumes nothing; Drop claims the plan, then
calls ``drop``. ``run``, ``back`` and ``drop`` are U4b's: they rebuild the binding as the person
(``act_form_command`` is the only door to ``act_as_person``) and send their own lines.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final, Literal

from sqlalchemy import text

from tl_core.channels.act import act_as_person, message_fill_allowed
from tl_core.channels.formplan import code, lock, store
from tl_core.channels.formplan.lines import (
    CHANGED,
    EXPIRED,
    LOCKED,
    REFUSED,
    VOID,
    WRONG,
    fixed,
    wrong,
)
from tl_core.channels.grammar import Parsed
from tl_core.channels.inbound.handlers import (
    ACTION_FORM_BACK,
    ACTION_FORM_DROP,
    ACTION_FORM_SEND,
    InboundContext,
    Reply,
)
from tl_core.channels.notify.reply import Sent
from tl_core.channels.notify.templates import HELP, render
from tl_core.channels.stopwork import answer
from tl_core.services.commands import Command, CommandResult
from tl_core.services.errors import RetryableTransactionError
from tl_core.uow import UnitOfWork

#: What ``run`` answers: the form was ``sent`` (with the record key), the target ``changed`` (a
#: new review is wanted, ``rereview``), or it was ``refused``.
Status = Literal["sent", "changed", "refused"]


@dataclass(frozen=True)
class FormOutcome:
    """What a form's run did. ``reply`` is the line it sent (the sent line carries the key)."""

    status: Status
    reply: Reply | None = None
    #: With ``changed``: the plan may be reviewed again (the run sent a new review, or will).
    rereview: bool = False
    key: str | None = None


#: Run the form's command for the plan, as the person, inside the claim's savepoint.
FormRun = Callable[[UnitOfWork, InboundContext, store.FormPlan], FormOutcome]
#: ``Back`` and ``Drop`` of the review: U4b1's fill state. They answer the reply they sent.
FormStep = Callable[[UnitOfWork, InboundContext, store.FormPlan], Reply | None]

_ACTED: Final = text(
    "SELECT 1 FROM events WHERE source = :source AND correlation_id = :corr LIMIT 1"
)


class _Lost(Exception):
    """The plan was used or replaced between the read and the claim."""


class _Refused(Exception):
    """The run answered ``refused``: the claim goes with the savepoint."""


def act_form_command(uow: UnitOfWork, ctx: InboundContext, command: Command) -> CommandResult:
    """Run ``command`` as the person of ``ctx.binding``, if its type is in ``MESSAGE_FILL_COMMANDS``
    (tier ``"A"``). The binding is the one the message came from, never one a command names."""
    return act_as_person(
        uow,
        ctx.binding.id,
        command,
        message_id=ctx.message_id,
        clock=ctx.env.clock,
        runner=ctx.env.runner,
        allowed=message_fill_allowed(ctx.env.runner),
        tier="A",
    )


def _say(uow: UnitOfWork, ctx: InboundContext, line: tuple[str, str]) -> Reply:
    return answer.say(uow, ctx, line)


def _miss(
    uow: UnitOfWork, ctx: InboundContext, plan: store.FormPlan, tried: int, template: str
) -> Reply:
    """The try just charged was wrong: it stands, it counts on the sender's day, and the third
    voids the plan. The sender is told ``template`` (``form.wrong`` with the tries left, or
    ``form.changed``), or ``form.void`` for the third."""
    conn = uow.conn()
    lock.count_wrong(conn, ctx.binding.id, ctx.at)
    left = store.MAX_ATTEMPTS - tried
    if left <= 0:
        store.void(conn, plan)
        return _say(uow, ctx, fixed(VOID))
    return _say(uow, ctx, wrong(left) if template == WRONG else fixed(template))


def _gate(uow: UnitOfWork, ctx: InboundContext) -> Reply | None:
    """The answer of steps 1 and 2 when they stop the message, else ``None``."""
    why = answer.standing(uow, ctx)
    if why is not None:
        return answer.silent(EXPIRED, why)
    if lock.locked(uow.conn(), ctx.binding.id, ctx.account, ctx.at):
        return _say(uow, ctx, fixed(LOCKED))
    return None


def _live(uow: UnitOfWork, ctx: InboundContext) -> store.FormPlan | None:
    """The plan this message may act on: live, and not already acted on by this message."""
    conn = uow.conn()
    plan = store.live(conn, ctx.binding.id, ctx.at)
    acted = conn.execute(
        _ACTED, {"source": f"channel:{ctx.binding.id}", "corr": f"channel:{ctx.message_id}"}
    ).first()
    return None if plan is None or acted is not None else plan


def _finish(uow: UnitOfWork, ctx: InboundContext, plan: store.FormPlan, run: FormRun) -> Reply:
    """Claim the plan and run the form in one savepoint (step 5)."""
    conn = uow.conn()
    try:
        with conn.begin_nested():
            if not store.claim(conn, plan, ctx.at):
                raise _Lost
            outcome = run(uow, ctx, plan)
            if outcome.status == "refused":
                raise _Refused
            if outcome.status == "changed" and outcome.rereview:
                store.release(conn, plan)
    except RetryableTransactionError:
        raise
    except _Lost:
        return _say(uow, ctx, fixed(EXPIRED))
    except Exception:  # whatever the run refuses or raises: no reason leaves the server
        return _say(uow, ctx, fixed(REFUSED))
    return outcome.reply if outcome.reply is not None else Sent("form.sent", False)


def handle_yes(uow: UnitOfWork, ctx: InboundContext, parsed: Parsed, run: FormRun) -> Reply:
    """``YES <code>``: confirm the live form plan with the typed code, once."""
    stopped = _gate(uow, ctx)
    if stopped is not None:
        return stopped
    plan = _live(uow, ctx)
    if plan is None:
        return _say(uow, ctx, fixed(EXPIRED))
    server = code.server_key(uow.conn(), ctx.binding, ctx.at)
    if server is None:
        return _say(uow, ctx, fixed(REFUSED))
    expected = code.typed_code(server, plan.binding_id, plan.fill, plan.digest, plan.nonce)
    conn = uow.conn()
    tried = store.charge(conn, plan)  # before the check: the one update that takes the row lock
    if tried is None:  # used or voided a moment ago by another message
        return _say(uow, ctx, fixed(EXPIRED))
    if not code.check(parsed.target or "", expected):
        return _miss(uow, ctx, plan, tried, WRONG)
    store.refund(conn, plan)  # right: the try goes back while the row lock is still held
    return _finish(uow, ctx, plan, run)


def handle_press(
    uow: UnitOfWork,
    ctx: InboundContext,
    parsed: Parsed,
    run: FormRun,
    back: FormStep | None = None,
    drop: FormStep | None = None,
) -> Reply:
    """A press of ``Send``, ``Back`` or ``Drop``: on the recorded echo, with its press id."""
    press = ctx.interaction
    if press is None or press.action_id is None:
        raise ValueError("a press handler needs a press")
    stopped = _gate(uow, ctx)
    if stopped is not None:
        return stopped
    conn = uow.conn()
    action, _, supplied = press.action_id.partition(":")
    plan = _live(uow, ctx)
    if plan is None:
        if store.foreign_echo(
            conn, ctx.binding.adapter, ctx.binding.id, press.message_ref or "", ctx.at
        ):
            # another sender's review: a wrong try on THIS sender's day only, the owner's plan and
            # tries are never touched, and the answer is the one a dead review gets
            lock.count_wrong(conn, ctx.binding.id, ctx.at)
        return _say(uow, ctx, fixed(EXPIRED))
    server = code.server_key(conn, ctx.binding, ctx.at)
    if server is None:
        return _say(uow, ctx, fixed(REFUSED))
    expected = code.press_id(server, plan.binding_id, plan.fill, plan.digest, plan.nonce)
    tried = store.charge(conn, plan)
    if tried is None:
        return _say(uow, ctx, fixed(EXPIRED))
    on_echo = plan.echo_ref is not None and press.message_ref == plan.echo_ref
    if not (on_echo & code.check(supplied, expected)):
        return _miss(uow, ctx, plan, tried, CHANGED)
    store.refund(conn, plan)
    if action == ACTION_FORM_SEND:
        return _finish(uow, ctx, plan, run)
    step = back if action == ACTION_FORM_BACK else drop if action == ACTION_FORM_DROP else None
    if step is None:
        return _say(uow, ctx, (HELP, render(HELP)))
    if action == ACTION_FORM_DROP and not store.claim(conn, plan, ctx.at):
        return _say(uow, ctx, fixed(EXPIRED))
    return step(uow, ctx, plan) or Sent("form.step", False)
