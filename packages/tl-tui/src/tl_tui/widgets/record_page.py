"""One record on one page: the base of the punch and permit screens (P2-UX1-U3a).

``RecordPage`` is NEW and distinct from the Phase 1 ``RecordScreen`` (``record_screen.py``, the
tabbed view a register opens by record id), which is untouched. Top to bottom: the breadcrumb, the
page (identity line first, then the state line and the sections), the action bar, the key bar and
the status line.

* One read, off the UI thread, brings the record and what the signed-in person may do with it
  (``read``), so the bar never shows a wider set than the page. The actions are those offers and
  nothing else: a command that is not offered has no key and is not shown; an offer the screen has
  no form for is named after ``CLI:``.
* A not-found (missing, or hidden from the viewer) shows ``NOT_READ`` and nothing that names the
  record, the same for every reader: no action key answers.
* A command runs through ``run_command`` (U2): ``Working: Clear PL-0042...`` at once, the page
  reads again after a success, a refusal is the status line with the server's words. One at a
  time for the whole app.
* ``F5``, ``Esc`` and ``p`` belong to the base (``p`` is kept for the panel fold). A subclass that
  gives a command one of them fails at import (``check_keys``).

* A screen may also have plain navigation keys beside the offered actions (``NAV``, key to label:
  ``r Readiness``): they open another screen, are not commands and need no offer. A key bar names
  one only while a record is read and ``nav_offered`` says yes; they share the clash check.

A subclass sets ``NOUN`` and ``KEYS`` (command name to key; ``NAV`` for navigation keys) and
gives ``read``, ``page``, ``number_title``, ``ask_for``, ``build`` and ``DOOR``. It never imports
from the other screens.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, ClassVar

from pydantic import ValidationError
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical, VerticalScroll
from textual.events import Key
from textual.screen import ModalScreen
from textual.widgets import Static
from tl_core.actions import ActionOffer
from tl_core.services.commands import Command
from tl_core.services.errors import RecordNotFoundError

from tl_tui.action_ui import FormField, carried_unknown
from tl_tui.busy_text import Phase
from tl_tui.client import ClientInterface
from tl_tui.display import mode_of
from tl_tui.errors import CLIENT_ERRORS, describe_error
from tl_tui.layout import Adaptive, Page, render
from tl_tui.log_text import SEPARATOR
from tl_tui.record_page_text import (
    NOT_READ,
    action_bar,
    check_keys,
    crumb,
    crumb_head,
    key_bar,
    nav_cells,
)
from tl_tui.widgets.action_form import ActionFormScreen
from tl_tui.widgets.busy import busy_of, run_command

CRUMB_PADDING = 2  # the screen's one-cell padding each side


@dataclass(frozen=True)
class Ask:
    """What a command asks first: a title and fields, or an "are you sure" text."""

    title: str
    fields: tuple[FormField, ...] = ()
    confirm: str | None = None


class RecordPage[Record](ModalScreen[None]):
    """One record in full. Esc closes it, F5 reads it again, the offered keys run the commands."""

    NOUN: ClassVar[str] = "Record"  # the breadcrumb's second part: ``Harbour › Punch › ...``
    KEYS: ClassVar[dict[str, str]] = {}  # command name -> key (textual key name)
    NAV: ClassVar[dict[str, str]] = {}  # navigation key -> label, beside the offered actions
    DOOR: ClassVar[str] = ""  # the client method that runs the command: ``quality_command``

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape", "close", "Close", show=False),
        Binding("f5", "reload", "Reload", show=False),
    ]

    DEFAULT_CSS = """
    RecordPage { background: $surface; }
    RecordPage > Vertical { padding: 0 1; }
    RecordPage #rp-crumb { height: 1; text-style: bold; }
    RecordPage #rp-body { height: 1fr; }
    RecordPage #rp-actions { height: auto; }
    RecordPage #rp-keys { height: 1; color: $text-muted; }
    RecordPage #rp-status { height: 1; }
    """

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        check_keys(cls.KEYS, cls.NAV)  # a clash with F5, Esc or p fails when the class is defined

    def __init__(self, client: ClientInterface, project: str, key: str) -> None:
        super().__init__()
        self.client = client
        self.project = project  # the id, not the scope
        self.key = key
        self.record: Record | None = None  # as last read
        self.offers: tuple[ActionOffer, ...] = ()  # what the person may do, as last read
        self._gen = 0
        self._read_error = False  # the status line shows this screen's own failed-read note

    # --- the subclass fills these in -----------------------------------------------------

    def read(self) -> tuple[Record, Sequence[ActionOffer]]:
        """The record and its offers in one read (called off the UI thread; may raise
        ``CLIENT_ERRORS``)."""
        raise NotImplementedError

    def page(self, record: Record, technical: bool) -> Page:
        raise NotImplementedError

    def number_title(self, record: Record) -> tuple[str, str]:
        """``(number, title)`` of the record, for the breadcrumb and the busy line."""
        raise NotImplementedError

    def nav_offered(self, key: str, record: Record) -> bool:
        """Whether the navigation ``key`` applies to this record now (default: always)."""
        return True

    def navigate(self, key: str, record: Record) -> None:
        """Open what the navigation ``key`` leads to."""
        raise NotImplementedError

    def ask_for(self, command: str, record: Record) -> Ask:
        raise NotImplementedError

    def build(self, command: str, record: Record, answers: dict[str, str]) -> Command:
        """The command to send, with ``self.envelope()``; may raise ``ValidationError``."""
        raise NotImplementedError

    # --- layout --------------------------------------------------------------------------

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(crumb_head(self.project, self.NOUN), markup=False, id="rp-crumb")
            with VerticalScroll(id="rp-body"):
                yield Static("", markup=False, id="rp-page")
            yield Static("", markup=False, id="rp-actions")
            yield Static(self.keys_text(), markup=False, id="rp-keys")
            yield Static("", markup=False, id="rp-status")

    def on_mount(self) -> None:
        self.reload()

    # --- the read ------------------------------------------------------------------------

    def reload(self) -> None:
        """Read the record and its offers again (one read, off the UI thread)."""
        self._gen += 1
        self.run_worker(
            self._load(self._gen, mode_of(self.app).technical), group="record-page", exclusive=True
        )

    async def _load(self, gen: int, technical: bool) -> None:
        try:
            record, offers = await asyncio.to_thread(self.read)
        except CLIENT_ERRORS as exc:
            if gen == self._gen and self.is_attached:
                self.record, self.offers = None, ()
                # a not-found says one thing for every reader; any other failure says why
                missing = isinstance(exc, RecordNotFoundError)
                self._show(None, "" if missing else describe_error(exc))
            return
        if gen == self._gen and self.is_attached:
            self.record, self.offers = record, tuple(offers)
            self._show(self.page(record, technical), "")
            if self._read_error and busy_of(self.app).phase is Phase.IDLE:
                self.say("")  # a good read clears its own failure note, never a Working or Done
            self._read_error = False

    def _show(self, page: Page | None, error: str) -> None:
        body: Adaptive | str = render(page) if page is not None else NOT_READ
        self.query_one("#rp-page", Static).update(body)
        self._show_crumb()
        self.query_one("#rp-actions", Static).update(action_bar(self.offers, self.KEYS))
        self.query_one("#rp-keys", Static).update(self.keys_text())
        if error:
            self._read_error = not busy_of(self.app).working
            self._note(error, error=True)

    def keys_text(self) -> str:
        """The key bar: the navigation keys of a record that was read, then the base's keys."""
        record = self.record
        if record is None:
            return key_bar()
        return key_bar(*nav_cells(self.NAV, (k for k in self.NAV if self.nav_offered(k, record))))

    def _show_crumb(self) -> None:
        number, title = self.number_title(self.record) if self.record is not None else ("", "")
        width = max(self.size.width - CRUMB_PADDING, 1)
        line = crumb(self.project, self.NOUN, number or None, title or None, width)
        text = Text(line)
        head = crumb_head(self.project, self.NOUN)
        if len(line) > len(head):
            text.stylize("bold reverse", len(head) + len(SEPARATOR))  # the record part stands out
        self.query_one("#rp-crumb", Static).update(text)

    # --- the status line -----------------------------------------------------------------

    def say(self, text: str, *, error: bool = False) -> None:
        """Write the status line; an error is marked ``! ``."""
        self.query_one("#rp-status", Static).update(("! " if error else "") + text)

    def _note(self, text: str, *, error: bool = False) -> None:
        """A message of the screen itself (a failed read): never over a live ``Working`` line."""
        if not busy_of(self.app).working:
            self.say(text, error=error)

    def status_released(self) -> None:
        """A held Done or failure ended: the status line is empty again."""
        if self.is_attached:
            self.say("")

    # --- keys ----------------------------------------------------------------------------

    def action_reload(self) -> None:
        self.reload()

    def action_close(self) -> None:
        self.dismiss(None)

    def on_key(self, event: Key) -> None:
        """Any key first lets go of a held Done or failure; an offered action's key runs it."""
        if busy_of(self.app).release():
            self.status_released()
        for command, key in self.KEYS.items():
            if key != event.key:
                continue
            offer = next((o for o in self.offers if o.command == command), None)
            if offer is not None and self.record is not None:
                event.stop()
                event.prevent_default()
                self.begin(command, offer)
            return
        record = self.record
        if event.key in self.NAV and record is not None and self.nav_offered(event.key, record):
            event.stop()
            event.prevent_default()
            self.navigate(event.key, record)

    def begin(self, command: str, offer: ActionOffer) -> None:
        """Ask what the command needs, then send it (the form's answer)."""
        record = self.record
        assert record is not None  # an action is offered only for a record that was read
        ask = self.ask_for(command, record)
        if why := carried_unknown(offer.carries, ask.fields):
            self.say(why, error=True)
            return

        def answered(answers: dict[str, str] | None) -> None:
            if answers is not None:
                self.send(offer.label, command, {**answers, **offer.carries})

        questions = tuple(f for f in ask.fields if f.name not in offer.carries)
        form = ActionFormScreen(ask.title, questions, confirm=ask.confirm, shows=offer.shows)
        self.app.push_screen(form, answered)

    def send(self, verb: str, command: str, answers: dict[str, str]) -> None:
        """Run the command as the person, off the UI thread (``Working: Clear PL-0042...``). The
        command is built here, so a text the model refuses is a status line, nothing is sent."""
        record = self.record
        if record is None:
            return
        try:
            built = self.build(command, record, answers)
        except ValidationError as exc:
            self.say("The text is not valid: " + str(exc.errors()[0]["msg"]), error=True)
            return
        number = self.number_title(record)[0]
        door: Callable[[str, Command], object] = getattr(self.client, self.DOOR)
        run_command(self, f"{verb} {number}".strip(), lambda: door(command, built), self.reload)

    def envelope(self) -> dict[str, Any]:
        return {
            "actor": str(getattr(self.app, "actor", "user:dev")),
            "source": "tui",
            "scope": f"project:{self.project}",
        }
