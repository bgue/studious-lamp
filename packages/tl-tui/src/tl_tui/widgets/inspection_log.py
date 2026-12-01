"""The inspection log of a project and one inspection's screen (P2-INSP-T10; spec §8,
``tui-layout``).

``InspectionLogScreen`` is a full-size ``LogScreen``: the project's inspections by key, with title,
state, point, result, scheduled date, inspector and area. The panel describes the highlighted
inspection. ``s`` shows the next state, ``p`` the next point, ``m`` the inspections whose inspector
is the signed-in actor; each filter is read again from the client (the list filters). Enter opens
``InspectionScreen`` for the inspection.

``InspectionScreen`` shows one inspection in full on ``RecordPage``. ``v`` verifies it (asks "are
you sure"), ``r`` reinspects it (asks an optional date), ``x`` cancels it (asks a reason). A key is
shown and taken only when the read of the inspection offers the command (the inspection hook, H1:
``detail.actions``); the other offers, scheduling and recording answers, are named after ``CLI:``
until the runner screen (T11). The command goes through the client's ``quality_command`` with the
signed-in actor, the project's scope and the record's version, off the UI thread; a refusal is
the status line.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import ClassVar

from textual.binding import Binding, BindingType
from textual.widgets import Input
from tl_core.actions import ActionOffer
from tl_core.services.commands import Command
from tl_mod_quality.commands import CancelInspection, ReinspectInspection, VerifyInspection
from tl_mod_quality.insp_views import InspectionDetail, InspectionRow
from tl_mod_quality.names import POINTS

from tl_tui.action_ui import FormField
from tl_tui.client import ClientInterface
from tl_tui.display import humanize, mode_of
from tl_tui.errors import CLIENT_ERRORS, describe_error
from tl_tui.inspection_text import (
    INSPECTION_COLUMNS,
    INSPECTION_DROP,
    STATES,
    inspection_cells,
    inspection_count,
    inspection_page,
    inspection_summary,
)
from tl_tui.layout import Page, Panel, render
from tl_tui.widgets.log_screen import LogAction, LogScreen
from tl_tui.widgets.people_labels import PeopleLabelled
from tl_tui.widgets.record_page import Ask, RecordPage

VERIFY = "VerifyInspection"
REINSPECT = "ReinspectInspection"
CANCEL = "CancelInspection"


def _next_value(current: str | None, values: Iterable[str]) -> str | None:
    """The next filter value: all (``None``), then each value in order, then all again."""
    options: list[str | None] = [None, *values]
    index = options.index(current) if current in options else 0
    return options[(index + 1) % len(options)]


class InspectionLogScreen(LogScreen[InspectionRow], PeopleLabelled):
    """The inspections of ``project`` (the id, not the scope)."""

    LOG_NAME: ClassVar[str] = "Inspections"
    THINGS: ClassVar[str] = "inspections"
    # every key the log has, in one text (the walking tests read it); the keys row shows KEY_CELLS
    KEY_HINTS: ClassVar[str] = "/ filter  s state  p point  m mine  F5 reload  Esc back"
    KEY_CELLS: ClassVar[tuple[str, ...]] = ("/ filter", "s state", "p point", "m mine")
    HELP_KEYS: ClassVar[tuple[tuple[str, str], ...]] = (
        ("s", "Show the next state: all, then each state"),
        ("p", "Show the next point: all, then hold, witness, review and surveillance"),
        ("m", "Show only the inspections of your own inspector name (again: all)"),
    )

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("s", "state", "State", show=False),
        Binding("p", "point", "Point", show=False),
        Binding("m", "mine", "Mine", show=False),
    ]

    def __init__(self, client: ClientInterface, project: str) -> None:
        super().__init__()
        self.client = client
        self.project = project
        self.state_filter: str | None = None
        self.point_filter: str | None = None
        self.mine = False  # True: only the inspections whose inspector is the signed-in actor
        self.total = 0  # the page total, as last read

    # --- the log's hooks -----------------------------------------------------------------

    def log_project(self) -> str:
        return self.project

    def columns(self) -> Sequence[str]:
        return INSPECTION_COLUMNS

    def drop_order(self) -> Sequence[str]:
        return INSPECTION_DROP

    def load_rows(self) -> Sequence[InspectionRow]:
        """The filters go to the list (state, point, inspector); the summary counts the rows."""
        self.warm_people()
        page = self.client.list_inspections(
            self.project,
            state=self.state_filter,
            point=self.point_filter,
            inspector=self._actor() if self.mine else None,
        )
        self.total = page.total
        return page.rows

    def row_key(self, row: InspectionRow) -> str:
        return row.key

    def row_cells(self, row: InspectionRow) -> Sequence[str]:
        return inspection_cells(row, labels=self.people_labels)

    def row_record(self, row: InspectionRow) -> tuple[str, str]:
        return (row.key, row.title)

    def panel_text(self, row: InspectionRow | None) -> Panel:
        """The highlighted inspection in full: one ``get_inspection`` read for it."""
        if row is None:
            return self.empty_line()
        try:
            detail = self.client.get_inspection(self.project, row.key)
        except CLIENT_ERRORS as exc:
            self.say(describe_error(exc), error=True)
            return "This inspection could not be read."
        technical = mode_of(self.app).technical
        return render(
            inspection_page(detail, technical=technical, panel=True, labels=self.people_labels)
        )

    def actions_for(self, row: InspectionRow) -> Sequence[LogAction]:
        """No action on the log's rows: the commands are on the inspection's screen."""
        return []

    def summary_text(self) -> str:
        if not self.mine:
            return inspection_summary(
                self.rows,
                self.total,
                len(self.shown),
                state=self.state_filter,
                point=self.point_filter,
            )
        named: list[str] = []
        if self.state_filter is not None:
            named.append(f"state {humanize(self.state_filter)}")
        if self.point_filter is not None:
            named.append(f"point {self.point_filter}")
        named.append("mine")
        return ", ".join([f"{len(self.shown)} of {inspection_count(self.total)}", *named])

    def chips(self) -> Sequence[tuple[str, str]]:
        """The server-side chips set, with the key that changes each (Esc does not clear them)."""
        found: list[tuple[str, str]] = []
        if self.state_filter is not None:
            found.append(("s", f"state {humanize(self.state_filter)}"))
        if self.point_filter is not None:
            found.append(("p", f"point {self.point_filter}"))
        if self.mine:
            found.append(("m", "mine"))
        return found

    def open_row(self, row: InspectionRow) -> None:
        """Enter on a row opens the inspection's screen."""
        self.app.push_screen(InspectionScreen(self.client, self.project, row.key))

    # --- the log's own keys --------------------------------------------------------------

    def action_state(self) -> None:
        """Show the next state: all, then Planned, Scheduled, Done, Verified and Cancelled."""
        if isinstance(self.focused, Input):
            return  # the key is text
        self.state_filter = _next_value(self.state_filter, STATES)
        self.reload()

    def action_point(self) -> None:
        """Show the next point: all, then hold, witness, review and surveillance."""
        if isinstance(self.focused, Input):
            return  # the key is text
        self.point_filter = _next_value(self.point_filter, POINTS)
        self.reload()

    def action_mine(self) -> None:
        """Show only the inspections whose inspector is the signed-in actor (again: all)."""
        if isinstance(self.focused, Input):
            return  # the key is text
        self.mine = not self.mine
        self.reload()

    # --- helpers -------------------------------------------------------------------------

    def _actor(self) -> str:
        return str(getattr(self.app, "actor", "user:dev"))


