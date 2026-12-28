"""The form of a kit command: ``ActionFormScreen`` with two editors a register needs (P2-KIT-S9).

* A required choice starts with nothing chosen (``RequiredChoice``), never with its first value.
* A ``record`` field picks from ``register_options`` (``RecordPicker``): typing asks the server for
  the matching records, Down and Up pick one, and the answer is the picked record's id. Only what
  the server offers can be sent, so a record the person may not read is never there.

The fields scroll when they do not fit. Other forms of the app keep ``ActionFormScreen`` as it is.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import ClassVar

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical, VerticalScroll
from textual.widget import Widget
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option
from tl_core.kit.reads import RecordOption

from tl_tui.action_ui import FormField
from tl_tui.client import ClientInterface
from tl_tui.errors import CLIENT_ERRORS, describe_error
from tl_tui.widgets.action_form import FORM_CHROME, ActionFormScreen, ChoiceField

NOTHING_CHOSEN = "choose"
NO_MATCH = "No record matches."
PICK_HINT = "type to filter, Down and Up pick"


class RequiredChoice(ChoiceField):
    """A choice with nothing chosen until the person steps to one."""

    def __init__(self, choices: Sequence[str], *, id: str | None = None) -> None:  # noqa: A002
        super().__init__(choices, id=id)
        self.index = -1
        self._draw()

    @property
    def value(self) -> str:
        return self.choices[self.index] if self.index >= 0 else ""

    def action_step(self, by: int) -> None:
        if self.index < 0 and by < 0:
            self.index = 0  # one step back from nothing is the last choice
        super().action_step(by)

    def _draw(self) -> None:
        self.update(f"◂ {self.value or NOTHING_CHOSEN} ▸")


class RecordPicker(Vertical):
    """A filter box over the records the server offers for one input of one command."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("down", "step(1)", show=False),
        Binding("up", "step(-1)", show=False),
    ]

    DEFAULT_CSS = """
    RecordPicker { height: auto; }
    RecordPicker OptionList { height: auto; max-height: 5; border: none; }
    """

    def __init__(
        self,
        client: ClientInterface,
        project: str,
        command: str,
        field: str,
        *,
        id: str | None = None,  # noqa: A002
    ) -> None:
        super().__init__(id=id)
        self.client = client
        self.project = project
        self.command = command
        self.field = field
        self.options: list[RecordOption] = []

    def compose(self) -> ComposeResult:
        yield Input(placeholder=PICK_HINT)
        found = OptionList()
        found.can_focus = False  # the box keeps the keys
        yield found
        yield Static("", markup=False)

    def on_mount(self) -> None:
        self._ask("")

    def focus(self, scroll_visible: bool = True) -> RecordPicker:
        self.query_one(Input).focus(scroll_visible)
        return self

    @property
    def value(self) -> str:
        """The id of the picked record; ``""`` while none is picked."""
        at = self.query_one(OptionList).highlighted
        return self.options[at].id if at is not None and at < len(self.options) else ""

    def on_input_changed(self, event: Input.Changed) -> None:
        self._offer([], "")  # what was picked from the old list is not an answer to the new text
        self._ask(event.value.strip())

    def _ask(self, query: str) -> None:
        self.run_worker(self._load(query), group="record-options", exclusive=True)

    async def _load(self, query: str) -> None:
        try:
            found = await asyncio.to_thread(
                self.client.register_options, self.project, self.command, self.field, query=query
            )
        except CLIENT_ERRORS as exc:
            self._offer([], "! " + describe_error(exc))
            return
        self._offer(found, "" if found else NO_MATCH)

    def _offer(self, found: list[RecordOption], note: str) -> None:
        self.options = found
        shown = self.query_one(OptionList)
        shown.clear_options()
        # Text, not str: a title such as [a, b] is not markup
        shown.add_options([Option(Text(f"{o.key}  {o.title}")) for o in found])
        shown.highlighted = None
        self.query_one(Static).update(note)

    def action_step(self, by: int) -> None:
        if not self.options:
            return
        shown = self.query_one(OptionList)
        at = shown.highlighted
        start = 0 if by > 0 else len(self.options) - 1
        shown.highlighted = start if at is None else (at + by) % len(self.options)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()  # a click picks; Ctrl+S sends


class RegisterFormScreen(ActionFormScreen):
    """The questions of one kit command of the register of ``project``."""

    DEFAULT_CSS = """
    RegisterFormScreen VerticalScroll { height: auto; }
    """

    def __init__(
        self,
        client: ClientInterface,
        project: str,
        command: str,
        title: str,
        fields: Sequence[FormField] = (),
        *,
        confirm: str | None = None,
        shows: Sequence[str] = (),
    ) -> None:
        super().__init__(title, fields, confirm=confirm, shows=shows)
        self.client = client
        self.project = project
        self.command = command

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(self.form_title, markup=False, classes="form-title")
            if self.confirm:
                yield Static(self.confirm, markup=False, id="form-confirm")
            yield from self._shown()
            body = VerticalScroll(id="form-body")
            body.can_focus = False
            with body:
                for field in self.fields:
                    yield Static(field.label, markup=False, classes="form-label")
                    yield self._editor(field)
            yield Static("", markup=False, id="form-reason")
            yield Static(self._hints(), markup=False, id="form-hints")

    def on_mount(self) -> None:
        self._fit()
        super().on_mount()
        body = self.query_one("#form-body", VerticalScroll)
        # focusing the first field must not scroll its label out of sight
        self.call_after_refresh(body.scroll_home, animate=False)

    def on_resize(self) -> None:
        self._fit()

    def _fit(self) -> None:
        taken = self._shows_rows() + 1 if self.shows else 0
        room = max(self.app.size.height - FORM_CHROME - taken, 3)
        self.query_one("#form-body", VerticalScroll).styles.max_height = room

    def _editor(self, field: FormField) -> Widget:
        ident = self.field_id(field)
        if field.kind == "record":
            return RecordPicker(self.client, self.project, self.command, field.name, id=ident)
        if field.kind == "choice" and field.required and not field.default:
            return RequiredChoice(field.choices, id=ident)
        return super()._editor(field)

    def value_of(self, field: FormField) -> str:
        widget = self.query_one(f"#{self.field_id(field)}")
        if isinstance(widget, RecordPicker):
            return widget.value
        return super().value_of(field)

    def reason(self) -> str:
        for field in self.fields:
            if field.required and not self.value_of(field):
                return f"{field.label} is required."
        return ""


__all__ = ["RecordPicker", "RegisterFormScreen", "RequiredChoice"]
