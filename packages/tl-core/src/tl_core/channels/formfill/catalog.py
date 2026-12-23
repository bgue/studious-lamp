"""What the fill needs from the forms module, as a seam (P2-SITEFORMS-S6; README D16).

Core imports no module: the forms module implements :class:`FillCatalog` (``tl_mod_forms.
message_catalog``) and the caller passes it to :func:`~tl_core.channels.formfill.bind.bind`. Every
method answers for ONE viewer, the binding's own person, and a thing the person may not read or
fill is the same answer as a thing that does not exist (``Refused("none")``). Nothing here holds an
answer: ``OpenedForm.pin`` and ``target`` are ids and fixed words, never a title or an argument.
``finish`` is S7's seam for a caller that wants its own review; ``build`` is what the review and the
confirm of ``formfill.review`` ask of the forms side: the one typed command the filled form sends.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Protocol

from sqlalchemy import Connection

from tl_core.channels.inbound.handlers import InboundContext, Reply
from tl_core.channels.notify.send import Bound
from tl_core.services.commands import Command
from tl_core.uow import UnitOfWork


@dataclass(frozen=True)
class ListedForm:
    """One line of ``FORMS``: the form code, the record key (``None`` when it has none) and the due
    time as ``HH:MM`` (``None`` when it has none). ``scope`` is the row's project (not shown): with
    the code and the key it says which row a number meant."""

    code: str
    key: str | None = None
    due: str | None = None
    scope: str | None = field(default=None, compare=False)


@dataclass(frozen=True)
class OpenedForm:
    """A form ready to be answered: ``pin`` says which template version (and holds ``fmt``, the
    runner's format), ``fields`` are its questions, ``target`` is what the confirm will run (``{}``
    for a general form), ``web_path`` is where the same form opens on the web."""

    pin: dict[str, Any] = field(repr=False)
    fields: list[dict[str, Any]] = field(repr=False)
    target: dict[str, Any]
    web_path: str


@dataclass(frozen=True)
class Refused:
    """A form that cannot be filled by message. ``none``: the person has no such form (hidden is
    missing). ``link``: it is theirs but web only, and ``web_path`` is where it opens. ``list``: the
    typed code fits more than one of their rows, so the list is sent again."""

    kind: Literal["none", "link", "list"]
    web_path: str | None = None


@dataclass(frozen=True)
class FillView:
    """What ``finish`` is given when the questions end (S7). ``answers`` are record text."""

    binding: Bound
    fill_id: str
    opened: OpenedForm
    answers: list[dict[str, Any]] = field(repr=False)


@dataclass(frozen=True)
class Built:
    """The one command a filled form sends, rebuilt as the person from the fill row (S7).

    ``command`` carries the answers, so it is out of ``repr``. ``record_id`` is the record whose
    thread gets the system line (``None``: the record the command makes). ``code`` and ``version``
    name the form for that line; ``count`` is how many answers the command carries."""

    command: Command = field(repr=False)
    record_id: str | None
    code: str
    version: int | None


#: S7's review: ``(uow, ctx, fill) -> Reply``; called once at the move to the review phase.
Finish = Callable[[UnitOfWork, InboundContext, FillView], Reply]


class FillCatalog(Protocol):
    """The forms side of a fill. ``binding`` is the sender's binding; ``now`` the injected clock."""

    finish: Finish | None

    def listing(self, conn: Connection, binding: Bound, now: datetime) -> list[ListedForm]:
        """The viewer's own message-capable forms, newest list order, at most five."""
        ...

    def open_form(
        self,
        conn: Connection,
        binding: Bound,
        target: str,
        key: str | None,
        now: datetime,
        row: ListedForm | None = None,
    ) -> OpenedForm | Refused:
        """Open the form with code ``target`` (a ``key`` goes through the record's source: S7).
        ``row`` is the listed row a number meant: that row is opened and no other."""
        ...

    def reload(
        self, conn: Connection, binding: Bound, pin: dict[str, Any], now: datetime
    ) -> OpenedForm | None:
        """The form of ``pin`` again, every check made again as the viewer; ``None`` when it can no
        longer be filled by message."""
        ...

    def build(
        self,
        conn: Connection,
        binding: Bound,
        pin: dict[str, Any],
        target: dict[str, Any],
        answers: list[dict[str, Any]],
        now: datetime,
    ) -> Built | None:
        """The command of the fill as the person: every check made again (the form still fillable
        by message, the target still available, the answers valid under the source's rules);
        ``None`` when any fails. Nothing is run and nothing is written."""
        ...

    def save_draft(
        self, conn: Connection, binding: Bound, opened: OpenedForm, answers: list[dict[str, Any]]
    ) -> Command | None:
        """One ``SaveFormDraft`` for a general form; ``None`` for any other."""
        ...
