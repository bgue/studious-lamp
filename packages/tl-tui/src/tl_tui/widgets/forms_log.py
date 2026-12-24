"""The forms log, a submission's record screen and the fill runner (V3-F1b; skill ``tui-layout``).

``FormsLogScreen`` is a ``LogScreen`` with two views: ``1`` the project's submissions (number, form,
state, author, submitted) and ``2`` the published templates; Tab walks them. Enter on a submission
opens ``FormSubmissionScreen`` (everything, each question in words with its answer), except one of
the person's own drafts, which opens the runner with the saved answers in place (resume); Enter
or ``f`` on a published template opens ``FormRunnerScreen``, which fills it one question at a
time through ``tl_core.forms.runner`` (Enter answers, Up goes back, an empty line skips an
optional question, the review page and Enter send it). The send is ``SubmitForm`` through
``client.form_command`` as the person; what the server refuses is the status line, in the words
``tl form`` prints. A hidden or another person's draft submission is never in the rows, and its
key opens the same "not found" a missing key does (the client reads under the viewer's filter).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import UTC, date, timedelta
from typing import Any, ClassVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical, VerticalScroll
from textual.events import Key
from textual.screen import ModalScreen
from textual.widgets import DataTable, Input, Static
from tl_core.forms import runner
from tl_core.query.clock import current_clock
from tl_mod_forms.commands import DiscardFormDraft, SaveFormDraft, SubmitForm
from tl_mod_forms.views import SubmissionDetail, SubmissionRow, TemplateRow

from tl_tui import form_runner_text as text
from tl_tui.busy_text import still_working_text
from tl_tui.client import ClientInterface
from tl_tui.display import Labels, mode_of
from tl_tui.errors import CLIENT_ERRORS, describe_error
from tl_tui.labels_load import load_labels, with_authors
from tl_tui.layout import Adaptive, Page, Panel, render
from tl_tui.widgets.busy import busy_of, run_command
from tl_tui.widgets.log_screen import LogAction, LogScreen

PUBLISHED = "Published"
DRAFT = "Draft"
LIST_LIMIT = 500
SENT = "Submitted "
Row = SubmissionRow | TemplateRow


def terminal_day() -> date:
    """Today without the server's word: in the zone of the installed clock when one is set (not
    UTC, the default), else the terminal's own day."""
    clock = current_clock()
    now = clock.now()
    return (now.astimezone() if clock.tz is UTC else now.astimezone(clock.tz)).date()


def day_shift(as_of: str | None) -> timedelta:
    """How far the site's day (``as_of``, from a read) is from the terminal's. The shift is kept,
    not the day, so a screen left open past midnight moves on with the clock."""
    return date.fromisoformat(as_of) - terminal_day() if as_of else timedelta(0)


