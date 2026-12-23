"""The permit register of a project and one permit's screen (P2-PTW-T11; spec §8, ``tui-layout``).

``PermitLogScreen`` is a full-size ``LogScreen``: the project's permits by key, with subject,
state, type, area, holder, valid-until and the record they are for. The panel describes the
highlighted permit. ``s`` shows the next state, ``t`` the next type (the names of the type table),
``a`` the next area of the rows, ``m`` the permits whose holder is the signed-in actor; each filter
is read again from the client (the list filters). Enter opens ``PermitScreen``.

``PermitScreen`` shows one permit in full on ``RecordPage``. ``a`` approves it, ``x`` rejects it,
``i`` issues it (asks the ticked precautions), ``s`` suspends it, ``r`` resumes it, ``v``
revalidates it, ``h`` hands it back, ``c`` closes it, ``n`` cancels it. A key is shown and taken
only when the read of the permit offers the command (the permit hook, H1). The command goes
through the client's ``permit_command`` with the signed-in actor, the project's scope and the
permit's version, off the UI thread; a refusal is the status line. Requesting a permit stays on
the CLI (it needs no record).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from typing import ClassVar

from textual.binding import Binding, BindingType
from textual.widgets import Input
from tl_core.actions import ActionOffer
from tl_core.services.commands import Command
from tl_mod_permits.commands import (
    ApprovePermit,
    CancelPermit,
    ClosePermit,
    HandBackPermit,
    IssuePermit,
    RejectPermit,
    ResumePermit,
    RevalidatePermit,
    SuspendPermit,
)
from tl_mod_permits.iso_views import GasRow
from tl_mod_permits.kinds import adopted_kinds
from tl_mod_permits.views import SHOWN_STATES, PermitDetail, PermitRow

from tl_tui.action_ui import FormField
from tl_tui.client import ClientInterface
from tl_tui.display import humanize, mode_of
from tl_tui.errors import CLIENT_ERRORS, describe_error
from tl_tui.layout import Page, Panel, render
from tl_tui.permit_text import (
    PERMIT_COLUMNS,
    PERMIT_DROP,
    permit_cells,
    permit_count,
    permit_page,
    permit_summary,
)
from tl_tui.widgets.log_screen import LogAction, LogScreen
from tl_tui.widgets.people_labels import PeopleLabelled
from tl_tui.widgets.record_page import Ask, RecordPage

APPROVE = "ApprovePermit"
REJECT = "RejectPermit"
SUSPEND = "SuspendPermit"
RESUME = "ResumePermit"
REVALIDATE = "RevalidatePermit"
HAND_BACK = "HandBackPermit"
CLOSE = "ClosePermit"
ISSUE = "IssuePermit"
CANCEL = "CancelPermit"


def _next_value(current: str | None, values: Iterable[str]) -> str | None:
    """The next filter value: all (``None``), then each value in order, then all again."""
    options: list[str | None] = [None, *values]
    index = options.index(current) if current in options else 0
    return options[(index + 1) % len(options)]


class PermitLogScreen(LogScreen[PermitRow], PeopleLabelled):
    """The permits of ``project`` (the id, not the scope)."""

    LOG_NAME: ClassVar[str] = "Permits to work"
    THINGS: ClassVar[str] = "permits"
    # every key the log has, in one text (the walking tests read it); the keys row shows KEY_CELLS
    KEY_HINTS: ClassVar[str] = "/ filter  s state  t type  a area  m mine  F5 reload  Esc back"
    KEY_CELLS: ClassVar[tuple[str, ...]] = (
        "/ filter",
        "s state",
        "t type",
        "a area",
        "m mine",
    )
    HELP_KEYS: ClassVar[tuple[tuple[str, str], ...]] = (
        ("s", "Show the next state: all, then each state"),
        ("t", "Show the next permit type: all, then each type of the type table"),
        ("a", "Show the next area of the rows: all, then each area"),
        ("m", "Show only the permits whose holder is you (again: all)"),
    )

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("s", "state", "State", show=False),
        Binding("t", "type", "Type", show=False),
        Binding("a", "area", "Area", show=False),
        Binding("m", "mine", "Mine", show=False),
    ]

    def __init__(self, client: ClientInterface, project: str) -> None:
        super().__init__()
        self.client = client
        self.project = project
        self.state_filter: str | None = None
        self.type_filter: str | None = None
        self.area_filter: str | None = None
        self.mine = False  # True: only the permits whose holder is the signed-in actor
        self.total = 0  # the page total, as last read
        self.areas: list[str] = []  # the areas of the unfiltered rows, as last read
        self.kinds: list[str] = []  # the kinds of the unfiltered rows, as last read

    # --- the log's hooks -----------------------------------------------------------------

    def log_project(self) -> str:
        return self.project

    def columns(self) -> Sequence[str]:
        return PERMIT_COLUMNS

    def drop_order(self) -> Sequence[str]:
        return PERMIT_DROP

    def load_rows(self) -> Sequence[PermitRow]:
        """The filters go to the list (state, type, area, holder); the summary counts the rows.
        The area names come from the unfiltered rows only, so the area key keeps its cycle."""
        self.warm_people()
        page = self.client.list_permits(
            self.project,
            state=self.state_filter,
            permit_kind=self.type_filter,
            area=self.area_filter,
            holder=self._actor() if self.mine else None,
        )
        self.total = page.total
        unfiltered = (
            self.state_filter is None
            and self.type_filter is None
            and self.area_filter is None
            and not self.mine
        )
        if unfiltered:
            self.areas = sorted({row.area for row in page.rows if row.area})
            self.kinds = sorted({row.permit_kind for row in page.rows})
        return page.rows

    def row_key(self, row: PermitRow) -> str:
        return row.key

    def row_cells(self, row: PermitRow) -> Sequence[str]:
        return permit_cells(row, labels=self.people_labels)

    def row_record(self, row: PermitRow) -> tuple[str, str]:
        return (row.key, row.subject)

    def panel_text(self, row: PermitRow | None) -> Panel:
        """The highlighted permit in full: one ``get_permit`` read and its gas tests."""
        if row is None:
            return self.empty_line()
        try:
            detail = self.client.get_permit(self.project, row.key)
            gas = self.client.list_gas_tests(self.project, row.key)
        except CLIENT_ERRORS as exc:
            self.say(describe_error(exc), error=True)
            return "This permit could not be read."
        technical = mode_of(self.app).technical
        return render(
            permit_page(detail, gas, technical=technical, panel=True, labels=self.people_labels)
        )

    def actions_for(self, row: PermitRow) -> Sequence[LogAction]:
        """No action on the log's rows: the commands are on the permit's screen."""
        return []

    def summary_text(self) -> str:
        if self.area_filter is None and not self.mine:
            return permit_summary(
                self.rows,
                self.total,
                len(self.shown),
                state=self.state_filter,
                permit_kind=self.type_filter,
            )
        named: list[str] = []
        if self.state_filter is not None:
            named.append(f"state {humanize(self.state_filter)}")
        if self.type_filter is not None:
            named.append(f"type {humanize(self.type_filter).lower()}")
        if self.area_filter is not None:
            named.append(f"area {self.area_filter}")
        if self.mine:
            named.append("mine")
        return ", ".join([f"{len(self.shown)} of {permit_count(self.total)}", *named])

    def chips(self) -> Sequence[tuple[str, str]]:
        """The filters set, with the key that changes each (Esc does not clear them)."""
        found: list[tuple[str, str]] = []
        if self.state_filter is not None:
            found.append(("s", f"state {self.state_filter}"))
        if self.type_filter is not None:
            found.append(("t", f"type {self.type_filter}"))
        if self.area_filter is not None:
            found.append(("a", f"area {self.area_filter}"))
        if self.mine:
            found.append(("m", "mine"))
        return found

    def open_row(self, row: PermitRow) -> None:
        """Enter on a row opens the permit's screen."""
        self.app.push_screen(PermitScreen(self.client, self.project, row.key))

    # --- the log's own keys --------------------------------------------------------------

    def action_state(self) -> None:
        """Show the next state: all, then each shown state."""
        if isinstance(self.focused, Input):
            return  # the key is text
        self.state_filter = _next_value(self.state_filter, SHOWN_STATES)
        self.reload()

    def action_type(self) -> None:
        """Show the next permit type: all, then each kind of the rows in code order."""
        if isinstance(self.focused, Input):
            return  # the key is text
        self.type_filter = _next_value(self.type_filter, self.kinds)
        self.reload()

    def action_area(self) -> None:
        """Show the next area of the rows: all, then each area in name order."""
        if isinstance(self.focused, Input):
            return  # the key is text
        self.area_filter = _next_value(self.area_filter, self.areas)
        self.reload()

    def action_mine(self) -> None:
        """Show only the permits whose holder is the signed-in actor (again: all)."""
        if isinstance(self.focused, Input):
            return  # the key is text
        self.mine = not self.mine
        self.reload()

    # --- helpers -------------------------------------------------------------------------

    def _actor(self) -> str:
        return str(getattr(self.app, "actor", "user:dev"))


