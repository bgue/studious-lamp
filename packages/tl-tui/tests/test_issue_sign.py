"""Signing an issue step in the terminal (P2-QUAL Q3b): the form shows what is signed and sends the
version it was drawn at, so a fact recorded after that is not signed."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from textual.pilot import Pilot
from textual.widgets import Static
from tl_adapters.db import DbTarget, create_schema
from tl_api.backend import open_backend
from tl_core.kit.registry import registers
from tl_mod_assign.testing import RtWorld
from tl_mod_quality.testing import provider
from tl_testkit.tui.helpers import run_pilot, screen_text, settle
from tl_tui import kit_ui
from tl_tui.app import TlApp
from tl_tui.embedded import EmbeddedClient
from tl_tui.widgets.register_form import RegisterFormScreen
from tl_tui.widgets.register_log import RegisterLogScreen

SCOPE = "project:P123"


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


@pytest.fixture
def world(new_db: Callable[[], DbTarget], schema_dir: Path) -> RtWorld:
    target = new_db()
    create_schema(target)
    made = RtWorld(target)
    made.people()
    made.editions()
    return made


def test_the_form_shows_the_fact_and_a_newer_one_is_not_signed(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    issue = str(
        world.call(
            "uma", "RaiseIssue", issue_type="ncr", title="Cracked", severity="minor"
        ).stream_id
    )
    world.call("rob", "RecordIssueStep", issue=issue, step="fix")
    factory = open_backend(world.db)
    client = EmbeddedClient(factory, actor="user:con")
    seen: dict[str, Any] = {}

    async def steps(pilot: Pilot[Any]) -> None:
        app = pilot.app
        await settle(pilot)
        app.push_screen(RegisterLogScreen(client, "P123", "issues"))
        await settle(pilot)
        register = next(r for r in registers() if r.record.slug == "issues")
        key = kit_ui.action_rows(register)["SignIssueStep"].key
        await pilot.press(key)
        await settle(pilot)
        await settle(pilot)
        assert isinstance(app.screen, RegisterFormScreen)
        seen["shown"] = str(app.screen.query_one("#form-shows Static", Static).render())
        assert not app.screen.query("#field-traveler_version")
        world.call("ria", "RecordIssueStep", issue=issue, step="fix")
        seen["events"] = world.count("events")
        await pilot.press("enter")
        await settle(pilot)
        await settle(pilot)
        seen["after"] = screen_text(app)

    try:
        run_pilot(TlApp(client, scope=SCOPE, actor="user:con"), steps, size=(160, 44))
    finally:
        factory.close()
    assert "recorded by Rob at " in seen["shown"] and "Ria" not in seen["shown"]
    assert "changed since it was read" in seen["after"]
    assert world.count("events") == seen["events"]