class FormsLogScreen(LogScreen[Row]):
    """The forms of ``project`` (the id, not the scope): submissions, or published templates."""

    LOG_NAME: ClassVar[str] = text.VIEW_TITLES[text.SUBMISSIONS]
    THINGS: ClassVar[str] = "forms"
    KEY_HINTS: ClassVar[str] = (
        "1 submissions  2 templates  Tab next view  / filter  F5 reload  Esc back"
    )
    KEY_CELLS: ClassVar[tuple[str, ...]] = ("1 submissions", "2 templates", "/ filter")
    HELP_KEYS: ClassVar[tuple[tuple[str, str], ...]] = (
        ("1", "Show the project's form submissions"),
        ("2", "Show the form templates (f or Enter fills a published one)"),
        ("Tab", "Show the other view"),
    )

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("1", "view('submissions')", "Submissions", show=False),
        Binding("2", "view('templates')", "Templates", show=False),
        Binding("tab", "next_view", "Next view", show=False),
    ]

    def __init__(self, client: ClientInterface, project: str) -> None:
        super().__init__()
        self.client = client
        self.project = project
        self.forms_view = text.SUBMISSIONS
        self.templates: dict[str, TemplateRow] = {}  # by id, as last read
        self.total = 0
        self._summary = ""
        self._sent = ""  # the number just sent, named in the status line until the view changes
        self._labels = Labels()  # names of the page's authors (U1c), read once per page

    # --- the log's hooks -----------------------------------------------------------------

    def log_project(self) -> str:
        return self.project

    def columns(self) -> Sequence[str]:
        return (
            text.SUBMISSION_COLUMNS
            if self.forms_view == text.SUBMISSIONS
            else text.TEMPLATE_COLUMNS
        )

    def drop_order(self) -> Sequence[str]:
        return text.SUBMISSION_DROP if self.forms_view == text.SUBMISSIONS else text.TEMPLATE_DROP

    def shrink_columns(self) -> Sequence[str]:
        return ("Author",)

    def load_rows(self) -> Sequence[Row]:
        """The view's rows, as the client gives them (hidden ones are not there)."""
        if self.forms_view == text.TEMPLATES:
            page = self.client.list_form_templates(state=PUBLISHED, limit=LIST_LIMIT)
            self.templates.update({r.id: r for r in page.rows})
            self.total = page.total
            self._summary = text.template_summary(page.total, len(page.rows))
            return page.rows
        try:
            self.templates = {
                r.id: r for r in self.client.list_form_templates(limit=LIST_LIMIT).rows
            }
        except CLIENT_ERRORS:
            self.templates = {}  # the titles are a convenience; the submissions still list
        subs = self.client.list_form_submissions(self.project, limit=LIST_LIMIT)
        self.total = subs.total
        self._labels = with_authors(
            self.client,
            load_labels(self.client, f"project:{self.project}"),
            [r.id for r in subs.rows],
        )
        self._summary = text.submission_summary(
            text.counts_of(subs.rows), subs.total, len(subs.rows)
        )
        return subs.rows

    def row_key(self, row: Row) -> str:
        return (row.key or row.id) if isinstance(row, SubmissionRow) else row.id

    def row_cells(self, row: Row) -> Sequence[str]:
        if isinstance(row, SubmissionRow):
            titles = {i: t.title or "" for i, t in self.templates.items()}
            return text.submission_cells(row, titles, self._labels)
        return text.template_cells(row)

    def row_record(self, row: Row) -> tuple[str, str]:
        if isinstance(row, SubmissionRow):
            template = self.templates.get(row.template_id or "")
            return (text.submission_number(row), (template.title or "") if template else "")
        return (row.key or "", row.title or "")

    def panel_text(self, row: Row | None) -> Panel:
        if row is None:
            return self.empty_line()
        technical = mode_of(self.app).technical
        if isinstance(row, TemplateRow):
            return render(text.template_page(row, technical=technical, panel=True))
        try:
            detail = self.client.get_form_submission(self.project, row.key or row.id)
        except CLIENT_ERRORS as exc:
            self.say(describe_error(exc), error=True)
            return "This form could not be read."
        template = self.templates.get(row.template_id or "")
        return render(
            text.submission_page(
                detail, template, labels=self._labels, technical=technical, panel=True
            )
        )

    def actions_for(self, row: Row) -> Sequence[LogAction]:
        """A published template is filled with ``f``; a submission has no action in the log."""
        if isinstance(row, TemplateRow) and row.state == PUBLISHED:
            return [LogAction("f", "Fill this form", lambda: self._fill_form(row))]
        return []

    def summary_text(self) -> str:
        return f"{SENT}{self._sent} · {self._summary}" if self._sent else self._summary

    def open_row(self, row: Row) -> None:
        if isinstance(row, SubmissionRow) and self._resumable(row):
            self._resume_draft(row)
        elif isinstance(row, SubmissionRow):
            self.app.push_screen(FormSubmissionScreen(self.client, self.project, row.key or row.id))
        elif row.state == PUBLISHED:
            self._fill_form(row)
        else:
            self.say("Only a published template can be filled.")

    # --- views ---------------------------------------------------------------------------

    def action_view(self, which: str) -> None:
        if which in text.VIEW_TITLES and which != self.forms_view:
            self._switch(which)

    def action_next_view(self) -> None:
        self._switch(text.TEMPLATES if self.forms_view == text.SUBMISSIONS else text.SUBMISSIONS)

    def _switch(self, which: str) -> None:
        """Show another view: its columns first, then its rows."""
        self.forms_view = which
        self._sent = ""
        self.LOG_NAME = text.VIEW_TITLES[which]  # pyright: ignore[reportAttributeAccessIssue]
        self.rows = []  # the rows of the other view are not rows of this one
        table = self.query_one("#log-table", DataTable)
        table.clear(columns=True)
        table.add_columns(*self.columns())
        self._fill(None)
        self.reload()

    # --- filling -------------------------------------------------------------------------

    def _fill_form(self, row: TemplateRow) -> None:
        self.app.push_screen(FormRunnerScreen(self.client, self.project, row), self._filled)

    def _resumable(self, row: SubmissionRow) -> bool:
        """A draft (only its author lists it), or a returned form whose author the server says the
        person is (``is_author``, V3-FD): its working draft is theirs alone. ``app.actor`` is not
        asked: on a remote launch with a bare token it is display-only."""
        if row.state == DRAFT:
            return True
        if row.state != text.RETURNED:
            return False
        try:
            return self.client.get_form_submission(self.project, row.key or row.id).is_author
        except CLIENT_ERRORS:
            return False

    def _resume_draft(self, row: SubmissionRow) -> None:
        """Enter on one of the person's own drafts: the runner, with the saved answers in place."""
        template = self.templates.get(row.template_id or "")
        if template is None:
            self.say("The form of this draft could not be read.", error=True)
            return
        self.app.push_screen(
            FormRunnerScreen(self.client, self.project, template, draft=row), self._filled
        )

    def _filled(self, number: str | None) -> None:
        """The runner closed: after a send, show the submissions with the new number in them."""
        if number is None:  # cancelled, or left after a save: the log shows a saved draft
            if self.forms_view == text.SUBMISSIONS:
                self.reload()
            return
        self._switch(text.SUBMISSIONS)
        self._sent = number


