"""The IWP log and the IWP screen (P2-I2 T07b; spec §8, ``tui-layout``).

``IwpRegisterScreen`` is a full-size ``LogScreen``: the project's IWPs by number, with subject,
state, discipline, foreman, planned start, scope count and hours. The panel describes the
highlighted IWP (``iwp_page``, panel form). ``s`` shows the next state, ``d`` the next discipline
(each: all, then each one present in the list), ``m`` shows only the IWPs whose foreman is the
signed-in actor, ``r`` shows only the Ready IWPs. The filters work on the rows already read; the
list is not read again. Enter opens ``IwpScreen`` for the IWP: one IWP in full on ``RecordPage``.

``IwpScreen`` keeps its two navigation keys, ``r`` Readiness and ``c`` Constraints (they open other
screens and are not commands); the commands the server offers for the IWP (``allowed_actions``) are
named after ``CLI:`` as no IWP command has a form here. Esc closes it, F5 reads it again.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING, ClassVar

from textual.binding import Binding, BindingType
from textual.widgets import Input
from tl_core.actions import ActionOffer
from tl_mod_awp.iwp_counts import IwpCountRow
from tl_mod_awp.iwp_views import IwpDetail, IwpRow, ScopeRow

from tl_tui.awp_text import DISCIPLINE_LIST
from tl_tui.client import ClientInterface
from tl_tui.display import Labels, humanize, mode_of
from tl_tui.errors import CLIENT_ERRORS, describe_error
from tl_tui.iwp_text import (
    IWP_COUNT_COLUMNS,
    IWP_COUNT_DROP,
    iwp_count_cells,
    iwp_page,
    iwp_summary,
)
from tl_tui.labels_load import load_labels
from tl_tui.layout import Page, Panel, render
from tl_tui.widgets.log_screen import LogAction, LogScreen
from tl_tui.widgets.people_labels import PeopleLabelled
from tl_tui.widgets.record_page import RecordPage

if TYPE_CHECKING:
    pass

READY = "Ready"  # the state the ``r`` key shows alone


def _next_value(current: str | None, values: Iterable[str]) -> str | None:
    """The next filter value: all (``None``), then each value in order, then all again."""
    options: list[str | None] = [None, *sorted(set(values))]
    index = options.index(current) if current in options else 0
    return options[(index + 1) % len(options)]


class IwpRegisterScreen(LogScreen[IwpRow]):
    """The IWPs of ``project`` (the id, not the scope)."""

    LOG_NAME: ClassVar[str] = "IWPs"
    THINGS: ClassVar[str] = "IWPs"
    # every key the log has, in one text (the walking tests read it); the keys row shows KEY_CELLS
    # and F1 lists the rest (HELP_KEYS)
    KEY_HINTS: ClassVar[str] = (
        "/ filter  s state  d discipline  m mine  r ready  F5 reload  Esc back"
    )
    KEY_CELLS: ClassVar[tuple[str, ...]] = (
        "/ filter",
        "s state",
        "d discipline",
        "m mine",
        "r ready",
    )
    HELP_KEYS: ClassVar[tuple[tuple[str, str], ...]] = (
        ("s", "Show the next state: all, then each state in the list"),
        ("d", "Show the next discipline: all, then each discipline in the list"),
        ("m", "Show only the IWPs whose foreman is you (again: all)"),
        ("r", "Show only the Ready IWPs (again: all)"),
    )

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("s", "state", "State", show=False),
        Binding("d", "discipline", "Discipline", show=False),
        Binding("m", "mine", "Mine", show=False),
        Binding("r", "ready", "Ready", show=False),
    ]

    def __init__(self, client: ClientInterface, project: str, *, mine: bool = False) -> None:
        super().__init__()
        self.client = client
        self.project = project
        self.state_filter: str | None = None
        self.discipline_filter: str | None = None
        self.mine = mine  # True: only the IWPs whose foreman is the signed-in actor
        self.views: list[IwpRow] = []  # as listed, before the screen's own filters
        self.counts: dict[str, IwpCountRow] = {}  # by IWP number; a missing one reads as none
        self.labels = Labels()  # the discipline labels, loaded with the first rows
        self._labelled = False

    # --- the log's hooks -----------------------------------------------------------------

    def log_project(self) -> str:
        return self.project

    def columns(self) -> Sequence[str]:
        return IWP_COUNT_COLUMNS

    def drop_order(self) -> Sequence[str]:
        return IWP_COUNT_DROP

    def load_rows(self) -> Sequence[IwpRow]:
        if not self._labelled:
            self.labels = load_labels(self.client, f"project:{self.project}", ("awp.IWP",))
            self._labelled = True
        self.views = self.client.list_iwps(self.project)
        self.counts = {row.number: row for row in self.client.list_iwp_counts(self.project)}
        return self._filtered()

    def row_key(self, row: IwpRow) -> str:
        return row.number

    def row_cells(self, row: IwpRow) -> Sequence[str]:
        return iwp_count_cells(row, self.counts.get(row.number), self.labels)

    def row_record(self, row: IwpRow) -> tuple[str, str]:
        return (row.number, row.title)

    def panel_text(self, row: IwpRow | None) -> Panel:
        """The highlighted IWP in full: one ``get_iwp`` and one scope read for it."""
        if row is None:
            return self.empty_line()
        try:
            full = self.client.get_iwp(self.project, row.number)
            scope = self.client.list_iwp_scope(self.project, row.number)
        except CLIENT_ERRORS as exc:
            self.say(describe_error(exc), error=True)
            return "This IWP could not be read."
        technical = mode_of(self.app).technical
        return render(iwp_page(full, scope, self.labels, technical=technical, panel=True))

    def actions_for(self, row: IwpRow) -> Sequence[LogAction]:
        """No action on an IWP here: the writes come with the later screens."""
        return []

    def summary_text(self) -> str:
        foreman = self._actor() if self.mine else None
        discipline = (
            None
            if self.discipline_filter is None
            else self._discipline_label(self.discipline_filter)
        )
        text = self.filter_text.strip() or None
        return iwp_summary(
            len(self.views),
            len(self.shown),
            state=self.state_filter,
            foreman=foreman,
            discipline=discipline,
            text=text,
            labels=self.labels,
        )

    def chips(self) -> Sequence[tuple[str, str]]:
        """The filters set, with the key that changes each (Esc does not clear them)."""
        found: list[tuple[str, str]] = []
        if self.state_filter is not None:
            found.append(("s", f"state {self.state_filter}"))
        if self.discipline_filter is not None:
            found.append(("d", f"discipline {self.discipline_filter}"))
        if self.mine:
            found.append(("m", "mine"))
        return found

    def open_row(self, row: IwpRow) -> None:
        """Enter on a row opens the IWP screen for it."""
        self.app.push_screen(IwpScreen(self.client, self.project, row.number))

    # --- the log's own keys --------------------------------------------------------------

    def action_state(self) -> None:
        """Show the next state: all, then each state that an IWP in the list has."""
        if isinstance(self.focused, Input):
            return  # the key is text
        self.state_filter = _next_value(self.state_filter, (v.state for v in self.views))
        self._apply()

    def action_discipline(self) -> None:
        """Show the next discipline: all, then each discipline that an IWP in the list has."""
        if isinstance(self.focused, Input):
            return  # the key is text
        self.discipline_filter = _next_value(
            self.discipline_filter,
            (v.discipline for v in self.views if v.discipline is not None),
        )
        self._apply()

    def action_mine(self) -> None:
        """Show only the IWPs whose foreman is the signed-in actor, or all of them again."""
        if isinstance(self.focused, Input):
            return  # the key is text
        self.mine = not self.mine
        self._apply()

    def action_ready(self) -> None:
        """Show only the Ready IWPs, or all of them again."""
        if isinstance(self.focused, Input):
            return  # the key is text
        self.state_filter = None if self.state_filter == READY else READY
        self._apply()

    # --- helpers -------------------------------------------------------------------------

    def _actor(self) -> str:
        return str(getattr(self.app, "actor", "user:dev"))

    def _filtered(self) -> list[IwpRow]:
        """The listed IWPs the screen's filters keep, in number order."""
        actor = self._actor()
        return [
            v
            for v in self.views
            if (self.state_filter is None or v.state == self.state_filter)
            and (self.discipline_filter is None or v.discipline == self.discipline_filter)
            and (not self.mine or v.foreman == actor)
        ]

    def _apply(self) -> None:
        """A filter key changed: filter the rows already held (no read), keep the cursor."""
        self.rows = self._filtered()
        self._fill(self._key())

    def _discipline_label(self, code: str) -> str:
        return self.labels.code_labels.get(DISCIPLINE_LIST, {}).get(code) or humanize(code)


