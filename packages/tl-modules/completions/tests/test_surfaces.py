"""The traveler screens show a System as their subject, and the terminal shows its key."""

from __future__ import annotations

from pathlib import Path

from completions_world import CompletionsWorld
from fastapi.testclient import TestClient
from tl_cli.main import app
from tl_core.auth import sessions
from tl_mod_assign.testing import PASSWORD
from tl_testkit.api.harness import Harness
from typer.testing import CliRunner


def test_the_traveler_web_pages_show_a_system_subject(
    world: CompletionsWorld, tmp_path: Path
) -> None:
    traveler = world.traveler_of(world.subsystem(world.system(), key="SS-42"))
    key = world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=traveler)
    root = tmp_path / "http"
    root.mkdir()
    harness = Harness.build(root, target=world.db)
    try:
        _, cookie = sessions.sign_in(harness.backend, username="uma", password=PASSWORD)
        client = TestClient(harness.app, base_url="http://127.0.0.1", follow_redirects=False)
        headers = {"Cookie": f"tl_session={cookie}"}
        for url in ("/web/p/P123/travelers", f"/web/p/P123/travelers/{key}"):
            page = client.get(url, headers=headers)
            assert page.status_code == 200, url
            assert "SS-42" in page.text, url
    finally:
        harness.close()


def test_the_traveler_command_line_shows_a_system_subject(
    world: CompletionsWorld, tmp_path: Path
) -> None:
    traveler = world.traveler_of(world.subsystem(world.system(), key="SS-42"))
    key = str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=traveler))
    env = {"TL_ENV": "dev", "TL_SESSION_FILE": str(tmp_path / "session.json")}
    runner, db = CliRunner(), ["--db", str(world.db)]
    signed = runner.invoke(app, [*db, "login", "uma", "--password-stdin"], input=PASSWORD, env=env)
    assert signed.exit_code == 0, signed.output
    args = [*db, "traveler", "show", key, "--project", "P123", "--actor", "user:uma"]
    shown = runner.invoke(app, args, env=env)
    assert shown.exit_code == 0, shown.output
    assert "SS-42" in shown.output