class FormSubmissionScreen(ModalScreen[None]):
    """One submission in full. Esc closes it, F5 reads it again. A key that is not a submission
    this person may read is one "not found", whether it is missing, hidden or another's draft."""

    KEY_HINTS: ClassVar[str] = "Esc back  F5 reload"

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape", "close", "Close", show=False),
        Binding("f5", "reload", "Reload", show=False),
    ]

    DEFAULT_CSS = """
    FormSubmissionScreen { background: $surface; }
    FormSubmissionScreen #fs-body { height: 1fr; padding: 0 1; }
    FormSubmissionScreen #fs-keys { height: 1; color: $text-muted; }
    FormSubmissionScreen #fs-status { height: 1; }
    """

    def __init__(self, client: ClientInterface, project: str, key: str) -> None:
        super().__init__()
        self.client = client
        self.project = project
        self.key = key
        self.detail: SubmissionDetail | None = None
        self._gen = 0

    def compose(self) -> ComposeResult:
        with Vertical():
            with VerticalScroll(id="fs-body"):
                yield Static("", markup=False, id="fs-page")
            yield Static(self.KEY_HINTS, markup=False, id="fs-keys")
            yield Static("", markup=False, id="fs-status")

    def on_mount(self) -> None:
        self.reload()

    def reload(self) -> None:
        self._gen += 1
        self.run_worker(
            self._load(self._gen, mode_of(self.app).technical), group="form", exclusive=True
        )

    def _read(
        self,
    ) -> tuple[SubmissionDetail, TemplateRow | None, list[dict[str, Any]], Labels]:
        detail = self.client.get_form_submission(self.project, self.key)
        template: TemplateRow | None = None
        fields: list[dict[str, Any]] = []
        try:
            rows = self.client.list_form_templates(limit=LIST_LIMIT).rows
            template = next((r for r in rows if r.id == detail.row.template_id), None)
            if template is not None and template.key and template.version:
                body = self.client.get_form_template(
                    template.key, detail.row.template_version or template.version
                )
                fields = list(body["fields"])
        except CLIENT_ERRORS:
            pass  # the questions' words are a convenience; the answers still show by id
        names = with_authors(
            self.client, load_labels(self.client, f"project:{self.project}"), [detail.row.id]
        )
        return detail, template, fields, names

    async def _load(self, gen: int, technical: bool) -> None:
        try:
            detail, template, fields, names = await asyncio.to_thread(self._read)
        except CLIENT_ERRORS as exc:
            if gen == self._gen and self.is_attached:
                self.detail = None
                self._show(None, describe_error(exc))
            return
        if gen == self._gen and self.is_attached:
            self.detail = detail
            self._show(
                text.submission_page(detail, template, fields, names, technical=technical), ""
            )

    def _show(self, page: Page | None, error: str) -> None:
        body: Adaptive | str = render(page) if page is not None else "This form could not be read."
        self.query_one("#fs-page", Static).update(body)
        self.query_one("#fs-status", Static).update(("! " + error) if error else "")

    def action_reload(self) -> None:
        self.reload()

    def action_close(self) -> None:
        self.dismiss(None)


