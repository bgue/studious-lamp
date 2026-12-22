"""``Y``, one press of ``Suspend``, ``NO`` and ``Cancel`` (ADR-0037 d9; README D8; Sec-6, Sec-16).

A bare ``Y`` has no nonce, so it confirms only what the session holds: the one live, unused plan
of kind ``halt`` of the same binding, once, within its ten minutes. Anything else (no row, a focus
row, a plan of another kind, an expired or used plan, a ``Y`` from another binding, a press that is
not on the recorded echo) answers the one ``halt.nothing`` line and changes nothing.

The confirm claims the plan (``used``) and runs one ``SuspendPermit`` per permit as the sender
through ``act_as_person`` (tier ``"A"``, that one command, source ``channel:<binding>``,
correlation ``channel:<message id>``) in one savepoint with the claim: if any command raises, the
claim goes with it, the plan stays unused and the sender gets the one fixed ``halt.refused`` line,
never the reason. A permit that is no longer suspendable is skipped and named in the answer; one
the sender can no longer read is left out of it (hidden equals missing). The message id is the
dedupe: a ``Permit.Suspended`` of this binding with this correlation id means this message acted.
"""

from __future__ import annotations

from sqlalchemy import text

from tl_core import confidentiality
from tl_core.channels.act import act_as_person
from tl_core.channels.grammar import Parsed
from tl_core.channels.inbound.handlers import InboundContext, Reply
from tl_core.channels.stopwork import answer, lines, store
from tl_core.channels.stopwork.plan import PERMIT_TYPE, SUSPENDABLE, may_read
from tl_core.integration.actor_access import viewer_of
from tl_core.services.commands import Command
from tl_core.services.errors import RetryableTransactionError
from tl_core.uow import UnitOfWork

#: The event the module appends for a suspension (a test holds it equal to the module's name).
SUSPENDED_EVENT = "Permit.Suspended"
COMMAND = "SuspendPermit"

_PERMIT = text("SELECT key, scope, status, voided, type FROM cur_core_record WHERE id = :id")
_ACTED = text(
    "SELECT 1 FROM events WHERE event_type = :event AND source = :source "
    "AND correlation_id = :corr LIMIT 1"
)


def _live(uow: UnitOfWork, ctx: InboundContext) -> store.Plan | None:
    """The plan this message may confirm or cancel, else ``None``: it must be live, and a press
    must be on the recorded echo (a text has no message ref)."""
    plan = store.live_plan(uow.conn(), ctx.binding.id, ctx.at)
    if plan is None:
        return None
    press = ctx.interaction
    if press is not None and (plan.echo_ref is None or press.message_ref != plan.echo_ref):
        return None
    return plan


def handle_decline(uow: UnitOfWork, ctx: InboundContext, parsed: Parsed) -> Reply:
    """``NO`` or ``Cancel``: the plan is used up and one line says nothing was suspended."""
    why = answer.standing(uow, ctx)
    if why is not None:
        return answer.silent(lines.NOTHING, why)
    plan = _live(uow, ctx)
    if plan is None:
        store.clear_lapsed(uow.conn(), ctx.binding.id, ctx.at)
    if plan is None or not store.claim(uow.conn(), ctx.binding.id, plan, ctx.at):
        return answer.say(uow, ctx, lines.fixed(lines.NOTHING))
    return answer.say(uow, ctx, lines.fixed(lines.CANCELLED))