class IwpScreen(RecordPage[tuple[IwpDetail, list[ScopeRow]]], PeopleLabelled):
    """One IWP in full (``RecordPage``): identity, state, summary, Scope, Sign-offs, Drawings,
    Constraints. ``r`` and ``c`` open the readiness and the constraints of the IWP; the offers of
    the server are named after ``CLI:``."""

    NOUN: ClassVar[str] = "IWP"
    KEYS: ClassVar[dict[str, str]] = {}  # no IWP command has a form on this screen
    NAV: ClassVar[dict[str, str]] = {"r": "Readiness", "c": "Constraints"}
    LABEL_TYPES: ClassVar[tuple[str, ...]] = ("awp.IWP",)

    def __init__(self, client: ClientInterface, project: str, number: str) -> None:
        super().__init__(client, project, number)
        self.number = number

    def read(self) -> tuple[tuple[IwpDetail, list[ScopeRow]], list[ActionOffer]]:
        """The IWP, its scope and its offers: one read off the UI thread."""
        self.warm_people()  # the labels, off the UI thread
        detail = self.client.get_iwp(self.project, self.number)
        scope = self.client.list_iwp_scope(self.project, self.number)
        return (detail, scope), list(self.client.allowed_actions(detail.id).actions)

    def page(self, record: tuple[IwpDetail, list[ScopeRow]], technical: bool) -> Page:
        return iwp_page(record[0], record[1], self.people_labels, technical=technical)

    def number_title(self, record: tuple[IwpDetail, list[ScopeRow]]) -> tuple[str, str]:
        return (record[0].number, record[0].title)

    def navigate(self, key: str, record: tuple[IwpDetail, list[ScopeRow]]) -> None:
        if key == "r":
            self.action_readiness()
        else:
            self.action_constraints()

    def action_readiness(self) -> None:
        """The readiness checks of this IWP."""
        from tl_tui.widgets.readiness_screen import ReadinessScreen  # noqa: PLC0415

        self.app.push_screen(ReadinessScreen(self.client, self.project, self.number))

    def action_constraints(self) -> None:
        """The constraint log, filtered to this IWP."""
        from tl_tui.widgets.constraint_screen import ConstraintScreen  # noqa: PLC0415

        self.app.push_screen(ConstraintScreen(self.client, self.project, subject_key=self.number))
