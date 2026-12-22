"""A second register, declared by a module of this test, opens from the palette with no other
change (P2-KIT-S9); and the parts of the generic screen scaffold does not reach: a choice filter
with no declared values, a register with two creates, a row with no key.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import replace
from typing import Any

from textual.pilot import Pilot
from textual.widgets import Input
from tl_core.kit import reads
from tl_core.modules import ModuleSpec, load_modules, use_modules
from tl_schema.kit.ir import ColumnIR, FilterIR, Hidden, KitModule, ListIR, RecordIR, Term
from tl_testkit.tui.fakes import SCOPE, FakeClient
from tl_testkit.tui.fakes_scaffold import seed_scaffolds
from tl_testkit.tui.helpers import run_pilot, screen_text, settle
from tl_tui import kit_ui
from tl_tui.app import TlApp
from tl_tui.commands import APP_COMMANDS, all_commands, register_commands
from tl_tui.widgets.register_form import RegisterFormScreen, RequiredChoice
from tl_tui.widgets.register_log import RegisterLogScreen
from tl_tui.widgets.register_page import RegisterPage

TALK = RecordIR(
    name="Talk",
    record_type="toolbox.Talk",
    table="cur_toolbox_talk",
    view="v_toolbox_talk",
    noun="toolbox talk",
    plural="toolbox talks",
    hidden=Hidden(kind="open", reason="a test"),
    slug="toolbox-talks",
    view_word="scaffold.view",
    columns=(
        ColumnIR(name="key", label="Number", source="envelope", column="key"),
        ColumnIR(name="subject", label="Subject", source="envelope", column="title"),
        ColumnIR(name="crew", label="Crew", source="typed", column="crew"),
    ),
    filters=(
        FilterIR(
            name="crew",
            label="Crew",
            kind="choice",
            terms=(Term(source="typed", column="crew", op="eq"),),
        ),
    ),
    lists=(ListIR(name="all", label="Toolbox talks", columns=("key", "subject", "crew")),),
)
ROWS = [
    {"id": "T1", "version": 1, "key": "P123-TBT-0001", "subject": "Ladders", "crew": "Civil"},
    {"id": "T2", "version": 1, "key": "P123-TBT-0002", "subject": "Heat", "crew": "Piping"},
]


class TalksClient(FakeClient):
    """The fake with the reads of the second register."""

    def list_register(
        self,
        project: str,
        slug: str,
        *,
        list_name: str = "all",
        filters: Mapping[str, str] | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> reads.KitPage:
        if slug != TALK.slug:
            return super().list_register(
                project, slug, list_name=list_name, filters=filters, limit=limit, offset=offset
            )
        crew = (filters or {}).get("crew")
        rows = [dict(r) for r in ROWS if crew is None or r["crew"] == crew]
        return reads.KitPage(rows=rows, total=len(rows))

    def get_register_record(self, project: str, slug: str, key: str) -> reads.KitDetail:
        row = next(r for r in ROWS if r["key"] == key)
        return reads.KitDetail(row=dict(row), children={})


def second() -> ModuleSpec:
    kit = KitModule(name="toolbox", projector="toolbox", records=(TALK,), events=(), commands=())
    types = frozenset({TALK.record_type})
    return ModuleSpec(name="toolbox", record_types=types, projectors=list, kit=kit)


def run(app: TlApp, steps: Callable[[Pilot[Any], TlApp], Awaitable[None]]) -> None:
    async def go(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        await steps(pilot, app)

    run_pilot(app, go, size=(160, 44))


def test_the_second_register_opens_from_the_palette_and_reads_like_the_first() -> None:
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        app.action_palette()
        await settle(pilot)
        app.screen.query_one("#palette-input", Input).value = "Toolbox talks"
        await settle(pilot)
        await pilot.press("enter")
        await settle(pilot)
        seen["screen"] = app.screen
        seen["all"] = screen_text(app)
        await pilot.press("c")  # crew: the values of the rows, then all again
        await settle(pilot)
        seen["first"] = screen_text(app)
        await pilot.press("c", "c")
        await settle(pilot)
        seen["round"] = screen_text(app)
        await pilot.press("v", "n")  # one list, no create: nothing to do
        await settle(pilot)
        await pilot.press("enter")
        await settle(pilot)
        seen["page"] = app.screen
        seen["page_text"] = screen_text(app)

    with use_modules([*load_modules(), second()]):
        run(TlApp(TalksClient(), scope=SCOPE, actor="user:kim"), steps)
    assert isinstance(seen["screen"], RegisterLogScreen)
    assert "Toolbox talk register" in seen["all"] and "2 toolbox talks" in seen["all"]
    assert "c crew" in seen["all"] and "v list" not in seen["all"]
    assert "Ladders" in seen["first"] and "Heat" not in seen["first"]
    assert "1 toolbox talk, crew Civil" in seen["first"]
    assert "Ladders" in seen["round"] and "Heat" in seen["round"]
    assert isinstance(seen["page"], RegisterPage)
    assert "P123-TBT-0002 · Heat" in seen["page_text"]  # the cursor stayed on its row


def test_a_register_has_one_palette_entry_and_scaffold_keeps_its_own() -> None:
    assert register_commands() == ()  # scaffold's entry is the hand-written one
    with use_modules([*load_modules(), second()]):
        assert [(c.id, c.label, c.keys) for c in register_commands()] == [
            ("toolbox-talks", "Toolbox talks", "")
        ]
        assert len(all_commands()) == len(APP_COMMANDS) + 1


def test_two_creates_ask_which_one_and_nothing_is_chosen_for_the_person() -> None:
    client = FakeClient()
    seed_scaffolds(client)
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any], app: TlApp) -> None:
        screen = RegisterLogScreen(client, "P123", "scaffolds")
        app.push_screen(screen)
        await settle(pilot)
        row = kit_ui.create_rows(screen.register)[0]
        screen.creatable = (row, replace(row, label="Register another"))
        await pilot.press("n")
        await settle(pilot)
        seen["which"] = app.screen.query_one(RequiredChoice).value
        await pilot.press("left")  # one step back from nothing is the last
        seen["last"] = app.screen.query_one(RequiredChoice).value
        await pilot.press("enter")
        await settle(pilot)
        assert isinstance(app.screen, RegisterFormScreen)
        seen["title"] = app.screen.form_title

    run(TlApp(client, scope=SCOPE, actor="user:kim"), steps)
    assert seen == {"which": "", "last": "Register another", "title": "Register another"}
