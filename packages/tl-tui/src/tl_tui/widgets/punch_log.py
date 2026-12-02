"""The punch log of a project and one punch item's screen (P2-PUNCH-T06; spec §8, ``tui-layout``).

``PunchLogScreen`` is a full-size ``LogScreen``: the project's punch items by key, with subject,
state, category, area, system, due date and assignee. The panel describes the highlighted item.
``s`` shows the next state, ``c`` the next category, ``o`` the overdue items, ``m`` the items
assigned to the signed-in actor; each filter is read again from the client (the list filters).
Enter opens ``PunchScreen`` for the item.

``PunchScreen`` shows one item in full on ``RecordPage``. ``c`` clears it (asks a note), ``v``
verifies it (asks "are you sure"), ``o`` reopens it (asks a reason). A key is shown and taken only
when the read of the item offers the command to the signed-in person (``allowed_actions``). The
command goes through the client's ``quality_command`` with the signed-in actor and the project's
scope, off the UI thread; a refusal is the status line.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import ClassVar

from textual.binding import Binding, BindingType
from textual.widgets import Input
from tl_core.actions import ActionOffer
from tl_core.services.commands import Command
from tl_mod_quality.commands import ClearPunchItem, ReopenPunchItem, VerifyPunchItem
from tl_mod_quality.names import CATEGORIES
from tl_mod_quality.views import PunchDetail, PunchRow

from tl_tui.action_ui import FormField
from tl_tui.client import ClientInterface
from tl_tui.display import mode_of
from tl_tui.errors import CLIENT_ERRORS, describe_error
from tl_tui.layout import Page, Panel, render
from tl_tui.punch_text import (
    PUNCH_COLUMNS,
    PUNCH_DROP,
    STATES,
    punch_cells,
    punch_count,
    punch_page,
    punch_summary,
)
from tl_tui.widgets.log_screen import LogAction, LogScreen
from tl_tui.widgets.people_labels import PeopleLabelled
from tl_tui.widgets.record_page import Ask, RecordPage

CLEAR = "ClearPunchItem"
VERIFY = "VerifyPunchItem"
REOPEN = "ReopenPunchItem"


def _next_value(current: str | None, values: Iterable[str]) -> str | None:
    """The next filter value: all (``None``), then each value in order, then all again."""
    options: list[str | None] = [None, *values]
    index = options.index(current) if current in options else 0
    return options[(index + 1) % len(options)]


class PunchLogScreen(LogScreen[PunchRow], PeopleLabelled):
    """The punch items of ``project`` (the id, not the scope)."""

    LOG_NAME: ClassVar[str] = "Punch list"
    THINGS: ClassVar[str] = "punch items"
    # every key the log has, in one text (the walking tests read it); the keys row shows KEY_CELLS
    KEY_HINTS: ClassVar[str] = (
        "/ filter  s state  c category  o overdue  m mine  F5 reload  Esc back"
    )
    KEY_CELLS: ClassVar[tuple[str, ...]] = (
        "/ filter",
        "s state",
        "c category",
        "o overdue",
        "m mine",
    )
    HELP_KEYS: ClassVar[tuple[tuple[str, str], ...]] = (
        ("s", "Show the next state: all, then each state"),
        ("c", "Show the next category: all, then A, B and C"),
        ("o", "Show only the overdue items (again: all)"),
        ("m", "Show only the items assigned to you (again: all)"),
    )

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("s", "state", "State", show=False),
        Binding("c", "category", "Category", show=False),
        Binding("o", "overdue", "Overdue", show=False),
        Binding("m", "mine", "Mine", show=False),
    ]

    def __init__(self, client: ClientInterface, project: str) -> None:
        super().__init__()
        self.client = client
        self.project = project
        self.state_filter: str | None = None
        self.category_filter: str | None = None
        self.overdue = False
        self.mine = False  # True: only the items assigned to the signed-in actor
        self.counts: dict[str, int] = {}  # the project's items by state, as last read

    # --- the log's hooks -----------------------------------------------------------------

    def log_project(self) -> str:
        return self.project

    def columns(self) -> Sequence[str]:
        return PUNCH_COLUMNS

    def drop_order(self) -> Sequence[str]:
        return PUNCH_DROP

    def load_rows(self) -> Sequence[PunchRow]:
        """The filters go to the list (state, category, overdue, assignee); the counts follow."""
        self.warm_people()
        page = self.client.list_punch_items(
            self.project,
            state=self.state_filter,
            category=self.category_filter,
            overdue=self.overdue,
            assignee=self._actor() if self.mine else None,
        )
        self.counts = self.client.get_punch_counts(self.project)
        return page.rows

    def row_key(self, row: PunchRow) -> str:
        return row.key

    def row_cells(self, row: PunchRow) -> Sequence[str]:
        return punch_cells(row, labels=self.people_labels)

    def row_record(self, row: PunchRow) -> tuple[str, str]:
        return (row.key, row.subject)

    def panel_text(self, row: PunchRow | None) -> Panel:
        """The highlighted item in full: one ``get_punch_item`` read for it."""
        if row is None:
            return self.empty_line()
        try:
            detail = self.client.get_punch_item(self.project, row.key)
        except CLIENT_ERRORS as exc:
            self.say(describe_error(exc), error=True)
            return "This punch item could not be read."
        technical = mode_of(self.app).technical
        return render(
            punch_page(detail, technical=technical, panel=True, labels=self.people_labels)
        )

    def actions_for(self, row: PunchRow) -> Sequence[LogAction]:
        """No action on the log's rows: the commands are on the item's screen."""
        return []

    def summary_text(self) -> str:
        total = sum(self.counts.values())
        if self.category_filter is None and not self.mine:
            return punch_summary(
                self.counts, total, len(self.shown), state=self.state_filter, overdue=self.overdue
            )
        named: list[str] = []
        if self.state_filter is not None:
            named.append(f"state {self.state_filter}")
        if self.overdue:
            named.append("overdue")
        if self.category_filter is not None:
            named.append(f"category {self.category_filter}")
        if self.mine:
            named.append("mine")
        return ", ".join([f"{len(self.shown)} of {punch_count(total)}", *named])

    def chips(self) -> Sequence[tuple[str, str]]:
        """The server-side chips set, with the key that changes each (Esc does not clear them)."""
        found: list[tuple[str, str]] = []
        if self.state_filter is not None:
            found.append(("s", f"state {self.state_filter}"))
        if self.category_filter is not None:
            found.append(("c", f"category {self.category_filter}"))
        if self.overdue:
            found.append(("o", "overdue"))
        if self.mine:
            found.append(("m", "mine"))
        return found

    def open_row(self, row: PunchRow) -> None:
        """Enter on a row opens the item's screen."""
        self.app.push_screen(PunchScreen(self.client, self.project, row.key))

    # --- the log's own keys --------------------------------------------------------------

    def action_state(self) -> None:
        """Show the next state: all, then Open, Cleared, Verified and Void."""
        if isinstance(self.focused, Input):
            return  # the key is text
        self.state_filter = _next_value(self.state_filter, STATES)
        self.reload()

    def action_category(self) -> None:
        """Show the next category: all, then A, B and C."""
        if isinstance(self.focused, Input):
            return  # the key is text
        self.category_filter = _next_value(self.category_filter, CATEGORIES)
        self.reload()

    def action_overdue(self) -> None:
        """Show only the overdue items (Open and due before today), or all of them again."""
        if isinstance(self.focused, Input):
            return  # the key is text
        self.overdue = not self.overdue
        self.reload()

    def action_mine(self) -> None:
        """Show only the items assigned to the signed-in actor, or all of them again."""
        if isinstance(self.focused, Input):
            return  # the key is text
        self.mine = not self.mine
        self.reload()

    # --- helpers -------------------------------------------------------------------------

    def _actor(self) -> str:
        return str(getattr(self.app, "actor", "user:dev"))


