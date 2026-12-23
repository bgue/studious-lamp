"""What ``receive`` needs from outside (README D25): core imports no module, so the module's own
functions are passed in by the caller (a test, the demo driver, later the provider worker)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from tl_core.channels.inbound.handlers import By, Handler
from tl_core.channels.notify.send import NoticeEnv
from tl_core.channels.types import ChannelAdapter
from tl_core.integration.contract import CommandRunner
from tl_core.uow import UnitOfWork
from tl_core.webhooks.base import UowFactory


class Changed(Protocol):
    """What the module's ``apply_opt_out`` and ``apply_opt_in`` answer (``OptOutResult``)."""

    @property
    def changed(self) -> bool: ...


#: ``apply_opt_out(uow, binding_id, reason, by)`` of ``tl_mod_channel.optout``: ``changed`` is false
#: and nothing is written for an ended or an already opted-out binding.
OptOut = Callable[[UnitOfWork, str, str, By], Changed]
#: ``apply_opt_in(uow, binding_id, by)``.
OptIn = Callable[[UnitOfWork, str, By], Changed]


@dataclass(frozen=True)
class ReceiveEnv:
    """The adapters, the clock and the wait (inside ``notice``), the unit of work, the command
    runner S6b's confirm uses, the two module functions, and the handlers behind the seam."""

    open_uow: UowFactory
    notice: NoticeEnv
    runner: CommandRunner
    opt_out: OptOut
    opt_in: OptIn
    #: ``None`` answers the one fixed ``help`` line, so inbound is complete without S6b.
    halt: Handler | None = None
    confirm: Handler | None = None
    decline: Handler | None = None
    #: A form's keyed ``YES <code>`` and a press of its ``Send``, ``Back`` and ``Drop`` buttons
    #: (P2-SITEFORMS-S5: ``formplan.handle_yes`` and ``handle_press`` bound to the form's run).
    form_confirm: Handler | None = None
    form_press: Handler | None = None
    #: ``FORMS``, ``FILL``, ``BACK``, ``SKIP`` and ``SAVE`` (U4b1). ``None`` answers ``help``.
    form_verb: Handler | None = None
    #: A typed answer to a form being filled, ``Y``, ``YES`` alone and ``NO`` (U4b1;
    #: ``tl_core.channels.formfill.bind``). ``None`` answers ``help``; the text is never posted.
    form_answer: Handler | None = None

    @property
    def adapters(self) -> Mapping[str, ChannelAdapter]:
        return self.notice.adapters

    @property
    def clock(self) -> Callable[[], datetime]:
        return self.notice.clock
