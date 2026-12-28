"""The log of any register of a kit module (P2-KIT-S9): one screen, drawn from the declaration.

Columns, cells, the summary and the record page come from ``tl_tui.kit_ui``; the rows from
``list_register``. Each filter has its key (``kit_ui.filter_keys``): a choice filter steps through
its values, a flag goes on and off, a reference filter asks for a key (again: off).
``v`` shows the next named list, ``n`` creates (for a person
who holds the command's word), ``x`` and ``X`` write the export of what is shown (where the register
offers it and the person holds its export word), Enter opens the record. The actions are the
server's offers for the highlighted record, built with the version the list shows. Cursor, filters
and list stay through every reload.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, ClassVar

from textual import events
from textual.binding import Binding, BindingType
from textual.widgets import Input
from tl_core.actions import RecordActions
from tl_core.auth.module_roles import load_role_table, normalise_word
from tl_core.kit.reads import MAX_LIMIT, MSG_CHOICE
from tl_core.kit.registry import Register, find_register
from tl_core.services.errors import RecordNotFoundError
from tl_schema.kit.ir import FilterIR

from tl_tui import kit_ui
from tl_tui.action_ui import ActionUi, FormField, offered, stamp
from tl_tui.client import ClientInterface
from tl_tui.create_ui import CreateUi
from tl_tui.display import mode_of
from tl_tui.errors import CLIENT_ERRORS, describe_error
from tl_tui.layout import Panel, render
from tl_tui.log_actions import log_actions, run_module_command, screen_runner
from tl_tui.widgets.log_screen import LogAction, LogScreen
from tl_tui.widgets.people_labels import PeopleLabelled
from tl_tui.widgets.register_form import RegisterFormScreen
from tl_tui.widgets.register_page import RegisterPage

Row = dict[str, Any]


def _sent(value: Any) -> str:
    """A row's value as ``list_register`` takes it back: a bool column takes ``true`` or
    ``false``."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


