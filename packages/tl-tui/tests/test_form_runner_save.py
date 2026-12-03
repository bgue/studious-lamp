"""The runner's draft save, the leave question and the date shortcuts (P2-UX1-U4), by pilot."""

from __future__ import annotations

import threading
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import httpx2
from textual.pilot import Pilot
from textual.widgets import Input
from tl_core.query.clock import use_clock
from tl_mod_forms.commands import SaveFormDraft, SubmitForm
from tl_testkit.tui.fakes import SCOPE, FakeClient
from tl_testkit.tui.fakes_forms import PROJECT, fld, seed_forms, submission, template
from tl_testkit.tui.helpers import run_pilot, screen_text, settle, static_of
from tl_tui.app import TlApp
from tl_tui.widgets.forms_log import FormRunnerScreen, FormsLogScreen, FormSubmissionScreen

# Monday 2026-11-30, 15:15 UTC = 09:15 in Chicago: "today" and the saved time are the project's.
NOW = datetime(2026, 11, 30, 15, 15, tzinfo=UTC)
ZONE = "America/Chicago"
Step = Callable[[Pilot[Any], TlApp, FakeClient], Awaitable[None]]


def run(steps: Step, *, when: bool = False, now: datetime = NOW) -> FakeClient:
    client = FakeClient()
    seed_forms(client)
    if when:
        row, fields = template(9, "Site visit", [fld("who"), fld("when", "date")])
        client.load_form_templates([*[(r, f) for r, f in client._form_templates], (row, fields)])  # pyright: ignore[reportPrivateUsage]
    app = TlApp(client, scope=SCOPE, actor="user:uma")

    async def go(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        app.action_forms()
        await settle(pilot)
        await pilot.press("2")
        await settle(pilot)
        await steps(pilot, app, client)

    with use_clock(now, tz=ZONE):
        run_pilot(app, go, size=(170, 44))
    return client


async def fill(pilot: Pilot[Any], title_row: int = 0) -> None:
    """Open the runner on the template at ``title_row`` of the templates view."""
    for _ in range(title_row):
        await pilot.press("down")
    await pilot.press("f")
    await settle(pilot)


async def line(pilot: Pilot[Any], typed: str, *, enter: bool = True) -> None:
    for ch in typed:
        await pilot.press("space" if ch == " " else "plus" if ch == "+" else ch)
    if enter:
        await pilot.press("enter")
    await settle(pilot)


def drafts(client: FakeClient) -> list[Any]:
    return [d for d in client._form_submissions[PROJECT] if d.row.state == "Draft"]  # pyright: ignore[reportPrivateUsage]


def test_save_twice_then_send_is_one_submission_and_no_draft_is_left() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        await fill(pilot)
        screen = app.screen
        assert isinstance(screen, FormRunnerScreen)
        before = len(client._form_submissions[PROJECT])  # pyright: ignore[reportPrivateUsage]
        seen["before_drafts"] = len(drafts(client))
        await line(pilot, "Ladders")
        await pilot.press("ctrl+s")
        await settle(pilot)
        seen["first"] = static_of(screen, "#fr-status")
        seen["draft_after_first"] = screen.draft is not None and screen.draft.version
        await line(pilot, "12")
        await pilot.press("ctrl+s")
        await settle(pilot)
        seen["second"] = static_of(screen, "#fr-status")
        seen["draft_after_second"] = screen.draft is not None and screen.draft.version
        await line(pilot, "yes")
        await line(pilot, "1")
        await pilot.press("enter")  # send
        await settle(pilot)
        seen["left"] = isinstance(app.screen, FormsLogScreen)
        held = client._form_submissions[PROJECT]  # pyright: ignore[reportPrivateUsage]
        seen["added"] = len(held) - before
        seen["drafts"] = len(drafts(client)) - seen["before_drafts"]

    client = run(steps)
    assert seen["first"] == "Draft saved 09:15"  # the project's clock, in its zone
    assert seen["second"] == "Draft saved 09:15"  # the second save did not fail on the version
    assert seen["draft_after_first"] == 1 and seen["draft_after_second"] == 2
    assert seen["left"] and seen["added"] == 1 and seen["drafts"] == 0
    kinds = [type(c) for c in client.form_commands]
    assert kinds == [SaveFormDraft, SaveFormDraft, SubmitForm]
    first, second, send = client.form_commands
    assert isinstance(first, SaveFormDraft) and first.draft_id is None and first.template_id
    assert isinstance(second, SaveFormDraft) and second.draft_id and second.expected_version == 1
    assert isinstance(send, SubmitForm) and send.template_id is None
    assert send.draft_id == second.draft_id and send.expected_version == 2
    assert [a["q"] for a in first.answers] == ["topic"]
    assert [a["q"] for a in second.answers] == ["topic", "count"]


def test_ctrl_s_then_resume_shows_the_answers() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        await fill(pilot)
        await line(pilot, "Ladders")
        await line(pilot, "12")
        await pilot.press("ctrl+s")
        await settle(pilot)
        await pilot.press("escape")  # saved: nothing unsaved, leaves at once
        await settle(pilot)
        seen["left"] = isinstance(app.screen, FormsLogScreen)
        saved = drafts(client)[-1].row
        log = app.screen
        assert isinstance(log, FormsLogScreen)
        log._resume_draft(saved)  # pyright: ignore[reportPrivateUsage]
        await settle(pilot)
        screen = app.screen
        assert isinstance(screen, FormRunnerScreen)
        seen["head"] = static_of(screen, "#fr-head")
        seen["first"] = screen.query_one("#fr-input", Input).value
        await pilot.press("enter")  # the saved answer is in the line: Enter keeps it
        await settle(pilot)
        seen["second"] = screen.query_one("#fr-input", Input).value
        seen["clean"] = not screen.dirty()

    run(steps)
    assert seen["left"]
    assert seen["head"].endswith("Question 1 of 4 · Talk")
    assert (seen["first"], seen["second"]) == ("Ladders", "12")
    assert seen["clean"]  # a resumed draft is as saved until something changes


def test_esc_on_a_clean_form_leaves_at_once() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        await fill(pilot)
        await pilot.press("escape")
        await settle(pilot)
        seen["left"] = isinstance(app.screen, FormsLogScreen)

    client = run(steps)
    assert seen["left"] and client.form_commands == []


def test_esc_asks_and_k_keeps_a_second_esc_never_discards() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        await fill(pilot)
        screen = app.screen
        assert isinstance(screen, FormRunnerScreen)
        await line(pilot, "Ladders")
        await pilot.press("escape")
        await settle(pilot)
        seen["ask"] = static_of(screen, "#fr-status")
        seen["keys"] = static_of(screen, "#fr-keys")
        await pilot.press("escape")  # the second Esc: keep editing
        await settle(pilot)
        seen["after_esc"] = app.screen is screen
        seen["status_cleared"] = static_of(screen, "#fr-status")
        await pilot.press("escape")
        await settle(pilot)
        await pilot.press("k")
        await settle(pilot)
        seen["after_k"] = app.screen is screen
        seen["keys_back"] = static_of(screen, "#fr-keys")
        await line(pilot, "9")  # the line takes typing again and the form goes on
        seen["head"] = static_of(screen, "#fr-head")

    client = run(steps)
    assert (
        seen["ask"]
        == "Save draft, discard, or keep editing? (s save draft, d discard, k keep editing)"
    )
    assert seen["keys"] == "s save draft  d discard  k keep editing"
    assert seen["after_esc"] and seen["status_cleared"] == "" and seen["after_k"]
    assert seen["keys_back"] == "Enter answer  Up back  Ctrl+S save draft  Esc leave"
    assert seen["head"].endswith("Question 3 of 4")
    assert client.form_commands == []


def test_d_discards_and_sends_nothing() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        await fill(pilot)
        await line(pilot, "Ladders")
        await pilot.press("escape")
        await settle(pilot)
        await pilot.press("d")
        await settle(pilot)
        seen["left"] = isinstance(app.screen, FormsLogScreen)

    client = run(steps)
    assert seen["left"] and client.form_commands == []


def test_s_saves_then_leaves() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        await fill(pilot)
        await line(pilot, "Ladders")
        await pilot.press("escape")
        await settle(pilot)
        await pilot.press("s")
        await settle(pilot)
        seen["left"] = isinstance(app.screen, FormsLogScreen)
        seen["drafts"] = len(drafts(client))

    client = run(steps)
    assert seen["left"] and seen["drafts"] == 2  # the seeded draft and this one
    (cmd,) = client.form_commands
    assert isinstance(cmd, SaveFormDraft) and [a["q"] for a in cmd.answers] == ["topic"]


def test_text_typed_and_not_entered_makes_the_form_dirty() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        await fill(pilot)
        screen = app.screen
        assert isinstance(screen, FormRunnerScreen)
        await line(pilot, "Lad", enter=False)
        seen["dirty"] = screen.dirty()
        await pilot.press("escape")
        await settle(pilot)
        seen["asked"] = static_of(screen, "#fr-status").startswith("Save draft, discard")
        await pilot.press("k")
        await settle(pilot)
        await pilot.press("backspace", "backspace", "backspace")
        seen["clean"] = not screen.dirty()

    run(steps)
    assert seen == {"dirty": True, "asked": True, "clean": True}


def test_a_failed_save_stays_on_the_form_and_says_why() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        await fill(pilot)
        screen = app.screen
        assert isinstance(screen, FormRunnerScreen)
        await line(pilot, "Ladders")
        await pilot.press("ctrl+s")
        await settle(pilot)
        held = client._form_submissions[PROJECT]  # pyright: ignore[reportPrivateUsage]
        other = held[-1]  # someone else saved it meanwhile: the version moved on
        held[-1] = replace(other, row=replace(other.row, version=7))
        await pilot.press("ctrl+s")
        await settle(pilot)
        seen["status"] = static_of(screen, "#fr-status")
        seen["stays"] = app.screen is screen

    run(steps)
    assert seen["status"].startswith("! Could not save draft: ") and seen["stays"]


def test_date_shortcuts_echo_while_typed_and_parse_on_enter() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        await fill(pilot, 2)  # the third published template: Site visit
        screen = app.screen
        assert isinstance(screen, FormRunnerScreen)
        await line(pilot, "Ana")
        await line(pilot, "fri", enter=False)
        seen["echo"] = static_of(screen, "#fr-status")
        await pilot.press("backspace", "backspace", "backspace")
        await line(pilot, "mon", enter=False)
        seen["monday"] = static_of(screen, "#fr-status")
        await pilot.press("backspace", "backspace", "backspace")
        await line(pilot, "x", enter=False)
        seen["plain"] = static_of(screen, "#fr-status")
        await pilot.press("backspace")
        await line(pilot, "+2")
        seen["review"] = screen_text(app)
        await pilot.press("enter")
        await settle(pilot)

    client = run(steps, when=True)
    assert seen["echo"] == "fri -> 2026-12-04 (Fri)"
    assert seen["monday"] == "mon -> 2026-12-07 (Mon)"  # typed on a Monday: next week
    assert seen["plain"] == ""
    assert "2026-12-02" in seen["review"]
    (cmd,) = client.form_commands
    assert isinstance(cmd, SubmitForm)
    assert {a["q"]: a["value"] for a in cmd.answers} == {"who": "Ana", "when": "2026-12-02"}


def test_today_is_the_project_day_not_the_utc_day() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        await fill(pilot, 2)
        screen = app.screen
        assert isinstance(screen, FormRunnerScreen)
        await line(pilot, "Ana")
        await line(pilot, "t", enter=False)
        seen["t"] = static_of(screen, "#fr-status")
        await pilot.press("backspace")
        await line(pilot, "y", enter=False)
        seen["y"] = static_of(screen, "#fr-status")

    run(steps, when=True, now=datetime(2026, 12, 1, 3, 30, tzinfo=UTC))  # Nov 30 in Chicago
    assert seen["t"] == "t -> 2026-11-30 (Mon)"
    assert seen["y"] == "y -> 2026-11-29 (Sun)"


SENT = [
    {"q": "topic", "value": "Sent"},
    {"q": "count", "value": 5},
    {"q": "ppe", "value": "yes"},
]


def add_returned(client: FakeClient, author: str, n: int = 7) -> Any:
    talk = client._form_templates[0][0]  # pyright: ignore[reportPrivateUsage]
    sub = submission(n, talk, "Returned", author, SENT)
    sub = replace(sub, review_note="Fix the count")
    client._form_submissions[PROJECT].append(sub)  # pyright: ignore[reportPrivateUsage]
    return sub.row


def test_the_author_resumes_a_returned_forms_working_draft_and_resends() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        row = add_returned(client, "user:uma")
        await pilot.press("1")
        await settle(pilot)
        log = app.screen
        assert isinstance(log, FormsLogScreen)
        log.open_row(row)
        await settle(pilot)
        screen = app.screen
        assert isinstance(screen, FormRunnerScreen)
        seen["note"] = static_of(screen, "#fr-status")
        seen["sent_in_line"] = screen.query_one("#fr-input", Input).value
        await line(pilot, "Fixed")
        await pilot.press("ctrl+s")
        await settle(pilot)
        client.form_viewer = "user:rob"  # a non-author reads the sent answers, never the draft
        # fake only: the fake's viewer switch stands in for the server, which decides what a
        # non-author reads (tests/confidentiality/test_forms_working_draft.py proves that)
        seen["stranger"] = client.get_form_submission(PROJECT, "P123-FRM-0007").answers
        client.form_viewer = "user:uma"
        seen["author"] = client.get_form_submission(PROJECT, "P123-FRM-0007").answers
        seen["state"] = client.get_form_submission(PROJECT, "P123-FRM-0007").row.state
        await line(pilot, "7")
        await line(pilot, "yes")
        await line(pilot, "")
        await pilot.press("enter")  # send
        await settle(pilot)
        seen["left"] = isinstance(app.screen, FormsLogScreen)
        done = client.get_form_submission(PROJECT, "P123-FRM-0007")
        seen["after"] = (done.row.state, done.answers)

    client = run(steps)
    assert seen["note"] == "Returned: Fix the count"
    assert seen["sent_in_line"] == "Sent"
    assert seen["stranger"] == SENT
    assert seen["author"][0] == {"q": "topic", "value": "Fixed"}
    assert seen["state"] == "Returned"  # a save never changes the form's state
    assert seen["left"] and seen["after"][0] == "Submitted"
    assert seen["after"][1][0] == {"q": "topic", "value": "Fixed"}
    save, send = client.form_commands
    assert isinstance(save, SaveFormDraft) and save.draft_id == "SUB-7" and save.template_id is None
    assert isinstance(send, SubmitForm) and send.draft_id == "SUB-7"
    assert send.expected_version == 2


def test_another_persons_returned_form_opens_read_only() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        row = add_returned(client, "user:rob")
        await pilot.press("1")
        await settle(pilot)
        log = app.screen
        assert isinstance(log, FormsLogScreen)
        log.open_row(row)
        await settle(pilot)
        seen["screen"] = type(app.screen)

    client = run(steps)
    assert seen["screen"] is FormSubmissionScreen and client.form_commands == []


def test_plus_past_the_limit_is_refused_in_words() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        await fill(pilot, 2)
        screen = app.screen
        assert isinstance(screen, FormRunnerScreen)
        await line(pilot, "Ana")
        await line(pilot, "+4000", enter=False)
        seen["echo"] = static_of(screen, "#fr-status")
        await pilot.press("enter")
        await settle(pilot)
        seen["refused"] = static_of(screen, "#fr-status")
        seen["head"] = static_of(screen, "#fr-head")

    run(steps, when=True)
    assert seen["echo"] == "+N takes up to 3650 days"
    assert seen["refused"] == "! +N takes up to 3650 days"
    assert seen["head"].endswith("Question 2 of 2")


def test_esc_while_a_save_is_in_flight_waits_like_send() -> None:
    seen: dict[str, Any] = {}
    release = threading.Event()

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        screen_client = client
        real = screen_client.form_command

        def slow(name: str, cmd: Any) -> Any:
            release.wait(5)
            return real(name, cmd)

        screen_client.form_command = slow  # type: ignore[method-assign]
        await fill(pilot)
        screen = app.screen
        assert isinstance(screen, FormRunnerScreen)
        await line(pilot, "Ladders")
        await pilot.press("ctrl+s")
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()
        seen["still"] = app.screen is screen
        seen["status"] = static_of(screen, "#fr-status")
        release.set()
        await settle(pilot)
        seen["saved"] = static_of(screen, "#fr-status")

    run(steps)
    assert seen["still"] and seen["status"] == "Still working: Save draft..."
    assert seen["saved"] == "Draft saved 09:15"


def test_a_failed_read_back_keeps_the_draft_so_the_next_save_is_not_a_second_one() -> None:
    from tl_api.client.base import ApiUnavailableError

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        await fill(pilot)
        screen = app.screen
        assert isinstance(screen, FormRunnerScreen)
        real = client.get_form_submission
        broken = {"on": True}

        def flaky(project: str, key: str) -> Any:
            if broken["on"]:
                broken["on"] = False
                raise ApiUnavailableError(httpx2.ConnectError("read-back lost"))
            return real(project, key)

        client.get_form_submission = flaky  # type: ignore[method-assign]
        await line(pilot, "Ladders")
        await pilot.press("ctrl+s")  # the write commits, the read-back fails
        await settle(pilot)
        assert screen.draft is not None and screen.draft.version == 1
        await pilot.press("ctrl+s")
        await settle(pilot)

    client = run(steps)
    first, second = client.form_commands
    assert isinstance(first, SaveFormDraft) and first.draft_id is None
    assert isinstance(second, SaveFormDraft) and second.template_id is None
    assert second.draft_id and second.expected_version == 1
