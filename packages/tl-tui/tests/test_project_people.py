"""Project people (P2-UX2-PA1s): ``P`` opens the module roles log in a project admin's mode.

Over the fake client: a project admin, a plain member and a platform admin open it (or are told
no); a grant is by typed username; an unknown name shows the one fixed text; ``project_admin`` on
a module other than ``*`` shows the server's refusal; the F10 path of a platform admin is the same
as before (a choice list of accounts).
"""

from __future__ import annotations

from typing import Any

from textual.pilot import Pilot
from tl_core.auth.module_roles import load_role_table
from tl_testkit.tui.fakes import SCOPE, FakeClient
from tl_testkit.tui.helpers import run_pilot, screen_text, settle
from tl_tui.app import TlApp
from tl_tui.commands import command_by_id
from tl_tui.widgets.admin_screen import AdminScreen
from tl_tui.widgets.module_roles_log import ModuleRolesLog

REFUSAL = "Accounts need the admin role"
OTHER = "project:OTHER"


def seeded(*, me: str = "amy") -> FakeClient:
    client = FakeClient()
    boss = client.seed_account("boss", roles=["admin", "user"], display_name="Boss B")
    amy = client.seed_account("amy", display_name="Amy A")
    client.seed_account("dora", display_name="Dora D")
    bob = client.seed_account("bob", display_name="Bob B")
    client.seed_account("bot", kind="agent", display_name="Bot")
    client.seed_account("old", display_name="Old", status="disabled")
    client.seed_module_role(amy.account_id, SCOPE, "*", "project_admin")
    client.seed_module_role(bob.account_id, SCOPE, "documents", "user")
    client.seed_module_role(bob.account_id, OTHER, "documents", "user")
    ids = {"boss": boss.account_id, "amy": amy.account_id, "bob": bob.account_id}
    client.me_account_id = ids[me]
    client.is_admin = me == "boss"
    client.admin_calls.clear()
    return client


def app_for(client: FakeClient, actor: str) -> TlApp:
    return TlApp(client, scope=SCOPE, actor=f"user:{actor}", is_admin=actor == "boss")


def calls(client: FakeClient, name: str) -> list[dict[str, Any]]:
    return [args for method, args in client.admin_calls if method == name]


def status(app: TlApp) -> str:
    return "\n".join(
        line.strip() for line in screen_text(app).splitlines() if line.strip().startswith("!")
    )


async def fill_grant(pilot: Pilot[Any], typed: str, *, role_steps: int = 0, module_steps: int = 0):
    await pilot.press("n")
    await settle(pilot)
    for key in typed:
        await pilot.press("space" if key == " " else key)
    await pilot.press("tab")
    for _ in range(module_steps):
        await pilot.press("right")
    await pilot.press("tab")
    for _ in range(role_steps):
        await pilot.press("right")
    await pilot.press("tab")
    for key in "demo":
        await pilot.press(key)
    await pilot.press("enter")
    await settle(pilot)


def test_the_palette_and_the_key_map_name_the_entry() -> None:
    command = command_by_id("project-people")
    assert command is not None and command.keys == "P" and command.action == "project_people"


