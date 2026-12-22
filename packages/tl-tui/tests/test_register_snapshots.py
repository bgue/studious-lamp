"""Snapshots of the register screens at the pinned sizes (P2-KIT-S9), on the fake's scaffolds.

The seeded days are all past or in 2099, so what is overdue does not move with the clock.
"""

from __future__ import annotations

from typing import Any

from textual.pilot import Pilot
from tl_core.kit.reads import RecordOption
from tl_testkit.tui.fakes import SCOPE, FakeClient
from tl_testkit.tui.fakes_scaffold import seed_scaffolds
from tl_testkit.tui.helpers import settle
from tl_tui import kit_ui
from tl_tui.app import TlApp
from tl_tui.widgets.register_form import RegisterFormScreen
from tl_tui.widgets.scaffold_register import ScaffoldLogScreen, ScaffoldScreen


def make_app() -> TlApp:
    client = FakeClient()
    seed_scaffolds(client)
    client.load_register_options(
        "RegisterScaffold",
        "request_id",
        [RecordOption("R1", "P123-REQ-SCF-0007", "Access to the valve")],
    )
    return TlApp(client, scope=SCOPE, actor="user:kim")


def test_the_log_160x44(snap_compare: Any) -> None:
    app = make_app()

    async def before(pilot: Pilot[Any]) -> None:
        app.push_screen(ScaffoldLogScreen(app.client, "P123"))
        await settle(pilot)

    assert snap_compare(app, terminal_size=(160, 44), run_before=before)


def test_the_record_80x24(snap_compare: Any) -> None:
    app = make_app()

    async def before(pilot: Pilot[Any]) -> None:
        app.push_screen(ScaffoldScreen(app.client, "P123", "P123-SCF-0005"))
        await settle(pilot)

    assert snap_compare(app, terminal_size=(80, 24), run_before=before)


def test_the_create_form_80x24(snap_compare: Any) -> None:
    app = make_app()

    async def before(pilot: Pilot[Any]) -> None:
        screen = ScaffoldLogScreen(app.client, "P123")
        app.push_screen(screen)
        await settle(pilot)
        row = kit_ui.create_rows(screen.register)[0]
        app.push_screen(
            RegisterFormScreen(app.client, "P123", "RegisterScaffold", row.label, row.fields)
        )
        await settle(pilot)
        await pilot.press("down")
        await settle(pilot)

    assert snap_compare(app, terminal_size=(80, 24), run_before=before)