class RegisterLogScreen(LogScreen[Row], PeopleLabelled):
    """The register ``slug`` of ``project`` (the id, not the scope)."""

    slug: str = ""
    list_name: str = "all"
    _filters: dict[str, str] | None = None  # the filters set; made on first use

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("v", "next_list", "Next list", show=False),
        Binding("n", "new", "New", show=False),
        Binding("x", "export_csv", "Export CSV", show=False),
        Binding("X", "export_jsonl", "Export JSONL", show=False),
    ]

    def __init__(self, client: ClientInterface, project: str, slug: str = "") -> None:
        super().__init__()
        self.client = client
        self.project = project
        self.slug = slug or self.slug
        self.total = 0
        self.summary = ""  # the register's summary line, as last read
        self.creatable: tuple[CreateUi, ...] = ()  # the creates the person holds the word of
        self._seen: dict[str, list[str]] = {}  # the values of a choice filter with no declared ones
        record = self.register.record
        # an export word is known to be held only once the roles are read
        self.exportable = record.export == "all" and not record.export_word
        vars(self).update(LOG_NAME=f"{record.noun.capitalize()} register", THINGS=record.plural)
        self._show_key_texts()

    # --- the declaration -----------------------------------------------------------------

    @property
    def register(self) -> Register:
        found = find_register(self.slug)
        assert found is not None, self.slug
        return found

    @property
    def filters(self) -> dict[str, str]:
        """The filters set, by name, as ``list_register`` takes them."""
        if self._filters is None:
            self._filters = {}
        return self._filters

    def _list_names(self) -> list[str]:
        names = [li.name for li in self.register.record.lists]
        return names if "all" in names else ["all", *names]

    def _filter_keys(self) -> dict[str, FilterIR]:
        keys = kit_ui.filter_keys(self.register)
        return {keys[f.name]: f for f in self.register.record.filters if keys[f.name]}

    def _column(self, envelope: str) -> str:
        return next(
            (
                c.name
                for c in self.register.record.columns
                if (c.source, c.column) == ("envelope", envelope)
            ),
            "",
        )

    def _show_key_texts(self) -> None:
        """The keys row, the one-text hints and the help lines, from the declaration."""
        record = self.register.record
        cells = ["/ filter"]
        help_keys: list[tuple[str, str]] = []
        for key, flt in self._filter_keys().items():
            cells.append(f"{key} {flt.label.lower()}")
            if flt.kind == "flag":
                what = f"Show only the {flt.label.lower()} {record.plural} (again: all)"
            elif flt.kind == "ref":
                what = f"Type a {flt.label.lower()} key to show its {record.plural} (again: all)"
            else:
                what = f"Show the next {flt.label.lower()}: all, then each"
            help_keys.append((key, what))
        if len(self._list_names()) > 1:
            cells.append("v list")
            help_keys.append(("v", "Show the next list"))
        if self.creatable:
            cells.append("n new")
            help_keys.append(("n", "Add a record"))
        more: list[str] = []
        if self.exportable:
            cells.append("x export")
            more.append("X export JSONL")
            name = f"{self.slug}-{self.project}"
            help_keys.append(("x", f"Write the visible list as CSV to {name}.csv"))
            help_keys.append(("X", f"Write the visible list as JSONL to {name}.jsonl"))
        hints = "  ".join([*cells, *more, "F5 reload", "Esc back"])
        vars(self).update(KEY_CELLS=tuple(cells), KEY_HINTS=hints, HELP_KEYS=tuple(help_keys))

    # --- the log's hooks -----------------------------------------------------------------

    def log_project(self) -> str:
        return self.project

    def columns(self) -> Sequence[str]:
        return kit_ui.columns(self.register, self.list_name)

    def drop_order(self) -> Sequence[str]:
        return kit_ui.drop_order(self.register, self.list_name)

    def load_rows(self) -> Sequence[Row]:
        self.warm_people()
        filters = dict(self.filters)
        page = self.client.list_register(
            self.project,
            self.slug,
            list_name=self.list_name,
            filters=filters,
            limit=MAX_LIMIT,
        )
        self.total = page.total
        if not filters and self.list_name == "all":
            self._note_values(page.rows)
        self.creatable = self._held_creates()
        self.exportable = self._may_export()
        self.summary = kit_ui.summary(
            self.register,
            page.rows,
            page.total,
            today=page.as_of or "",  # the read's day; with none, nothing counts as overdue
            filters=filters,
        )
        if page.total > len(page.rows):
            self.summary += f" (first {len(page.rows)} shown)"
        return page.rows

    def row_key(self, row: Row) -> str:
        return str(row["id"])

    def row_cells(self, row: Row) -> Sequence[str]:
        return kit_ui.cells(self.register, row, self.people_labels, self.list_name)

    def row_record(self, row: Row) -> tuple[str, str]:
        return (
            str(row.get(self._column("key")) or ""),
            str(row.get(self._column("title")) or ""),
        )

    def panel_text(self, row: Row | None) -> Panel:
        """The highlighted record: one ``get_register_record`` read for it."""
        if row is None:
            return self.empty_line()
        noun = self.register.record.noun
        try:
            detail = self.client.get_register_record(
                self.project, self.slug, self.row_record(row)[0], sections=False
            )
        except RecordNotFoundError:
            self.say(f"No such {noun}.", error=True)
            return RegisterPage.UNREADABLE.format(noun=noun)
        except CLIENT_ERRORS as exc:
            self.say(describe_error(exc), error=True)
            return RegisterPage.UNREADABLE.format(noun=noun)
        technical = mode_of(self.app).technical
        return render(
            kit_ui.page(self.register, detail, self.people_labels, technical=technical, panel=False)
        )

    def actions_for(self, row: Row) -> Sequence[LogAction]:
        """The server's offers for the row, each built with the version the row shows."""
        offers: RecordActions = self.client.allowed_actions(row["id"])
        ui: dict[str, ActionUi] = {}
        for offer in offers.actions:
            entry = kit_ui.find_action(offer.command)
            if entry is not None and entry.key:  # a row with no key left is not bound
                ui[offer.command] = offered(entry, offer)
        commands = {id(entry): name for name, entry in ui.items()}

        def form(label: str, entry: ActionUi) -> RegisterFormScreen:
            return RegisterFormScreen(
                self.client,
                self.project,
                commands[id(entry)],
                label,
                entry.questions,
                confirm=entry.confirm,
                shows=entry.shows,
            )

        run = screen_runner(self, self.client, actor=self._actor(), scope=self._scope(), form=form)
        return log_actions(offers, ui, run, version=row["version"])

    def summary_text(self) -> str:
        return self.summary

    def chips(self) -> Sequence[tuple[str, str]]:
        """The named list and the filters set, with the key that changes each."""
        found: list[tuple[str, str]] = []
        record = self.register.record
        if self.list_name != "all":
            label = next(li.label for li in record.lists if li.name == self.list_name)
            found.append(("v", f"list {label.lower()}"))
        for key, flt in self._filter_keys().items():
            value = self.filters.get(flt.name)
            if value is None:
                continue
            if flt.kind == "flag":
                found.append((key, flt.label.lower()))
            elif flt.kind == "ref":
                found.append((key, f"{flt.label.lower()} {value}"))
            else:
                found.append((key, f"{flt.label.lower()} {value.replace('_', ' ')}"))
        return found

    def create_key(self) -> str | None:
        return "n" if self.creatable else None

    def can_create(self) -> bool:
        return bool(self.creatable)

    def open_row(self, row: Row) -> None:
        self.app.push_screen(self.page_screen(self.row_record(row)[0]), lambda _: self.reload())

    def page_screen(self, key: str) -> RegisterPage:
        return RegisterPage(self.client, self.project, key, self.slug)

    def _fill(self, keep: str | None = None, *, reread: bool = False) -> None:
        super()._fill(keep, reread=reread)
        self._show_key_texts()
        self._show_keys()

    # --- filters, lists and export -------------------------------------------------------

    def on_key(self, event: events.Key) -> None:
        """A filter's key. ``LogScreen.on_key`` runs after it for the rest."""
        flt = self._filter_keys().get(event.key)
        if flt is None or isinstance(self.focused, Input):
            return
        event.stop()
        current = self.filters.pop(flt.name, None)
        if flt.kind == "flag":
            if current is None:
                self.filters[flt.name] = "true"
        elif flt.kind == "ref":
            if current is None:
                self._ask_key(flt)
                return
        else:
            options = [None, *(flt.choices or self._seen.get(flt.name, []))]
            at = options.index(current) if current in options else 0
            value = options[(at + 1) % len(options)]
            if value is not None:
                self.filters[flt.name] = value
        self.reload()

    def _ask_key(self, flt: FilterIR) -> None:
        """A typed key: no list of values is kept or shown."""

        def answered(answers: dict[str, str] | None) -> None:
            if answers is None:
                return
            key = answers["key"]
            # a paste can carry what no column holds; the read raises on it, past every handler
            if "\x00" in key or key.encode("utf-8", "ignore").decode() != key:
                self.say(MSG_CHOICE, error=True)
                return
            self.filters[flt.name] = key
            self.reload()

        title = f"Filter by {flt.label.lower()}"
        fields = (FormField("key", f"{flt.label} key"),)
        self.app.push_screen(
            RegisterFormScreen(self.client, self.project, "", title, fields), answered
        )

    def _note_values(self, rows: Sequence[Row]) -> None:
        """The values of the unfiltered rows, for a choice filter that declares none."""
        record = self.register.record
        for flt in record.filters:
            if flt.kind != "choice" or flt.choices:
                continue
            term = flt.terms[0]
            name = next(
                (
                    c.name
                    for c in record.columns
                    if (c.source, c.column) == (term.source, term.column)
                ),
                "",
            )
            self._seen[flt.name] = sorted({_sent(r[name]) for r in rows if r.get(name) is not None})

    def action_next_list(self) -> None:
        names = self._list_names()
        if len(names) == 1:
            return
        self.list_name = names[(names.index(self.list_name) + 1) % len(names)]
        self.reload()

    def action_export_csv(self) -> None:
        self._export("csv")

    def action_export_jsonl(self) -> None:
        self._export("jsonl")

    def _export(self, fmt: str) -> None:
        """Write the export of the list and filters to the working directory; say where."""
        if not self.exportable:
            return
        try:
            text = self.client.export_register(
                self.project,
                self.slug,
                fmt=fmt,
                list_name=self.list_name,
                filters=dict(self.filters),
            )
        except CLIENT_ERRORS as exc:
            self.say(describe_error(exc), error=True)
            return
        name = f"{self.slug}-{self.project}.{fmt}"
        try:
            with (Path.cwd() / name).open("w", encoding="utf-8", newline="") as handle:
                handle.write(text)
        except OSError:
            self.say(f"The export ./{name} could not be written.", error=True)
            return
        # the read's cap holds for the export too
        capped = f" (first {MAX_LIMIT} rows)" if self.total > MAX_LIMIT else ""
        self.say(f"Wrote ./{name}{capped}")

    # --- create --------------------------------------------------------------------------

    def _actor(self) -> str:
        return str(getattr(self.app, "actor", "user:dev"))

    def _scope(self) -> str:
        return f"project:{self.project}"

    def _held_creates(self) -> tuple[CreateUi, ...]:
        """The creates whose word the person's roles hold here; never read from the records."""
        rows = kit_ui.create_rows(self.register)
        if not rows or self._actor().startswith("agent:"):
            return ()
        holds = self._holder_of_words()
        held = {c.name for c in self.register.creates if holds(c.word)}
        return tuple(r for r in rows if r.command in held)

    def _holder_of_words(self) -> Callable[[str], bool]:
        """Whether the person's roles hold a word here; they hold none when they cannot be read."""
        try:
            views = self.client.my_roles(self._scope())
        except CLIENT_ERRORS:
            return lambda _: False
        view = next((v for v in views if v.module == self.register.kit.name), None)
        if view is None:
            return lambda _: False
        words = load_role_table().words_of(frozenset(view.roles))

        def holds(declared: str) -> bool:
            word = normalise_word(declared)
            if word == "admin":
                return view.source == "admin"
            return ("user" if word == "company" else word) in words

        return holds

    def _may_export(self) -> bool:
        record = self.register.record
        if record.export != "all":
            return False
        if not record.export_word:
            return True
        return not self._actor().startswith("agent:") and self._holder_of_words()(
            record.export_word
        )

    def action_new(self) -> None:
        if not self.creatable:
            return
        if len(self.creatable) == 1:
            self._ask_create(self.creatable[0])
            return
        labels = {row.label: row for row in self.creatable}
        which = FormField("create", "Add", kind="choice", choices=tuple(labels))

        def chosen(answers: dict[str, str] | None) -> None:
            if answers is not None:
                self._ask_create(labels[answers["create"]])

        self.app.push_screen(
            RegisterFormScreen(self.client, self.project, "", "Add", (which,)), chosen
        )

    def _ask_create(self, row: CreateUi) -> None:
        confirm = next(c.confirm for c in self.register.creates if c.name == row.command)

        def answered(answers: dict[str, str] | None) -> None:
            if answers is not None:
                self.attempt(self._sender(row, answers))

        self.app.push_screen(
            RegisterFormScreen(
                self.client,
                self.project,
                row.command,
                row.label,
                row.fields,
                confirm=confirm or None,
            ),
            answered,
        )

    def _sender(self, row: CreateUi, answers: dict[str, str]) -> Callable[[], None]:
        def send() -> None:
            cmd = stamp(row.build(answers), actor=self._actor(), scope=self._scope())
            self.command(
                row.label,
                lambda: run_module_command(self.client, row.command, cmd),
                record=False,
            )

        return send


__all__ = ["RegisterLogScreen"]
