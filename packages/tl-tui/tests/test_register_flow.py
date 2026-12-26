"""The register screens on a real ledger, embedded and over HTTP, by keys only (P2-KIT-S9).

Scaffold is the register: from an approved request to In Use, a refusal, a stale version, the
picker and its hidden record, the empty and failed-read lines. The ledger is built with the
commands of ``scaffold_world``; the one hidden request is made by pointing it at a restricted
record (the one projection write, as ``test_client_registers`` makes it).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from textual.pilot import Pilot
from textual.widgets import DataTable, Input, OptionList
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_api.app import create_app
from tl_api.backend import open_backend
from tl_api.client import ApiClient
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_core.auth import sessions
from tl_core.services.errors import ServiceError
from tl_testkit.scaffold.scaffold_world import PASSWORD, SCOPE, World
from tl_testkit.subjects import fill_subjects
from tl_testkit.tui.helpers import run_pilot, screen_text, settle
from tl_tui.app import TlApp
from tl_tui.client import ClientInterface
from tl_tui.embedded import EmbeddedClient
from tl_tui.widgets.register_form import RecordPicker, RegisterFormScreen, RequiredChoice
from tl_tui.widgets.scaffold_register import ScaffoldLogScreen, ScaffoldScreen

PROJECT = "P123"
WHO = "sue"  # holds every scaffold word


@dataclass
class Ledger:
    db: DbTarget
    world: World
    client: ClientInterface
    mode: str

    def app(self) -> TlApp:
        return TlApp(self.client, scope=SCOPE, actor=f"user:{WHO}", mode=self.mode)


@pytest.fixture(params=["embedded", "remote"])
def ledger(
    request: pytest.FixtureRequest,
    tmp_path: Path,
    new_db: Callable[[], DbTarget],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Ledger]:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    db = new_db()
    create_schema(db)
    factory = open_backend(db)
    world = World(db)
    world.people()
    http: TestClient | None = None
    client: Any
    if request.param == "embedded":
        client = EmbeddedClient(factory, actor=f"user:{WHO}")
    else:
        tokens_path = tmp_path / "tokens.json"
        token = sessions.sign_in(factory, username=WHO, password=PASSWORD)[1]
        app = create_app(
            factory,
            settings=ApiSettings(db_path=db, tokens_path=tokens_path),
            tokens=TokenStore(tokens_path),
        )
        http = TestClient(app, raise_server_exceptions=False)
        client = ApiClient("http://testserver", token, http=http)
    try:
        yield Ledger(db, world, client, str(request.param))
    finally:
        if http is not None:
            http.close()
        factory.close()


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
        await settle(pilot)  # a command's worker starts the reload's: wait for that one too


async def typed(pilot: Pilot[Any], words: str) -> None:
    await press(pilot, *("space" if c == " " else c for c in words))


async def open_from_palette(pilot: Pilot[Any]) -> None:
    await press(pilot, "ctrl+p")
    await typed(pilot, "scaffold register")
    await press(pilot, "enter")


def status(app: TlApp) -> str:
    return screen_text(app).splitlines()[-1].strip()


def picker(app: TlApp) -> RecordPicker:
    return app.screen.query_one(RecordPicker)


def labels_offered(app: TlApp) -> list[str]:
    shown = picker(app).query_one(OptionList)
    return [str(shown.get_option_at_index(i).prompt) for i in range(shown.option_count)]


# --- the whole road --------------------------------------------------------------------------


def test_from_an_approved_request_to_in_use_by_keys_only(ledger: Ledger) -> None:
    request = ledger.world.request()
    seen: dict[str, str] = {}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        await open_from_palette(pilot)
        assert isinstance(app.screen, ScaffoldLogScreen)
        seen["empty"] = screen_text(app)
        await press(pilot, "n")
        assert isinstance(app.screen, RegisterFormScreen)
        await press(pilot, "down", "tab")
        await typed(pilot, "Tower")
        await press(pilot, "tab")
        await typed(pilot, "Unit 9")
        await press(pilot, "enter")
        seen["made"] = screen_text(app)
        await press(pilot, "d", "enter")  # design: an optional note
        await press(pilot, "a", "enter")  # erect
        await press(pilot, "g")  # tag green: a question and two optional lines
        seen["question"] = screen_text(app)
        await press(pilot, "enter")
        await press(pilot, "e")  # release: nothing to ask
        await press(pilot, "down")  # any key lets go of the Done line
        seen["in_use"] = screen_text(app)

    run(ledger.app(), steps)
    assert "No scaffolds yet. Press n to add one." in seen["empty"]
    assert "Designed" not in seen["made"] and "Tower" in seen["made"]
    assert "Tag this scaffold green, safe to use?" in seen["question"]
    assert "In Use" in seen["in_use"] and "1 scaffold: 1 In Use" in seen["in_use"]
    made = ledger.world.scalar("SELECT id FROM cur_scaffold_scaffold")
    assert ledger.world.state(made) == "In Use"
    assert ledger.world.row(made)["request_id"] == request  # the picked record's id was sent


def test_the_page_offers_the_same_actions_and_reads_again(ledger: Ledger) -> None:
    made = ledger.world.register()
    seen: dict[str, str] = {}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        app.push_screen(ScaffoldLogScreen(app.client, PROJECT))
        await settle(pilot)
        await press(pilot, "enter")
        assert isinstance(app.screen, ScaffoldScreen)
        seen["bar"] = screen_text(app)
        await press(pilot, "d", "enter")
        seen["after"] = screen_text(app)
        await press(pilot, "escape")
        seen["log"] = screen_text(app)

    run(ledger.app(), steps)
    assert "Design the scaffold" in seen["bar"]
    assert ledger.world.state(made) == "Designed"
    assert " a " in seen["after"] and "Design the scaffold   " not in seen["after"]
    assert "1 scaffold: 1 Designed" in seen["log"]


# --- refusals --------------------------------------------------------------------------------


def test_a_stale_version_is_refused_on_the_status_line(ledger: Ledger) -> None:
    made = ledger.world.register()
    ledger.world.advance_as(made, "Erecting", "uma")
    ledger.world.call(WHO, "TagScaffoldGreen", scaffold=made)
    ledger.world.call("uma", "ReleaseScaffold", scaffold=made)
    seen: dict[str, str] = {}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        app.push_screen(ScaffoldLogScreen(app.client, PROJECT))
        await settle(pilot)
        # someone else, meanwhile: the state stays, the version moves on
        ledger.world.call(
            "uma", "InspectScaffold", scaffold=made, result="conditional", note="Loose"
        )
        await press(pilot, "m")
        await typed(pilot, "wider")
        await press(pilot, "enter")
        seen["status"] = status(app)
        await press(pilot, "f5", "m")
        await typed(pilot, "wider")
        await press(pilot, "enter")

    run(ledger.app(), steps)
    assert seen["status"].startswith("!") and "record changed" in seen["status"]
    assert ledger.world.event_types(made).count("Scaffold.Modified") == 1
    assert ledger.world.state(made) == "Modify"  # after F5 the version shown is the new one


def test_a_refusal_of_the_server_is_a_status_line(ledger: Ledger) -> None:
    made = ledger.world.register()
    seen: dict[str, str] = {}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        app.push_screen(ScaffoldLogScreen(app.client, PROJECT))
        await settle(pilot)
        ledger.world.call(WHO, "DesignScaffold", scaffold=made)  # no longer allowed
        await press(pilot, "d", "enter")
        seen["status"] = status(app)

    run(ledger.app(), steps)
    assert seen["status"].startswith("! Could not design the scaffold")
    assert ledger.world.event_types(made).count("Scaffold.Designed") == 1


def test_a_required_choice_starts_empty_and_holds_the_form(ledger: Ledger) -> None:
    made = ledger.world.register()
    ledger.world.advance_as(made, "Erecting", "uma")
    seen: dict[str, str] = {}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        app.push_screen(ScaffoldLogScreen(app.client, PROJECT))
        await settle(pilot)
        await press(pilot, "r")  # inspect
        assert app.screen.query_one(RequiredChoice).value == ""
        await press(pilot, "enter")
        seen["held"] = screen_text(app)
        assert isinstance(app.screen, RegisterFormScreen)
        await press(pilot, "right", "right", "right")  # the form went to the missing field
        assert app.screen.query_one(RequiredChoice).value == "conditional"
        await press(pilot, "enter")
        seen["done"] = screen_text(app)

    run(ledger.app(), steps)
    assert "Result is required." in seen["held"]
    results = ledger.world.rows("SELECT result FROM cur_scaffold_scaffold_inspection")
    assert [r["result"] for r in results] == ["conditional"]


def test_a_bad_answer_and_a_server_refusal_are_status_lines(
    ledger: Ledger, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = ledger.world.register()
    ledger.world.advance_as(made, "Erecting", "uma")
    seen: dict[str, str] = {}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        app.push_screen(ScaffoldLogScreen(app.client, PROJECT))
        await settle(pilot)
        await press(pilot, "g", "tab")  # the "at" line
        await typed(pilot, "soon")
        await press(pilot, "enter")
        seen["bad"] = status(app)

        def refuse(*args: Any, **kwargs: Any) -> None:
            raise ServiceError("the register is closed")

        monkeypatch.setattr(app.client, "kit_command", refuse)
        await press(pilot, "g", "enter")
        seen["refused"] = status(app)

    run(ledger.app(), steps)
    assert seen["bad"].startswith("! Inspected at") and "soon" not in seen["bad"]
    assert "the register is closed" in seen["refused"]
    assert ledger.world.state(made) == "Erecting"


# --- the picker ------------------------------------------------------------------------------


def test_the_picker_filters_by_typing_and_never_offers_a_hidden_record(ledger: Ledger) -> None:
    world = ledger.world
    secret = world.hidden_record()
    spare = world.request(body={"subject": "Hidden request"})
    world.request(body={"subject": "Open request"})
    world.request(body={"subject": "Pipe bridge"})
    with open_uow(ledger.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_requisitions_scaffold_request SET for_record_id = :s WHERE id = :i"),
            {"s": secret, "i": spare},
        )
        fill_subjects(uow.conn(), [spare])
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        app.push_screen(ScaffoldLogScreen(app.client, PROJECT))
        await settle(pilot)
        await press(pilot, "n")
        seen["all"] = labels_offered(app)
        seen["picked_first"] = picker(app).value
        await typed(pilot, "pipe")
        seen["narrowed"] = labels_offered(app)
        picker(app).query_one(Input).value = ""
        await settle(pilot)
        await typed(pilot, "hidden")
        seen["hidden"] = (labels_offered(app), screen_text(app))
        await press(pilot, "down", "enter")
        seen["held"] = screen_text(app)

    run(ledger.app(), steps)
    assert len(seen["all"]) == 2 and not any("Hidden" in label for label in seen["all"])
    assert seen["picked_first"] == ""
    assert len(seen["narrowed"]) == 1 and "Pipe bridge" in seen["narrowed"][0]
    assert seen["hidden"][0] == [] and "No record matches." in seen["hidden"][1]
    assert "Scaffold request is required." in seen["held"]


# --- empty, filtered and failed --------------------------------------------------------------


def test_the_empty_filtered_and_failed_lines(
    ledger: Ledger, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, str] = {}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        app.push_screen(ScaffoldLogScreen(app.client, PROJECT))
        await settle(pilot)
        await press(pilot, "o")
        seen["filtered"] = screen_text(app)

        def refuse(*args: Any, **kwargs: Any) -> None:
            raise ServiceError("the read is down")

        monkeypatch.setattr(app.client, "list_register", refuse)
        await press(pilot, "f5")
        seen["failed"] = screen_text(app)

    run(ledger.app(), steps)
    assert "Nothing matches overdue. o changes it." in seen["filtered"]
    assert "Could not read scaffolds. F5 retries." in seen["failed"]
    assert "! the read is down" in seen["failed"]


# --- what survives a reload ------------------------------------------------------------------


def test_cursor_filter_and_list_survive_an_action(ledger: Ledger) -> None:
    first = ledger.world.register()
    second = ledger.world.register()
    for made in (first, second):
        ledger.world.advance_as(made, "Erecting", "uma")
        ledger.world.call(WHO, "TagScaffoldGreen", scaffold=made)
    with open_uow(ledger.db) as uow:  # make both due: the due day of a new tag is a week on
        uow.conn().execute(text("UPDATE cur_scaffold_scaffold SET next_due_on = '2026-01-01'"))
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        screen = ScaffoldLogScreen(app.client, PROJECT)
        app.push_screen(screen)
        await settle(pilot)
        await press(pilot, "v", "t", "down")  # the due list, tag green, the second row
        seen["chips"] = screen.chips()
        before = screen.current()
        assert before is not None
        await press(pilot, "e")  # release it
        after = screen.current()
        assert after is not None
        seen["rows"] = (before["id"], after["id"], after["state"])
        seen["kept"] = (screen.list_name, dict(screen.filters))

    run(ledger.app(), steps)
    assert seen["chips"] == [("v", "list inspections due"), ("t", "tag green")]
    assert seen["rows"] == (second, second, "In Use")
    assert seen["kept"] == ("due", {"tag": "green"})


@pytest.mark.parametrize("size", [(80, 24), (160, 44)])
def test_the_screens_fit_their_width(ledger: Ledger, size: tuple[int, int]) -> None:
    ledger.world.register(location_text="Unit 7, north side of the pipe rack")
    seen: list[str] = []

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        app.push_screen(ScaffoldLogScreen(app.client, PROJECT))
        await settle(pilot)
        # Textual 8 can paint the new rows before it has measured the columns and then keep that
        # paint; this test is about the planned widths, so the table is painted again
        table = app.screen.query_one("#log-table", DataTable)
        table._clear_caches()  # pyright: ignore[reportPrivateUsage]
        table.refresh()
        await pilot.pause()
        seen.append(screen_text(app))
        await press(pilot, "n")
        seen.append(screen_text(app))
        await press(pilot, "escape", "enter")
        seen.append(screen_text(app))

    run(ledger.app(), steps, size=size)
    log, form, page = seen
    assert "P123-SCF-0001  Scaffold A  Requested" in log
    assert "1 scaffold: 1 Requested" in log
    assert "Register a scaffold" in form and "Scaffold request" in form
    assert "Enter or Ctrl+S: send  Esc: cancel" in form
    assert "P123-SCF-0001 · Scaffold A" in page
    assert "Unit 7, north side of the pipe rack" in page  # the longest value, not cut


def test_the_panel_shows_every_inspection_of_the_record(ledger: Ledger) -> None:
    made = ledger.world.register()
    ledger.world.advance_as(made, "Erecting", "uma")
    ledger.world.call(WHO, "TagScaffoldGreen", scaffold=made)
    for note in ("two", "three", "four", "five"):
        ledger.world.call("uma", "InspectScaffold", scaffold=made, result="conditional", note=note)
    seen: list[str] = []

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        app.push_screen(ScaffoldLogScreen(app.client, PROJECT))
        await settle(pilot)
        seen.append(screen_text(app))

    run(ledger.app(), steps)
    assert all(f"P123-SCI-000{n}" in seen[0] for n in range(1, 6))


# --- the create word, and the export of what is shown ----------------------------------------


@pytest.mark.parametrize(("who", "may"), [("vera", False), ("uma", True)])
def test_the_create_key_follows_the_word_and_not_the_records(
    ledger: Ledger, who: str, may: bool
) -> None:
    """vera is a viewer of scaffold; neither has a record to look at."""
    if ledger.mode == "remote":
        pytest.skip("the role word is read the same way; the embedded client is enough")
    factory = open_backend(ledger.db)
    client = EmbeddedClient(factory, actor=f"user:{who}")
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        app.push_screen(ScaffoldLogScreen(app.client, PROJECT))
        await settle(pilot)
        seen["log"] = screen_text(app)
        await press(pilot, "n")
        seen["form"] = isinstance(app.screen, RegisterFormScreen)

    try:
        run(TlApp(client, scope=SCOPE, actor=f"user:{who}"), steps)
    finally:
        factory.close()
    assert ("n new" in seen["log"], seen["form"]) == (may, may)
    assert ("Press n to add one." in seen["log"]) is may


def test_the_export_is_of_the_list_and_filters_shown(
    ledger: Ledger, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ledger.world.register(location_text="Untagged")
    later, due = (ledger.world.register(location_text=name) for name in ("Later", "Overdue"))
    for made in (later, due):
        ledger.world.advance_as(made, "Erecting", "uma")
        ledger.world.call(WHO, "TagScaffoldGreen", scaffold=made)
    with open_uow(ledger.db) as uow:  # the due day of a new tag is a week on
        uow.conn().execute(
            text("UPDATE cur_scaffold_scaffold SET next_due_on = '2026-01-01' WHERE id = :i"),
            {"i": due},
        )
    monkeypatch.chdir(tmp_path)

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        app.push_screen(ScaffoldLogScreen(app.client, PROJECT))
        await settle(pilot)
        await press(pilot, "v", "t", "x")  # the due list, tag green

    run(ledger.app(), steps)
    lines = (tmp_path / "scaffolds-P123.csv").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and "Overdue" in lines[1]