class PunchScreen(RecordPage[PunchDetail], PeopleLabelled):
    """One punch item in full (``RecordPage``). Esc closes it, F5 reads it again; ``c``, ``v`` and
    ``o`` are offered only when the item's read offers the command to the signed-in person. The
    other offers (edit, void) are named on the bar as CLI-only."""

    NOUN: ClassVar[str] = "Punch"
    KEYS: ClassVar[dict[str, str]] = {CLEAR: "c", VERIFY: "v", REOPEN: "o"}
    DOOR: ClassVar[str] = "quality_command"

    def read(self) -> tuple[PunchDetail, list[ActionOffer]]:
        """The item and its offers, in one read off the UI thread."""
        self.warm_people()  # the labels, off the UI thread
        detail = self.client.get_punch_item(self.project, self.key)
        return detail, self.client.allowed_actions(detail.row.id).actions

    def page(self, record: PunchDetail, technical: bool) -> Page:
        return punch_page(record, technical=technical, labels=self.people_labels)

    def number_title(self, record: PunchDetail) -> tuple[str, str]:
        return (record.row.key, record.row.subject)

    def ask_for(self, command: str, record: PunchDetail) -> Ask:
        if command == CLEAR:
            return Ask("Clear punch item", (FormField("note", "Note"),))
        if command == VERIFY:
            return Ask("Verify punch item", confirm="Are you sure this item is verified?")
        return Ask("Reopen punch item", (FormField("reason", "Reason"),))

    def build(self, command: str, record: PunchDetail, answers: dict[str, str]) -> Command:
        env = {**self.envelope(), "punch_item": record.row.id}
        if command == CLEAR:
            return ClearPunchItem(**env, note=answers["note"])
        if command == VERIFY:
            return VerifyPunchItem(**env)
        return ReopenPunchItem(**env, reason=answers["reason"])