class InspectionScreen(RecordPage[InspectionDetail], PeopleLabelled):
    """One inspection in full (``RecordPage``). Esc closes it, F5 reads it again; ``v``, ``r`` and
    ``x`` are offered only when the read of the inspection offers the command to the signed-in
    person (the server's check, ``inspection_actions``). Schedule and Record result are offered
    too and have no form here: the bar names them after ``CLI:``."""

    NOUN: ClassVar[str] = "Inspection"
    KEYS: ClassVar[dict[str, str]] = {VERIFY: "v", REINSPECT: "r", CANCEL: "x"}
    DOOR: ClassVar[str] = "quality_command"

    def read(self) -> tuple[InspectionDetail, list[ActionOffer]]:
        """The inspection with its offers: one read off the UI thread."""
        self.warm_people()  # the labels, off the UI thread
        detail = self.client.get_inspection(self.project, self.key)
        return detail, list(detail.actions or [])

    def page(self, record: InspectionDetail, technical: bool) -> Page:
        return inspection_page(record, technical=technical, labels=self.people_labels)

    def number_title(self, record: InspectionDetail) -> tuple[str, str]:
        return (record.row.key, record.row.title)

    def ask_for(self, command: str, record: InspectionDetail) -> Ask:
        if command == VERIFY:
            return Ask("Verify inspection", confirm="Are you sure this inspection is verified?")
        if command == REINSPECT:
            return Ask(
                "Reinspect",
                (FormField("planned_on", "Date YYYY-MM-DD (optional)", required=False),),
            )
        return Ask("Cancel inspection", (FormField("reason", "Reason"),))

    def build(self, command: str, record: InspectionDetail, answers: dict[str, str]) -> Command:
        target = {
            **self.envelope(),
            "inspection": record.row.id,
            "expected_version": record.version,
        }
        if command == VERIFY:
            return VerifyInspection(**target)
        if command == REINSPECT:
            return ReinspectInspection(**target, planned_on=answers["planned_on"].strip() or None)
        return CancelInspection(**target, reason=answers["reason"])
