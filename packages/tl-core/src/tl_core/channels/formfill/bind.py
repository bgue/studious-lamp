"""``bind``: the two handlers of a fill, bound to a catalog (P2-SITEFORMS-S6).

``FormHandlers.form_verb`` and ``form_answer`` fit the fields of the same names in ``ReceiveEnv``
(``dataclasses.replace(env, form_verb=h.form_verb, form_answer=h.form_answer)``). The idle limit is
the caller's (``FILL_IDLE_MINUTES``); ``receive`` reads the same constant when it asks whether a
fill is live, so a different limit here must be given to the caller of ``receive`` too (S7 reads
the setting).
"""

from __future__ import annotations

from dataclasses import dataclass

from tl_core.channels.formfill import driver
from tl_core.channels.formfill.catalog import FillCatalog
from tl_core.channels.formfill.store import FILL_IDLE_MINUTES
from tl_core.channels.grammar import Parsed
from tl_core.channels.inbound.handlers import Handler, InboundContext, Reply
from tl_core.uow import UnitOfWork


@dataclass(frozen=True)
class FormHandlers:
    form_verb: Handler
    form_answer: Handler


def bind(catalog: FillCatalog, *, idle_minutes: int = FILL_IDLE_MINUTES) -> FormHandlers:
    """The handlers of ``FORMS FILL BACK SKIP SAVE`` and of an answer, over ``catalog``."""
    door = driver.Door(catalog, idle_minutes)

    def form_verb(uow: UnitOfWork, ctx: InboundContext, parsed: Parsed) -> Reply:
        return driver.form_verb(uow, ctx, parsed, door)

    def form_answer(uow: UnitOfWork, ctx: InboundContext, parsed: Parsed) -> Reply:
        return driver.form_answer(uow, ctx, parsed, door)

    return FormHandlers(form_verb, form_answer)