def handle_confirm(uow: UnitOfWork, ctx: InboundContext, parsed: Parsed) -> Reply:
    """``Y`` or a press of ``Suspend``: suspend the plan's permits as the sender, once."""
    why = answer.standing(uow, ctx)
    if why is not None:  # an opt-out or the kill switch since the echo: nothing, and no reply
        return answer.silent(lines.NOTHING, why)
    conn = uow.conn()
    plan = _live(uow, ctx)
    acted = conn.execute(
        _ACTED,
        {
            "event": SUSPENDED_EVENT,
            "source": f"channel:{ctx.binding.id}",
            "corr": f"channel:{ctx.message_id}",
        },
    ).first()
    if plan is None:
        store.clear_lapsed(conn, ctx.binding.id, ctx.at)
    if plan is None or acted is not None:
        return answer.say(uow, ctx, lines.fixed(lines.NOTHING))
    try:
        with conn.begin_nested():
            if not store.claim(conn, ctx.binding.id, plan, ctx.at):
                raise _Lost
            suspended, skipped = _suspend_all(uow, ctx, plan)
    except RetryableTransactionError:
        raise
    except _Lost:
        return answer.say(uow, ctx, lines.fixed(lines.NOTHING))
    except Exception:  # whatever a command refuses or raises: no reason leaves the server
        return answer.say(uow, ctx, lines.fixed(lines.REFUSED))
    if not suspended and not skipped:  # every permit is gone or hidden from the sender
        return answer.say(uow, ctx, lines.fixed(lines.NOTHING))
    return answer.say(uow, ctx, lines.result(suspended, skipped))


def ask_again(uow: UnitOfWork, ctx: InboundContext, parsed: Parsed) -> Reply:
    """A message that is not an answer while a stop-work waits: the question again (the echo of the
    same plan, same expiry, essential). No buttons, so the press the plan recorded stays the one
    that fits. Permits the sender cannot read any more are not named (hidden equals missing)."""
    why = answer.standing(uow, ctx)
    if why is not None:
        return answer.silent(lines.NOTHING, why)
    conn = uow.conn()
    plan = store.live_plan(conn, ctx.binding.id, ctx.at)
    keys: list[str] = []
    viewer = viewer_of(conn, ctx.account)
    for permit_id in plan.permits if plan is not None else ():
        row = conn.execute(_PERMIT, {"id": permit_id}).first()
        if row is not None and may_read(conn, viewer, permit_id, str(row.scope)):
            keys.append(str(row.key))
    if not keys:
        return answer.say(uow, ctx, lines.fixed(lines.NOTHING))
    before = store.echo_ids(conn, ctx.binding.id)
    sent = answer.say(uow, ctx, lines.echo(keys))
    store.mark_asked_again(conn, ctx.binding.id, before)
    return sent


class _Lost(Exception):
    """The plan was used or replaced between the read and the claim."""


def _suspend_all(
    uow: UnitOfWork, ctx: InboundContext, plan: store.Plan
) -> tuple[list[str], list[str]]:
    """Run ``SuspendPermit`` for each permit still suspendable; the keys done, the keys skipped."""
    conn = uow.conn()
    runner = ctx.env.runner
    model = runner.model_of(COMMAND)
    if model is None:
        raise LookupError("the runner does not know the command")
    viewer = viewer_of(conn, ctx.account)
    done: list[str] = []
    skipped: list[str] = []
    with confidentiality.use_viewer(viewer):
        for permit_id in plan.permits:
            row = conn.execute(_PERMIT, {"id": permit_id}).first()
            if row is None or row.type != PERMIT_TYPE or bool(row.voided):
                continue  # gone: as a missing key, not named
            if not may_read(conn, viewer, permit_id, str(row.scope)):
                continue  # hidden from the sender now: not named
            if row.status != SUSPENDABLE:
                skipped.append(str(row.key))
                continue
            command: Command = model.model_validate(
                {
                    "actor": ctx.account,
                    "source": f"channel:{ctx.binding.id}",
                    "scope": str(row.scope),
                    "permit": permit_id,
                    "reason": lines.REASON,
                }
            )
            act_as_person(
                uow,
                ctx.binding.id,
                command,
                message_id=ctx.message_id,
                clock=ctx.env.clock,
                runner=runner,
                allowed=frozenset({model}),
                tier="A",
            )
            done.append(str(row.key))
    return done, skipped
