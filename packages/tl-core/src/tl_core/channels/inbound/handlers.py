"""The seam between ``receive`` and the stop-work handlers of S6b (README D8, D25).

``receive`` reads, judges and routes; it does not plan a stop-work. ``HALT``, a bare ``Y`` and
``NO`` (and the presses that stand for them) go to a handler the caller put in ``ReceiveEnv``. A
handler gets the unit of work (a write unit, one transaction with the replay row), an
:class:`InboundContext` and the parse, and answers with the reply it sent. A handler left ``None``
answers the one fixed ``help`` line, so the inbound path is complete without S6b.

A handler raises nothing the sender should see: whatever it raises, its writes roll back (a
savepoint) and the sender gets the one ``unknown_key`` line. A reply the handler already sent is a
send that cannot be taken back: the sender sees it, then the ``unknown_key`` line, and the count,
the notice row and the event of that first reply roll back with the handler's writes (tested). A
refusal it wants to answer itself, it catches inside the unit (S6a: a command that raises after
writing rolls back with the caller's unit).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Final

from tl_core.channels.grammar import Parsed
from tl_core.channels.notify.reply import Sent
from tl_core.channels.notify.send import Bound
from tl_core.channels.types import Address, InboundInteraction
from tl_core.uow import UnitOfWork

if TYPE_CHECKING:
    from tl_core.channels.inbound.env import ReceiveEnv

#: The action ids of the buttons core knows: S6b labels them ``Suspend`` and ``Cancel``.
ACTION_STOP: Final = "stop"
ACTION_CONFIRM: Final = "confirm"
ACTION_DECLINE: Final = "decline"
#: The three buttons of a form's review (P2-SITEFORMS-S5). A button's opaque id is the action id,
#: a colon, and the press id of the plan (``fsend:<16 hex>``): the base routes, the rest is checked.
ACTION_FORM_SEND: Final = "fsend"
ACTION_FORM_BACK: Final = "fback"
ACTION_FORM_DROP: Final = "fdrop"
FORM_ACTIONS: Final = frozenset({ACTION_FORM_SEND, ACTION_FORM_BACK, ACTION_FORM_DROP})
#: The kinds of the parse that belong to a form: the verbs of U4b1 and the keyed ``YES``.
FORM_VERB_KINDS: Final = frozenset({"forms", "fill", "back", "skip", "save"})

#: What a handler answers: the reply it sent (``Sent.ref`` is the provider message ref).
Reply = Sent


@dataclass(frozen=True)
class By:
    """Who an act is for the module's functions: the binding's account, from this channel."""

    actor: str
    source: str
    correlation_id: str | None = None
    causation_id: str | None = None


@dataclass(frozen=True)
class InboundContext:
    """What one inbound message gives a handler. Only ``text`` of a ``HALT`` and of an answer to a
    form being filled (``form_answer``) holds message text."""

    env: ReceiveEnv
    binding: Bound
    #: The actor text of the binding's account (``user:<name>``).
    account: str
    #: The sender's address, to answer to (it is never stored or logged).
    address: Address
    #: The provider's id of the message, and the dedupe id ``<adapter>:<id>``.
    message_id: str
    replay_id: str
    at: datetime
    #: The record in focus of the session, when there is one and it is current.
    focus: str | None
    #: The press, when the act is a press (``None`` for a text).
    interaction: InboundInteraction | None
    by: By
    #: The text of the message, for a ``HALT`` (the area is matched on the typed words; the parse
    #: hands over a folded target) and for an answer routed to ``form_answer`` (the typed text:
    #: the parse folds case). ``None`` for every other act; never in ``repr``.
    text: str | None = field(default=None, repr=False)


Handler = Callable[[UnitOfWork, InboundContext, Parsed], Reply]