class PermitScreen(RecordPage[tuple[PermitDetail, list[GasRow]]], PeopleLabelled):
    """One permit in full (``RecordPage``). Esc closes it, F5 reads it again; a command key is
    offered only when the read of the permit offers the command to the signed-in person (the
    server's check, ``permit_actions``). An offer can still be refused for a party reason (the
    requester does not approve or issue their own permit) in the command's own words."""

    NOUN: ClassVar[str] = "Permit"
    KEYS: ClassVar[dict[str, str]] = {
        APPROVE: "a",
        REJECT: "x",
        ISSUE: "i",
        SUSPEND: "s",
        RESUME: "r",
        REVALIDATE: "v",
        HAND_BACK: "h",
        CLOSE: "c",
        CANCEL: "n",
    }
    DOOR: ClassVar[str] = "permit_command"

    def read(self) -> tuple[tuple[PermitDetail, list[GasRow]], list[ActionOffer]]:
        """The permit with its offers, then its gas tests: one read off the UI thread."""
        self.warm_people()  # the labels, off the UI thread
        detail = self.client.get_permit(self.project, self.key)
        gas = self.client.list_gas_tests(self.project, self.key)
        return (detail, gas), list(detail.actions or [])

    def page(self, record: tuple[PermitDetail, list[GasRow]], technical: bool) -> Page:
        return permit_page(record[0], record[1], technical=technical, labels=self.people_labels)

    def number_title(self, record: tuple[PermitDetail, list[GasRow]]) -> tuple[str, str]:
        return (record[0].row.key, record[0].row.subject)

    def ask_for(self, command: str, record: tuple[PermitDetail, list[GasRow]]) -> Ask:
        if command == ISSUE:
            return Ask("Issue permit", (self._precautions(record[0].row.permit_kind),))
        if command == CANCEL:
            return Ask("Cancel permit", (FormField("reason", "Reason"),))
        if command in (REJECT, SUSPEND):
            verb = "Reject" if command == REJECT else "Suspend"
            return Ask(f"{verb} permit", (FormField("reason", "Reason"),))
        if command == HAND_BACK:
            return Ask("Hand back permit", (FormField("note", "Note"),))
        done = {APPROVE: "approved", RESUME: "resumed", REVALIDATE: "revalidated", CLOSE: "closed"}
        title = {APPROVE: "Approve", RESUME: "Resume", REVALIDATE: "Revalidate", CLOSE: "Close"}
        return Ask(
            f"{title[command]} permit", confirm=f"Are you sure this permit is {done[command]}?"
        )

    def build(
        self, command: str, record: tuple[PermitDetail, list[GasRow]], answers: dict[str, str]
    ) -> Command:
        detail = record[0]
        env = {**self.envelope(), "permit": detail.row.id, "expected_version": detail.version}
        if command == REJECT:
            return RejectPermit(**env, reason=answers["reason"])
        if command == SUSPEND:
            return SuspendPermit(**env, reason=answers["reason"])
        if command == CANCEL:
            return CancelPermit(**env, reason=answers["reason"])
        if command == HAND_BACK:
            return HandBackPermit(**env, handback_note=answers["note"])
        if command == ISSUE:
            ticked = [t for t in re.split(r"[,\s]+", answers.get("precautions", "")) if t]
            return IssuePermit(**env, precautions=ticked)
        plain = {APPROVE: ApprovePermit, RESUME: ResumePermit, REVALIDATE: RevalidatePermit}
        return plain.get(command, ClosePermit)(**env)

    def _precautions(self, permit_kind: str) -> FormField:
        """The question of an issue: which of the kind's precautions are ticked (their ids)."""
        asked = next(
            (k for k in adopted_kinds(f"project:{self.project}") if k.code == permit_kind), None
        )
        lines = [f"  {p.id}  {p.text}" for p in asked.precautions] if asked else []
        label = "Precautions ticked (ids, separated by commas)"
        return FormField("precautions", "\n".join([label, *lines]), required=False)
