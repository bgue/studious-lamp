"""Who may write which settings layer, on the embedded client and in the about:config screen
(owner ruling D5, P2-TOOLS-SW1). The server's answer decides what the screen offers."""

from __future__ import annotations

from pathlib import Path

import pytest
from textual.pilot import Pilot
from textual.widgets import Input
from tl_adapters.db import open_uow
from tl_adapters.sqlite.uow import create_schema
from tl_core.auth import accounts
from tl_core.auth.errors import ForbiddenError
from tl_core.settings.permission import REFUSED, WritableLayers
from tl_testkit.tui.fakes import SCOPE, FakeClient
from tl_testkit.tui.helpers import run_pilot, screen_text
from tl_tui.app import TlApp
from tl_tui.embedded import EmbeddedClient
from tl_tui.widgets.setting_form import SettingForm
from tl_tui.widgets.settings_screen import SettingsScreen

KEY = "feed.reactions.enabled"
UI = "ui.tui.keymap"


@pytest.fixture
def db(tmp_path: Path) -> Path:
    path = tmp_path / "tl.db"
    create_schema(path)
    with open_uow(path) as uow:
        for name, roles in (("boss", ["admin"]), ("pat", ["user"])):
            accounts.create_account(
                uow, username=name, display_name=name, kind="person", roles=roles,
                password=None, by="svc:test",
            )  # fmt: skip
    return path


def test_the_embedded_client_refuses_a_plain_person_at_company_project_and_lock(db: Path) -> None:
    pat = EmbeddedClient.for_sqlite(db, actor="user:pat")
    for layer in ("company", "project:P123", "project:NO-SUCH"):
        with pytest.raises(ForbiddenError, match=REFUSED):
            pat.set_setting(KEY, layer=layer, value=False)
        with pytest.raises(ForbiddenError, match=REFUSED):
            pat.reset_setting(KEY, layer=layer)
        with pytest.raises(ForbiddenError, match=REFUSED):
            pat.revert_setting(KEY, layer=layer, seq=1)
    with pytest.raises(ForbiddenError, match=REFUSED):
        pat.lock_setting(KEY, locked=True, reason="x")
    with pytest.raises(ForbiddenError, match=REFUSED):  # the same text whatever the key
        pat.set_setting("no.such.key", layer="company", value=1)


def test_the_embedded_client_lets_a_person_write_only_their_own_user_layer(db: Path) -> None:
    pat = EmbeddedClient.for_sqlite(db, actor="user:pat")
    assert pat.set_setting(UI, layer="user:pat", value="vim").effective.value == "vim"
    with pytest.raises(ForbiddenError, match=REFUSED):
        pat.set_setting(UI, layer="user:boss", value="vim")
    # an account-less dev actor is a plain person too: never an admin
    dev = EmbeddedClient.for_sqlite(db, actor="user:dev")
    with pytest.raises(ForbiddenError, match=REFUSED):
        dev.set_setting(KEY, layer="company", value=False)


def test_the_embedded_client_lets_an_admin_write_every_layer_and_lock(db: Path) -> None:
    boss = EmbeddedClient.for_sqlite(db, actor="user:boss")
    assert boss.set_setting(KEY, layer="company", value=False).effective.value is False
    assert boss.set_setting(KEY, layer="project:P123", value=True).effective.value is True
    assert boss.lock_setting(KEY, locked=True, reason="freeze").effective.locked
    assert boss.writable_layers(project="P123") == WritableLayers(
        company=True, project=True, user="user:boss", lock=True
    )


def test_the_embedded_client_answers_which_layers_a_person_may_write(db: Path) -> None:
    pat = EmbeddedClient.for_sqlite(db, actor="user:pat")
    assert pat.writable_layers(project="P123") == WritableLayers(
        company=False, project=False, user="user:pat", lock=False
    )


def test_a_project_admin_writes_only_the_project_layer_of_their_project(db: Path) -> None:
    """P2-UX2-PA1s: the project layer is writable, company is not, there is no lock key; a plain
    member of the same project sees no write."""
    with open_uow(db) as uow:
        for name in ("amy", "dora"):
            accounts.create_account(
                uow, username=name, display_name=name, kind="person", roles=["user"],
                password=None, by="svc:test",
            )  # fmt: skip
    boss = EmbeddedClient.for_sqlite(db, actor="user:boss")
    ids = {a.username: a.account_id for a in boss.list_accounts()}
    boss.grant_module_role(ids["amy"], "project:P123", "*", "project_admin", "demo")
    boss.grant_module_role(ids["dora"], "project:P123", "documents", "user", "demo")
    amy = EmbeddedClient.for_sqlite(db, actor="user:amy")
    assert amy.writable_layers(project="P123") == WritableLayers(
        company=False, project=True, user="user:amy", lock=False
    )
    assert amy.writable_layers(project="OTHER") == WritableLayers(
        company=False, project=False, user="user:amy", lock=False
    )
    assert amy.set_setting(KEY, layer="project:P123", value=False).effective.value is False
    for call in (
        lambda: amy.set_setting(KEY, layer="company", value=False),
        lambda: amy.set_setting(KEY, layer="project:OTHER", value=False),
        lambda: amy.lock_setting(KEY, locked=True, reason="x"),
    ):
        with pytest.raises(ForbiddenError, match=REFUSED):
            call()
    dora = EmbeddedClient.for_sqlite(db, actor="user:dora")
    assert dora.writable_layers(project="P123") == WritableLayers(
        company=False, project=False, user="user:dora", lock=False
    )
    with pytest.raises(ForbiddenError, match=REFUSED):
        dora.set_setting(KEY, layer="project:P123", value=False)


def _screen(client: FakeClient, steps) -> None:  # type: ignore[no-untyped-def]
    app = TlApp(client, scope=SCOPE, actor="user:kim")

    async def go(pilot: Pilot[None]) -> None:
        await pilot.press("f9")
        await pilot.pause()
        assert isinstance(app.screen, SettingsScreen)
        screen = app.screen
        await pilot.press("slash")
        screen.query_one("#settings-filter", Input).value = KEY
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        await steps(pilot, app)

    run_pilot(app, go)


def test_a_layer_the_server_says_is_not_writable_is_read_only_in_the_screen() -> None:
    client = FakeClient()
    client.writable = WritableLayers(company=False, project=False, user="user:kim", lock=False)

    async def steps(pilot: Pilot[None], app: TlApp) -> None:
        for press in ("e", "r", "k"):
            await pilot.press(press)
            await pilot.pause()
            assert isinstance(app.screen, SettingsScreen)  # no form opened
            assert "read-only for you" in screen_text(app)

    _screen(client, steps)
    assert not [c for c in client.setting_calls if c[0] in ("set_setting", "reset_setting")]


def test_a_writable_layer_still_opens_the_form() -> None:
    client = FakeClient()
    client.writable = WritableLayers(company=False, project=True, user="user:kim", lock=False)

    async def steps(pilot: Pilot[None], app: TlApp) -> None:
        await pilot.press("e")
        await pilot.pause()
        assert isinstance(app.screen, SettingForm)

    _screen(client, steps)
