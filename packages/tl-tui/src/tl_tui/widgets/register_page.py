"""One record of any register, on ``RecordPage`` (P2-KIT-S9).

The page is ``kit_ui.page`` of the register's read; the actions are the server's offers for the
record, each asked and built by its ``kit_ui.find_action`` row with the version the page shows.
A missing or hidden record says one thing: ``No such <noun>.``
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import ClassVar

from textual.widgets import Static
from tl_core.actions import ActionOffer
from tl_core.kit.reads import KitDetail
from tl_core.kit.registry import Register, find_register

from tl_tui import kit_ui
from tl_tui.action_ui import ActionUi, carried_unknown, offered, stamp
from tl_tui.client import ClientInterface
from tl_tui.errors import CLIENT_ERRORS, describe_error
from tl_tui.layout import Page
from tl_tui.log_actions import run_module_command
from tl_tui.widgets.busy import run_command
from tl_tui.widgets.people_labels import PeopleLabelled
from tl_tui.widgets.record_page import RecordPage
from tl_tui.widgets.register_form import RegisterFormScreen


class RegisterPage(RecordPage[KitDetail], PeopleLabelled):
    """The record ``key`` of the register ``slug`` of ``project`` (the id, not the scope)."""

    slug: str = ""
    UNREADABLE: ClassVar[str] = "This {noun} could not be read."

    def __init__(self, client: ClientInterface, project: str, key: str, slug: str = "") -> None:
        super().__init__(client, project, key)
        self.slug = slug or self.slug
        record = self.register.record
        rows = kit_ui.action_rows(self.register)
        # A row with no key left is not bound; the action bar names it after ``CLI:``
        vars(self).update(
            NOUN=record.noun.capitalize(),
            KEYS={name: row.key for name, row in rows.items() if row.key},
        )

    @property
    def register(self) -> Register:
        found = find_register(self.slug)
        assert found is not None, self.slug
        return found

    def read(self) -> tuple[KitDetail, Sequence[ActionOffer]]:
        self.warm_people()
        detail = self.client.get_register_record(self.project, self.slug, self.key)
        return detail, self.client.allowed_actions(detail.row["id"]).actions

    def page(self, record: KitDetail, technical: bool) -> Page:
        return kit_ui.page(
            self.register, record, self.people_labels, technical=technical, panel=False
        )

    def number_title(self, record: KitDetail) -> tuple[str, str]:
        columns = self.register.record.columns
        names = {c.column: c.name for c in columns if c.source == "envelope"}
        row = record.row
        return (
            str(row.get(names.get("key", ""), "") or ""),
            str(row.get(names.get("title", ""), "") or ""),
        )

    def _show(self, page: Page | None, error: str) -> None:
        super()._show(page, error)
        if page is None:
            noun = self.register.record.noun
            text = self.UNREADABLE if error else "No such {noun}."
            self.query_one("#rp-page", Static).update(text.format(noun=noun))

    def refresh_for_display_mode(self) -> None:
        self.reload()

    # --- the offered actions -------------------------------------------------------------

    def begin(self, command: str, offer: ActionOffer) -> None:
        row = kit_ui.find_action(command)
        if row is None:
            return
        row = offered(row, offer)
        if why := carried_unknown(row.carries, row.fields):
            self.say(why, error=True)
            return
        if not row.opens:
            self.send_row(offer.label, command, row, {})
            return

        def answered(answers: dict[str, str] | None) -> None:
            if answers is not None:
                self.send_row(offer.label, command, row, answers)

        self.app.push_screen(
            RegisterFormScreen(
                self.client,
                self.project,
                command,
                offer.label,
                row.questions,
                confirm=row.confirm,
                shows=row.shows,
            ),
            answered,
        )

    def send_row(self, verb: str, command: str, row: ActionUi, answers: dict[str, str]) -> None:
        """Build the command for the record and version shown, and run it off the UI thread."""
        record = self.record
        if record is None:
            return
        try:
            built = row.build({**answers, **row.carries}, record.row["id"], record.row["version"])
        except CLIENT_ERRORS as exc:
            self.say(describe_error(exc), error=True)
            return
        envelope = self.envelope()
        stamped = stamp(built, actor=envelope["actor"], scope=envelope["scope"])
        number = self.number_title(record)[0]
        run_command(
            self,
            f"{verb} {number}".strip(),
            lambda: run_module_command(self.client, command, stamped),
            self.reload,
        )


__all__ = ["RegisterPage"]
