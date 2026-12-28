"""An offer that shows lines and carries inputs, in the terminal (P2-QUAL-K6): the register's
panel and page on a real ledger, and a record page on the fake client. The offer is the real one
with ``shows`` and ``carries`` added; the command that would be sent is recorded."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from textual.pilot import Pilot
from textual.widgets import Static
from tl_adapters.db import DbTarget, create_schema
from tl_api.backend import open_backend
from tl_core.actions import RecordActions
from tl_testkit.scaffold.scaffold_world import SCOPE, World
from tl_testkit.tui.fakes import FakeClient
from tl_testkit.tui.fakes_punch import seed_punch
from tl_testkit.tui.helpers import run_pilot, screen_text, settle
from tl_tui.app import TlApp
from tl_tui.embedded import EmbeddedClient
from tl_tui.widgets.action_form import ActionFormScreen
from tl_tui.widgets.punch_log import PunchScreen
from tl_tui.widgets.register_form import RegisterFormScreen
from tl_tui.widgets.scaffold_register import ScaffoldLogScreen, ScaffoldScreen

PROJECT = "P123"
WHO = "sue"
LINES = ["<b>Signed</b> [by] Uma", "long " * 59 + "end.", *(f"Line {n}" for n in range(3, 21))]


@dataclass
class Offering:
    """A client whose offers of a command in ``extra`` also have those fields."""

    client: Any
    extra: dict[str, dict[str, Any]] = field(default_factory=dict[str, dict[str, Any]])
    sent: list[Any] = field(default_factory=list[Any])

    def patch(self, monkeypatch: pytest.MonkeyPatch, door: str) -> None:
        real = self.client.allowed_actions

        def offers(record_id: str) -> RecordActions:
            found = real(record_id)
            changed = [o.model_copy(update=self.extra.get(o.command, {})) for o in found.actions]
            return found.model_copy(update={"actions": changed})

        def send(name: str, cmd: Any) -> None:
            self.sent.append(cmd)

        monkeypatch.setattr(self.client, "allowed_actions", offers)
        monkeypatch.setattr(self.client, door, send)


@dataclass
class Ledger:
    world: World
    offering: Offering
    record: str

    def app(self) -> TlApp:
        return TlApp(self.offering.client, scope=SCOPE, actor=f"user:{WHO}")


@pytest.fixture
def ledger(
    new_db: Callable[[], DbTarget], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[Ledger]:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    db = new_db()
    create_schema(db)
    factory = open_backend(db)
    world = World(db)
    world.people()
    record = world.register()
    offering = Offering(EmbeddedClient(factory, actor=f"user:{WHO}"))
    offering.patch(monkeypatch, "kit_command")
    try:
        yield Ledger(world, offering, record)
    finally:
        factory.close()


def inspect(ledger: Ledger) -> None:
    """Bring the scaffold to Inspected, where a release asks nothing."""
    ledger.world.advance_as(ledger.record, "Erecting", "uma")
    ledger.world.call(WHO, "TagScaffoldGreen", scaffold=ledger.record)


Steps = Callable[[Pilot[Any], TlApp], Awaitable[None]]


def run(app: TlApp, steps: Steps, size: tuple[int, int] = (160, 44)) -> None:
    async def go(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        await steps(pilot, app)

    run_pilot(app, go, size=size)


async def press(pilot: Pilot[Any], *keys: str) -> None:
    for key in keys:
        await pilot.press(key)
        await settle(pilot)
        await settle(pilot)


async def open_register(pilot: Pilot[Any], app: TlApp, *, page: bool) -> None:
    app.push_screen(ScaffoldLogScreen(app.client, PROJECT))
    await settle(pilot)
    if page:
        await press(pilot, "enter")
        assert isinstance(app.screen, ScaffoldScreen)


def shown_lines(app: TlApp) -> list[str]:
    return str(app.screen.query_one("#form-shows Static", Static).render()).split("\n")


def status(app: TlApp) -> str:
    return screen_text(app).splitlines()[-1].strip()


@pytest.mark.parametrize("page", [False, True], ids=["panel", "page"])
def test_the_dialog_shows_the_lines_and_sends_the_value_it_was_drawn_with(
    ledger: Ledger, page: bool
) -> None:
    ledger.world.advance_as(ledger.record, "Erecting", "uma")
    extra = ledger.offering.extra
    extra["InspectScaffold"] = {"shows": LINES, "carries": {"note": "seen 4"}}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        await open_register(pilot, app, page=page)
        await press(pilot, "r")
        assert isinstance(app.screen, RegisterFormScreen)
        assert shown_lines(app) == LINES
        assert "<b>Signed</b> [by] Uma" in screen_text(app)
        assert not app.screen.query("#field-note") and app.screen.query("#field-result")
        extra["InspectScaffold"] = {"shows": ["Newer"], "carries": {"note": "seen 5"}}
        await press(pilot, "right", "enter")

    run(ledger.app(), steps)
    assert [c.note for c in ledger.offering.sent] == ["seen 4"]


def test_a_page_read_again_shows_the_new_lines_before_it_sends_the_new_value(
    ledger: Ledger,
) -> None:
    ledger.world.advance_as(ledger.record, "Erecting", "uma")
    extra = ledger.offering.extra
    extra["InspectScaffold"] = {"shows": ["Older"], "carries": {"note": "seen 4"}}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        await open_register(pilot, app, page=True)
        extra["InspectScaffold"] = {"shows": ["Newer"], "carries": {"note": "seen 5"}}
        await press(pilot, "f5", "r")
        assert shown_lines(app) == ["Newer"]
        await press(pilot, "right", "enter")

    run(ledger.app(), steps)
    assert [c.note for c in ledger.offering.sent] == ["seen 5"]


@pytest.mark.parametrize("page", [False, True], ids=["panel", "page"])
@pytest.mark.parametrize(
    "extra", [{"shows": LINES}, {"carries": {"note": "kept"}}], ids=["shows", "carries"]
)
def test_an_action_with_nothing_to_ask_still_opens_its_dialog(
    ledger: Ledger, page: bool, extra: dict[str, Any]
) -> None:
    """A release asks nothing, and a design asks only the note."""
    command, key = ("ReleaseScaffold", "e") if "shows" in extra else ("DesignScaffold", "d")
    if command == "ReleaseScaffold":
        inspect(ledger)
    ledger.offering.extra[command] = extra

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        await open_register(pilot, app, page=page)
        await press(pilot, key)
        assert isinstance(app.screen, RegisterFormScreen)
        assert not app.screen.query("#field-note") and not ledger.offering.sent
        await press(pilot, "enter")

    run(ledger.app(), steps)
    assert [type(c).__name__ for c in ledger.offering.sent] == [command]


@pytest.mark.parametrize("page", [False, True], ids=["panel", "page"])
def test_a_carried_name_that_is_no_input_opens_nothing_and_sends_nothing(
    ledger: Ledger, page: bool
) -> None:
    ledger.offering.extra["DesignScaffold"] = {"carries": {"no_such": "1"}}
    seen: dict[str, str] = {}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        await open_register(pilot, app, page=page)
        await press(pilot, "d")
        assert not isinstance(app.screen, ActionFormScreen)
        seen["status"] = status(app)

    run(ledger.app(), steps)
    assert seen["status"].startswith("!") and "no_such" in seen["status"]
    assert not ledger.offering.sent


def test_twenty_long_lines_fit_a_small_terminal_and_scroll(ledger: Ledger) -> None:
    inspect(ledger)
    ledger.offering.extra["ReleaseScaffold"] = {"shows": LINES}
    seen: dict[str, str] = {}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        await open_register(pilot, app, page=False)
        await press(pilot, "e")
        seen["top"] = screen_text(app)
        await press(pilot, "end")
        seen["end"] = screen_text(app)

    run(ledger.app(), steps, size=(80, 24))
    assert "Signed" in seen["top"] and "Line 20" not in seen["top"]
    assert "Line 20" in seen["end"] and "Esc" in seen["end"]


@pytest.mark.parametrize("carried", [True, False], ids=["carried", "stray"])
def test_a_record_page_shows_and_carries_too(
    monkeypatch: pytest.MonkeyPatch, carried: bool
) -> None:
    client = FakeClient()
    seed_punch(client)
    offering = Offering(client)
    offering.patch(monkeypatch, "quality_command")
    name = "reason" if carried else "no_such"
    offering.extra["ReopenPunchItem"] = {"shows": ["Read <me>"], "carries": {name: "as shown"}}
    seen: dict[str, str] = {}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        app.push_screen(PunchScreen(app.client, PROJECT, "P123-PUN-0004"))
        await settle(pilot)
        await press(pilot, "o")
        seen["screen"] = screen_text(app)
        if carried:
            assert shown_lines(app) == ["Read <me>"] and not app.screen.query("#field-reason")
            offering.extra["ReopenPunchItem"] = {"carries": {name: "newer"}}
            await press(pilot, "enter")

    run(TlApp(client, scope=SCOPE, actor="user:kim"), steps)
    if carried:
        assert [c.reason for c in offering.sent] == ["as shown"]
    else:
        assert not offering.sent and "no_such" in seen["screen"]
