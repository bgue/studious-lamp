"""V3-FD: the runner offers a returned form's working draft to its author alone, and a discard
that asks first. Who the author is comes from the server's ``is_author``, never from
``app.actor`` (a fake whose viewer and ``app.actor`` disagree proves it)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from test_form_runner_save import SENT, add_returned, line
from textual.pilot import Pilot
from textual.widgets import Input
from tl_mod_forms.commands import DiscardFormDraft, SaveFormDraft
from tl_testkit.tui.fakes import SCOPE, FakeClient
from tl_testkit.tui.fakes_forms import PROJECT, seed_forms
from tl_testkit.tui.helpers import run_pilot, settle, static_of
from tl_tui.app import TlApp
from tl_tui.widgets.forms_log import FormRunnerScreen, FormsLogScreen, FormSubmissionScreen

Step = Callable[[Pilot[Any], TlApp, FakeClient], Awaitable[None]]
KEY = "P123-FRM-0007"


def run(steps: Step, *, actor: str = "user:uma", viewer: str = "user:uma") -> FakeClient:
    client = FakeClient()
    seed_forms(client)
    client.form_viewer = viewer  # who the server reads as; app.actor is display-only
    app = TlApp(client, scope=SCOPE, actor=actor)

    async def go(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        app.action_forms()
        await settle(pilot)
        await pilot.press("1")
        await settle(pilot)
        await steps(pilot, app, client)

    run_pilot(app, go, size=(170, 44))
    return client


async def open_returned(app: TlApp, pilot: Pilot[Any], client: FakeClient, author: str) -> Any:
    row = add_returned(client, author)
    log = app.screen
    assert isinstance(log, FormsLogScreen)
    log.open_row(row)
    await settle(pilot)
    return app.screen


def read(client: FakeClient) -> Any:
    return client.get_form_submission(PROJECT, KEY)


def test_the_author_discards_after_the_question_and_the_sent_answers_stay() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        screen = await open_returned(app, pilot, client, "user:uma")
        assert isinstance(screen, FormRunnerScreen)
        await line(pilot, "Fixed")
        await pilot.press("ctrl+s")
        await settle(pilot)
        seen["working"] = read(client).answers[0]
        await pilot.press("ctrl+t")
        await settle(pilot)
        seen["ask"] = static_of(screen, "#fr-status")
        seen["sent_before_yes"] = len(
            [c for c in client.form_commands if isinstance(c, DiscardFormDraft)]
        )
        await pilot.press("n")
        await settle(pilot)
        seen["after_n"] = len([c for c in client.form_commands if isinstance(c, DiscardFormDraft)])
        seen["still_runner"] = isinstance(app.screen, FormRunnerScreen)
        await pilot.press("ctrl+t")
        await settle(pilot)
        await pilot.press("y")
        await settle(pilot)
        seen["left"] = isinstance(app.screen, FormsLogScreen)
        seen["answers"] = read(client).answers
        seen["state"] = read(client).row.state

    client = run(steps)
    assert seen["working"] == {"q": "topic", "value": "Fixed"}
    assert seen["ask"].startswith("Discard your working draft") and "sent answers" in seen["ask"]
    assert seen["sent_before_yes"] == 0 and seen["after_n"] == 0 and seen["still_runner"]
    assert seen["left"] and seen["answers"] == SENT and seen["state"] == "Returned"
    sent = [c for c in client.form_commands if isinstance(c, DiscardFormDraft)]
    assert len(sent) == 1 and sent[0].submission_id == "SUB-7" and sent[0].scope == "project:P123"
    assert [type(c) for c in client.form_commands] == [SaveFormDraft, DiscardFormDraft]


def test_a_non_author_is_offered_neither_resume_nor_discard_though_app_actor_says_author() -> None:
    """The fake's server reads as rob; ``app.actor`` lies and says uma, the row's author."""
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        seen["screen"] = type(await open_returned(app, pilot, client, "user:uma"))
        await pilot.press("ctrl+t")
        await settle(pilot)
        seen["still"] = type(app.screen)

    client = run(steps, actor="user:uma", viewer="user:rob")
    assert seen["screen"] is FormSubmissionScreen and seen["still"] is FormSubmissionScreen
    assert client.form_commands == []


def test_the_author_is_offered_resume_though_app_actor_is_someone_else() -> None:
    """A bare-token launch: ``app.actor`` is display-only and reads ``user:dev``."""
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        screen = await open_returned(app, pilot, client, "user:uma")
        seen["screen"] = type(screen)
        assert isinstance(screen, FormRunnerScreen)
        seen["author"] = screen._author  # pyright: ignore[reportPrivateUsage]

    run(steps, actor="user:dev", viewer="user:uma")
    assert seen["screen"] is FormRunnerScreen and seen["author"] is True


def test_the_key_does_nothing_on_a_form_that_is_not_returned() -> None:
    """A draft of the person's own is left with Esc and ``d``; ctrl+t is not offered there."""
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        log = app.screen
        assert isinstance(log, FormsLogScreen)
        draft = next(r for r in log.rows if r.state == "Draft")
        log.open_row(draft)
        await settle(pilot)
        assert isinstance(app.screen, FormRunnerScreen)
        await pilot.press("ctrl+t")
        await settle(pilot)
        seen["asking"] = app.screen._asking  # pyright: ignore[reportPrivateUsage,reportAttributeAccessIssue]
        seen["line"] = app.screen.query_one("#fr-input", Input).disabled

    client = run(steps)
    assert seen["asking"] is False and seen["line"] is False
    assert client.form_commands == []


def test_a_returned_form_with_no_working_draft_is_not_offered_the_key() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        screen = await open_returned(app, pilot, client, "user:uma")
        assert isinstance(screen, FormRunnerScreen)
        seen["hint"] = "Ctrl+T" in static_of(screen, "#fr-keys")
        await pilot.press("ctrl+t")
        await settle(pilot)
        seen["asking"] = screen._asking  # pyright: ignore[reportPrivateUsage]

    client = run(steps)
    assert seen["hint"] is False and seen["asking"] is False and client.form_commands == []


def test_the_hint_shows_with_a_working_draft_and_survives_esc_then_k() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp, client: FakeClient) -> None:
        screen = await open_returned(app, pilot, client, "user:uma")
        assert isinstance(screen, FormRunnerScreen)
        await line(pilot, "Fixed")
        await pilot.press("ctrl+s")
        await settle(pilot)
        await pilot.press("ctrl+t")  # now offered: a working draft was saved
        await settle(pilot)
        await pilot.press("n")
        await settle(pilot)
        seen["after_n"] = "Ctrl+T" in static_of(screen, "#fr-keys")
        await line(pilot, "x", enter=False)
        await pilot.press("escape")
        await settle(pilot)
        await pilot.press("k")
        await settle(pilot)
        seen["after_k"] = "Ctrl+T" in static_of(screen, "#fr-keys")

    run(steps)
    assert seen["after_n"] and seen["after_k"]
