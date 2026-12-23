"""``bind`` and ``bind_confirm``: the handlers of a fill, bound to a catalog (P2-SITEFORMS-S6, S7).

``FormHandlers.form_verb`` and ``form_answer`` fit the fields of the same names in ``ReceiveEnv``;
``FormConfirmHandlers.form_confirm`` and ``form_press`` fit the two of the keyed confirm
(``dataclasses.replace(env, form_verb=..., form_answer=..., form_confirm=..., form_press=...)``).

The limits are the settings ``forms.message.*``, read per message: ``idle_minutes=None`` (the
default) reads ``forms.message.idle_minutes`` exactly as ``receive`` does when it asks whether a
fill is live, so the two cannot disagree. A number given here is for a test and the caller of
``receive`` must then be given the same one. With ``forms.message.enabled`` off every handler
answers the one ``help`` line (an opt-out or the kill switch gets nothing); the purge still runs.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial

from tl_core.channels.formfill import driver
from tl_core.channels.formfill.catalog import FillCatalog
from tl_core.channels.formplan import store as plan_store
from tl_core.channels.grammar import Parsed
from tl_core.channels.inbound.handlers import Handler, InboundContext, Reply
from tl_core.uow import UnitOfWork


@dataclass(frozen=True)
class FormHandlers:
    form_verb: Handler
    form_answer: Handler


@dataclass(frozen=True)
class FormConfirmHandlers:
    form_confirm: Handler
    form_press: Handler


def bind(catalog: FillCatalog, *, idle_minutes: int | None = None) -> FormHandlers:
    """The handlers of ``FORMS FILL BACK SKIP SAVE`` and of an answer, over ``catalog``."""
    door = driver.Door(catalog, idle_minutes)

    def form_verb(uow: UnitOfWork, ctx: InboundContext, parsed: Parsed) -> Reply:
        return driver.form_verb(uow, ctx, parsed, door)

    def form_answer(uow: UnitOfWork, ctx: InboundContext, parsed: Parsed) -> Reply:
        return driver.form_answer(uow, ctx, parsed, door)

    return FormHandlers(form_verb, form_answer)


def bind_confirm(catalog: FillCatalog, *, idle_minutes: int | None = None) -> FormConfirmHandlers:
    """``YES <code>`` and the buttons of a review: the keyed confirm of ``formplan`` over the run
    of ``review.confirm_run``."""
    from tl_core.channels.formfill import review  # a cycle if read at the top
    from tl_core.channels.formplan import handle_press, handle_yes

    door = driver.Door(catalog, idle_minutes)
    run = partial(review.confirm_run, door)

    def back(uow: UnitOfWork, ctx: InboundContext, _plan: plan_store.FormPlan) -> Reply:
        return driver.back_step(uow, ctx, door)

    def drop(uow: UnitOfWork, ctx: InboundContext, _plan: plan_store.FormPlan) -> Reply:
        return driver.drop_step(uow, ctx)

    def form_confirm(uow: UnitOfWork, ctx: InboundContext, parsed: Parsed) -> Reply:
        return (
            driver.off(uow, ctx) or driver.inactive(uow, ctx) or handle_yes(uow, ctx, parsed, run)
        )

    def form_press(uow: UnitOfWork, ctx: InboundContext, parsed: Parsed) -> Reply:
        stopped = driver.off(uow, ctx) or driver.inactive(uow, ctx)
        return stopped or handle_press(uow, ctx, parsed, run, back, drop)

    return FormConfirmHandlers(form_confirm, form_press)