def test_a_project_admin_opens_the_log_of_the_current_project_only() -> None:
    client = seeded()
    app = app_for(client, "amy")
    seen: dict[str, Any] = {}

    async def scenario(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        client.admin_calls.clear()  # the app's own start-up reads are not the screen's
        await pilot.press("P")
        await settle(pilot)
        assert isinstance(app.screen, ModuleRolesLog)
        log = app.screen
        seen["people_only"] = log.people_only
        seen["can_create"] = log.can_create()
        seen["rows"] = sorted((r.username, r.project) for r in log.rows)
        seen["text"] = screen_text(app)

    run_pilot(app, scenario)
    assert seen["people_only"] and seen["can_create"]
    assert seen["rows"] == [("amy", SCOPE), ("bob", SCOPE)]  # nothing of the other project
    assert "01FAKE" not in seen["text"]
    # no list of accounts and no effective-roles read for a project admin (both are admin calls)
    assert not calls(client, "list_accounts") and not calls(client, "effective_roles")


def test_a_non_admin_is_told_what_f10_tells_and_nothing_opens() -> None:
    client = seeded(me="bob")
    app = app_for(client, "bob")
    seen: dict[str, str] = {}

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.press("f10")
        await settle(pilot)
        seen["f10"] = screen_text(app)
        await pilot.press("P")
        await settle(pilot)
        assert not isinstance(app.screen, ModuleRolesLog | AdminScreen)
        seen["p"] = screen_text(app)

    run_pilot(app, scenario)
    assert REFUSAL in seen["f10"] and REFUSAL in seen["p"]
    assert not calls(client, "list_module_roles")


def test_a_platform_admin_opens_it_too() -> None:
    client = seeded(me="boss")
    app = app_for(client, "boss")
    seen: dict[str, Any] = {}

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.press("P")
        await settle(pilot)
        assert isinstance(app.screen, ModuleRolesLog)
        seen["can_create"] = app.screen.can_create()

    run_pilot(app, scenario)
    assert seen["can_create"]


def test_a_grant_by_typed_username_finds_the_person_then_grants() -> None:
    client = seeded()
    app = app_for(client, "amy")

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.press("P")
        await settle(pilot)
        await fill_grant(pilot, "dora")
        assert isinstance(app.screen, ModuleRolesLog)
        assert "Dora D" in screen_text(app)

    run_pilot(app, scenario)
    assert calls(client, "find_person")[0]["username"] == "dora"
    sent = calls(client, "grant_module_role")
    assert len(sent) == 1 and sent[0]["project"] == SCOPE


def test_an_unknown_agent_or_disabled_name_shows_one_fixed_text_and_grants_nothing() -> None:
    texts: list[str] = []
    for typed in ("nobody", "bot", "old"):
        client = seeded()
        app = app_for(client, "amy")

        async def scenario(pilot: Pilot[Any], typed: str = typed, app: TlApp = app) -> None:
            await pilot.press("P")
            await settle(pilot)
            await fill_grant(pilot, typed)
            texts.append(status(app))

        run_pilot(app, scenario)
        assert not calls(client, "grant_module_role")
    assert texts[0] == "! no such person"
    assert len(set(texts)) == 1


def test_project_admin_on_another_module_shows_the_servers_refusal_as_is() -> None:
    client = seeded()
    app = app_for(client, "amy")
    seen: list[str] = []
    steps = tuple(load_role_table().roles).index("project_admin")

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.press("P")
        await settle(pilot)
        # the module choice starts at "*"; one step right is a module other than "*"
        await fill_grant(pilot, "dora", module_steps=1, role_steps=steps)
        seen.append(status(app))

    run_pilot(app, scenario)
    assert seen == ["! project_admin is granted only on a project, for module *"]
    sent = calls(client, "grant_module_role")
    assert len(sent) == 1 and sent[0]["role"] == "project_admin" and sent[0]["module"] != "*"
    assert not [g for g in client.list_module_roles(SCOPE) if g.username == "dora"]


def test_project_admin_on_every_module_is_offered_and_granted() -> None:
    client = seeded()
    app = app_for(client, "amy")
    steps = tuple(load_role_table().roles).index("project_admin")

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.press("P")
        await settle(pilot)
        await fill_grant(pilot, "dora", role_steps=steps)

    run_pilot(app, scenario)
    held = [(g.module, g.role) for g in client.list_module_roles(SCOPE) if g.username == "dora"]
    assert held == [("*", "project_admin")]


def test_revoke_in_the_project_mode_is_the_same_form_and_call() -> None:
    client = seeded()
    app = app_for(client, "amy")

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.press("P")
        await settle(pilot)
        await pilot.press("r")
        await settle(pilot)
        for key in "demo":
            await pilot.press(key)
        await pilot.press("enter")
        await settle(pilot)

    run_pilot(app, scenario)
    assert len(calls(client, "revoke_module_role")) == 1


def test_the_f10_path_of_a_platform_admin_is_unchanged() -> None:
    client = seeded(me="boss")
    app = app_for(client, "boss")
    seen: dict[str, Any] = {}

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.press("f10")
        await settle(pilot)
        await pilot.press("m")
        await settle(pilot)
        assert isinstance(app.screen, ModuleRolesLog)
        log = app.screen
        seen["people_only"] = log.people_only
        seen["accounts"] = sorted(log.accounts)
        await pilot.press("n")
        await settle(pilot)
        seen["form"] = screen_text(app)

    run_pilot(app, scenario)
    assert not seen["people_only"]
    assert seen["accounts"] == ["amy", "bob", "boss", "bot", "dora"]  # active accounts
    assert "Account" in seen["form"] and "Username or email" not in seen["form"]