class FormRunnerScreen(ModalScreen[str | None]):
    """Fill one published template, one visible question at a time (``tl_core.forms.runner``).

    Closes with the new number after a send, with ``None`` when left. Ctrl+S saves a server draft
    (``SaveFormDraft``); Esc on unsaved work asks ``s`` save, ``d`` discard, ``k`` keep editing; a
    date question takes ``t``, ``y``, ``+N`` and ``mon``..``sun`` typed, parsed on Enter."""

    KEY_FILL: ClassVar[str] = text.KEY_FILL
    KEY_REVIEW: ClassVar[str] = text.KEY_REVIEW

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape", "cancel", "Leave", show=False),
        Binding("ctrl+s", "save_draft", "Save draft", show=False),
        Binding("ctrl+t", "discard_working", "Discard working draft", show=False),
        Binding("up", "back", "Back", show=False),
        Binding("enter", "send", "Send", show=False),
    ]

    DEFAULT_CSS = """
    FormRunnerScreen { background: $surface; }
    FormRunnerScreen > Vertical { padding: 0 1; }
    FormRunnerScreen #fr-head { height: 1; text-style: bold; }
    FormRunnerScreen #fr-body { height: 1fr; }
    FormRunnerScreen #fr-input { height: 3; }
    FormRunnerScreen #fr-keys { height: 1; color: $text-muted; }
    FormRunnerScreen #fr-status { height: 1; }
    """

    def __init__(
        self,
        client: ClientInterface,
        project: str,
        template: TemplateRow,
        draft: SubmissionRow | None = None,
        today: Callable[[], date] | None = None,
    ) -> None:
        super().__init__()
        self.client = client
        self.project = project
        self.template = template
        self.draft = draft  # a draft being resumed: its answers fill the steps, its id is sent
        self.fields: list[dict[str, Any]] = []
        self.state: runner.RunnerState | None = None
        self.ready = False
        # "today" is the site's day, as the server's reads give it (the TUI holds no project
        # setting): the terminal's day moved by ``day_shift``, read each time a form is opened
        self.day_shift = timedelta(0)
        self.today = today or (lambda: terminal_day() + self.day_shift)
        self._baseline: list[dict[str, Any]] = []  # the answers as last loaded or saved
        self._shown = ""  # what the line showed when the question was drawn
        self._asking = False  # the leave question (or the discard question) is up
        self._confirming = False  # the discard question is up (y or n)
        self._author = False  # the server's answer: the person wrote this form (is_author)
        self._working = False  # the server's answer: a working draft is kept (has_working_draft)
        self._echo = False  # the status line shows a date echo
        self._note: str | None = None  # the reviewer's note on a returned form

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static("", markup=False, id="fr-head")
            with VerticalScroll(id="fr-body"):
                yield Static("", markup=False, id="fr-page")
            yield Input(placeholder="Answer", id="fr-input")
            yield Static(self.KEY_FILL, markup=False, id="fr-keys")
            yield Static("", markup=False, id="fr-status")

    def on_mount(self) -> None:
        self.run_worker(self._load(), group="runner", exclusive=True)

    def _read(self) -> tuple[Any, list[dict[str, Any]]]:
        """The template version the form was started with, and the draft's saved answers."""
        version = (self.draft.template_version if self.draft else None) or self.template.version
        body = self.client.get_form_template(self.template.key or "", version or 1)
        if self.draft is None:
            self.day_shift = self._read_day_shift()
            return body, []
        found = self.client.get_form_submission(self.project, self.draft.key or self.draft.id)
        self.draft = found.row  # the version read now is the one the send expects
        self.day_shift = day_shift(found.as_of)
        self._note = found.review_note
        self._author = found.is_author
        self._working = found.has_working_draft
        return body, list(found.answers)

    def _read_day_shift(self) -> timedelta:
        """A new form reads nothing of the project, so one row of its submissions is asked for the
        day. A read that fails leaves the terminal's day."""
        try:
            return day_shift(self.client.list_form_submissions(self.project, limit=1).as_of)
        except CLIENT_ERRORS:
            return timedelta(0)

    async def _load(self) -> None:
        try:
            body, saved = await asyncio.to_thread(self._read)
        except CLIENT_ERRORS as exc:
            if self.is_attached:
                self._status(describe_error(exc), error=True)
                self.query_one("#fr-input", Input).display = False
            return
        if not self.is_attached:
            return
        self.fields = list(body["fields"])
        fmt = int(body["row"].get("format_version") or 2)
        self.state = runner.start(self.fields, fmt=fmt, answers=saved)
        self._baseline = self._answers()
        self.ready = True
        self._draw()
        if self.draft is not None and self.draft.state == text.RETURNED:
            self._status(text.returned_note(self._note))

    # --- drawing -------------------------------------------------------------------------

    def _title(self) -> str:
        return self.template.title or self.template.key or "Form"

    def _status(self, line: str, *, error: bool = False) -> None:
        self._echo = False
        self.query_one("#fr-status", Static).update(("! " if error else "") + line)

    def say(self, text: str, *, error: bool = False) -> None:
        """The status line, for the busy helper (its text already carries any ``! `` mark)."""
        self._status(text)

    def status_released(self) -> None:
        """A held Done or failure timed out."""
        if not self._asking:
            self._status("")

    def _answers(self) -> list[dict[str, Any]]:
        assert self.state is not None
        return text.partial_answers(runner.review(self.state, self.fields), fmt=self.state.fmt)

    def _typed(self) -> bool:
        """Text typed on the line and not entered yet."""
        field = self.query_one("#fr-input", Input)
        return field.display and field.value.strip() != self._shown.strip()

    def dirty(self) -> bool:
        """Work that is not in the server draft: answers changed, or text typed, not entered."""
        if self.state is None:
            return False
        return self._answers() != self._baseline or self._typed()

    def _draw(self) -> None:
        assert self.state is not None
        head = self.query_one("#fr-head", Static)
        page = self.query_one("#fr-page", Static)
        field = self.query_one("#fr-input", Input)
        keys = self.query_one("#fr-keys", Static)
        current = runner.step(self.state, self.fields)
        if current is None:  # the review
            head.update(f"{self._title()} · Review")
            page.update(
                render(text.review_page(runner.review(self.state, self.fields), self._title()))
            )
            field.display = False
            field.value = ""
            self._shown = ""
            keys.update(self.KEY_REVIEW + self._discard_hint())
            self.set_focus(None)
            return
        head.update(f"{self._title()} · {text.step_head(current)}")
        page.update("\n".join(text.step_lines(current)))
        field.display = True
        field.value = text.value_input(current)
        self._shown = field.value
        keys.update(self.KEY_FILL + self._discard_hint())
        field.focus()
        field.select_all()  # a typed answer replaces the one shown after Back

    # --- keys ----------------------------------------------------------------------------

    def on_input_changed(self, event: Input.Changed) -> None:
        """A date question echoes a shortcut as it is typed: ``fri -> 2026-12-04 (Fri)``."""
        event.stop()
        if self.state is None or self._asking or busy_of(self.app).working:
            return
        current = runner.step(self.state, self.fields)
        echo = (
            text.date_echo(event.value, self.today()) if current and current.kind == "date" else ""
        )
        if echo:
            self._status(echo)
            self._echo = True
        elif self._echo:
            self._status("")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Enter on the answer line: answer (or skip an empty optional line) and move on."""
        event.stop()
        if self.state is None or self._asking:
            return
        current = runner.step(self.state, self.fields)
        if current is None:
            return
        raw = event.value.strip()
        refusal = text.date_refusal(raw) if current.kind == "date" else ""
        if refusal:
            self._status(refusal, error=True)
            return
        if not raw:
            moved, problems = runner.skip(self.state, self.fields)
        else:
            moved, problems = runner.answer(
                self.state, self.fields, text.parse_answer(current, raw, self.today())
            )
        if problems:
            self._status(text.problems_text(problems), error=True)
            return
        self.state = moved
        self._status("")
        self._draw()

    def action_back(self) -> None:
        if self.state is None or self._asking:
            return
        self.state = runner.back(self.state, self.fields)
        self._status("")
        self._draw()

    def action_send(self) -> None:
        """Enter on the review page: send the confirmed answers as the person."""
        if self.state is None or self.state.phase != "review" or self._asking:
            return
        if busy_of(self.app).working:  # a save in flight: its row is the one the send expects
            self.say(still_working_text(busy_of(self.app).label))
            return
        try:
            answers = runner.confirm(self.state, self.fields)
        except runner.RunnerError as exc:
            self._status(text.problems_text(exc.problems), error=True)
            return
        try:
            cmd = SubmitForm(
                actor=str(getattr(self.app, "actor", "user:dev")),
                source="tui",
                scope=f"project:{self.project}",
                template_id=None if self.draft else self.template.id,
                draft_id=self.draft.id if self.draft else None,
                answers=answers,
                expected_version=self.draft.version if self.draft else None,
            )
            made = self.client.form_command("SubmitForm", cmd)
        except CLIENT_ERRORS as exc:
            self._status(describe_error(exc), error=True)
            return
        self.dismiss(str(made.key or made.stream_id))

    # --- saving and leaving --------------------------------------------------------------

    def _save(self, then: Callable[[], None] | None = None) -> bool:
        """Save the answers so far as a server draft. The first save makes the row; ``self.draft``
        becomes the row read back after every save, so Send continues it (one submission) and the
        next save carries the version it now has. ``then`` runs after a save that worked."""
        if self.state is None:
            return False
        answers = self._answers()
        typed = self._typed()
        held = self.draft
        saved: list[SubmissionRow] = []
        kept: list[bool] = []

        def call() -> None:
            cmd = SaveFormDraft(
                actor=str(getattr(self.app, "actor", "user:dev")),
                source="tui",
                scope=f"project:{self.project}",
                template_id=None if held else self.template.id,
                draft_id=held.id if held else None,
                answers=answers,
                expected_version=held.version if held else None,
            )
            made = self.client.form_command("SaveFormDraft", cmd)
            # the write has committed: keep its stream and version at once, so a failed read-back
            # cannot make the next save start a second draft
            self.draft = (
                replace(held, version=made.version)
                if held
                else SubmissionRow(
                    id=made.stream_id,
                    key=made.key,
                    state=DRAFT,
                    template_id=self.template.id,
                    template_version=self.template.version,
                    subject_id=None,
                    answer_class=None,
                    author=None,
                    submitted_on=None,
                    reviewed_by=None,
                    reviewed_on=None,
                    draft_saves=None,
                    version=made.version,
                )
            )
            found = self.client.get_form_submission(self.project, str(made.key or made.stream_id))
            saved.append(found.row)
            kept.append(found.has_working_draft)

        def done() -> None:
            self.draft = saved[0]
            self._working = kept[0]
            self._baseline = answers
            clock = current_clock()
            at = clock.now().astimezone(clock.tz).strftime("%H:%M")
            self._status(text.draft_saved_text(at, typed=typed))
            if then is not None:
                then()

        return run_command(self, text.SAVE_LABEL, call, done)

    def action_save_draft(self) -> None:
        if self.state is not None and not self._asking:
            self._save()

    def action_cancel(self) -> None:
        """Esc: leave at once when nothing is unsaved, else ask. A second Esc keeps editing."""
        if busy_of(self.app).working:  # a save in flight: leaving now would hide how it ended
            self.say(still_working_text(busy_of(self.app).label))
            return
        if self._confirming:
            self._answer_discard(False)
        elif self._asking:
            self._answer_leave("keep")
        elif text.leave_choice(self.dirty()) == "leave":
            self.dismiss(None)
        else:
            self._ask_leave()

    def _leave(self) -> None:
        self.dismiss(None)

    # --- discarding a returned form's working draft (owner D49) ---------------------------

    def _may_discard(self) -> bool:
        """Only the author (the server's word) of a returned form with a working draft."""
        return (
            self.draft is not None
            and self.draft.state == text.RETURNED
            and self._author
            and self._working
        )

    def _discard_hint(self) -> str:
        return text.DISCARD_HINT if self._may_discard() else ""

    def action_discard_working(self) -> None:
        """Ctrl+T on a returned form of the person's own: ask, then send ``DiscardFormDraft``."""
        if self.state is None or self._asking or not self._may_discard():
            return
        if busy_of(self.app).working:
            self.say(still_working_text(busy_of(self.app).label))
            return
        self._asking = True
        self._confirming = True
        self.query_one("#fr-input", Input).disabled = True
        self.set_focus(None)
        self._status(text.DISCARD_ASK)
        self.query_one("#fr-keys", Static).update(text.DISCARD_KEYS)

    def _answer_discard(self, yes: bool) -> None:
        self._asking = False
        self._confirming = False
        field = self.query_one("#fr-input", Input)
        field.disabled = False
        assert self.state is not None and self.draft is not None
        self.query_one("#fr-keys", Static).update(
            (self.KEY_REVIEW if self.state.phase == "review" else self.KEY_FILL)
            + self._discard_hint()
        )
        if field.display:
            field.focus()
        if not yes:
            self._status("")
            return
        held = self.draft
        cmd = DiscardFormDraft(
            actor=str(getattr(self.app, "actor", "user:dev")),
            source="tui",
            scope=f"project:{self.project}",
            submission_id=held.id,
            expected_version=held.version,
        )
        run_command(
            self,
            text.DISCARD_LABEL,
            lambda: self.client.form_command("DiscardFormDraft", cmd),
            self._leave,
        )

    def _ask_leave(self) -> None:
        self._asking = True
        field = self.query_one("#fr-input", Input)
        field.disabled = True  # the keys go to the screen, not into the line
        self.set_focus(None)
        self._status(text.LEAVE_ASK)
        self.query_one("#fr-keys", Static).update(text.LEAVE_KEYS)

    def _answer_leave(self, choice: str) -> None:
        self._asking = False
        field = self.query_one("#fr-input", Input)
        field.disabled = False
        self._status("")
        if choice == "discard":
            self.dismiss(None)
            return
        assert self.state is not None
        keys = self.query_one("#fr-keys", Static)
        keys.update(
            (self.KEY_REVIEW if self.state.phase == "review" else self.KEY_FILL)
            + self._discard_hint()
        )
        if field.display:
            field.focus()
        if choice == "save":
            self._save(then=self._leave)

    def on_key(self, event: Key) -> None:
        """While the leave question is up: ``s``, ``d``, ``k`` answer it, Esc keeps editing."""
        if not self._asking:
            return
        event.stop()
        event.prevent_default()
        if self._confirming:
            self._answer_discard(event.key.lower() == "y")
            return
        choice = text.leave_answer(event.key)
        if choice is not None:
            self._answer_leave(choice)
