"""Run by ``test_new_kit_module.py`` in a child process (no test here): one call of a generated
module on every surface. A process of its own, because the API and the CLI build their routes and
groups from the installed modules when they are imported."""

import importlib
import sys
from pathlib import Path
from typing import Any, cast

import pytest
from test_new_kit_module_support import Tree, install


def main(root: Path, name: str, work: Path) -> None:
    tree = Tree(root, name, [])
    with pytest.MonkeyPatch.context() as patch:
        install(tree, patch)
        patch.setenv("TL_ENV", "dev")
        patch.setenv("TL_SESSION_FILE", str(work / "session.json"))
        from tl_core.modules import load_modules, use_modules

        spec = importlib.import_module(f"tl_mod_{name}.module").spec()
        with use_modules([*load_modules(), spec]):
            surfaces(spec, work)


def surfaces(spec, work: Path) -> None:  # noqa: ANN001  (imports follow the install)
    from dataclasses import replace

    import typer
    from tl_adapters.sqlite.factory import SqliteUowFactory
    from tl_cli.kit_group import add_kit_groups
    from tl_core.kit import registry
    from tl_core.modules import load_modules, use_modules
    from tl_core.services.errors import RecordNotFoundError
    from tl_mcp.context import McpContext
    from tl_mcp.kit_tools import list_register_impl
    from tl_testkit.api.harness import Harness
    from tl_testkit.kit.world import KitWorld
    from tl_tui.action_ui import stamp
    from tl_tui.display import Labels
    from tl_tui.embedded import EmbeddedClient
    from tl_web.present import kit_ui
    from typer.testing import CliRunner

    harness = Harness.build(work)
    db = harness.db
    KitWorld(db, spec.name).people()
    scope = "project:P123"

    # the API
    from tl_api.tokens import add_token

    harness.tokens["user:lead"] = add_token(harness.settings.tokens_path, "user:lead")
    http = harness.client_for("user:lead")
    made = http.post("/commands/CreateWidget", json={"scope": scope, "title": "By the API"})
    assert made.status_code == 200, made.text
    record_id = made.json()["stream_id"]
    acted = http.post("/commands/StartWidget", json={"scope": scope, "widget": record_id})
    assert acted.status_code == 200, acted.text
    listed = http.get("/projects/P123/registers/widgets").json()
    assert [r["state"] for r in listed["rows"]] == ["Active"], listed
    key = listed["rows"][0]["key"]
    shown = http.get(f"/projects/P123/registers/widgets/records/{key}").json()
    assert shown["row"]["title"] == "By the API", shown

    # the command line
    root = typer.Typer()

    @root.callback()
    def _(ctx: typer.Context) -> None:
        ctx.obj = db

    add_kit_groups(root, load_modules())

    def cli(*argv: str) -> str:
        result = CliRunner().invoke(
            root, ["widget", *argv, "--project", "P123", "--actor", "user:lead"]
        )
        assert result.exit_code == 0, (argv, result.output, result.exception)
        return result.output

    cli("create", "--title", "By the command line")
    assert "By the command line" in cli("list")
    second = key[:-1] + "2"
    assert "By the command line" in cli("show", second)
    cli("start", second)
    cli("close", second, "--reason", "Done")
    assert "Closed" in cli("show", second)
    assert "By the command line" not in cli("open")

    # the terminal: the embedded client and the screen rows of the register
    client = EmbeddedClient(SqliteUowFactory(db), actor="user:lead")
    register = registry.find_register("widgets")
    assert register is not None
    (form,) = kit_ui.create_rows(register)
    who = {"actor": "user:lead", "scope": scope}  # a screen stamps these on just before sending
    built = stamp(form.build({"title": "By the terminal"}), **who)
    done = client.kit_command("CreateWidget", built)
    detail = client.get_register_record("P123", "widgets", done.key or "")
    action = kit_ui.action_rows(register)["StartWidget"]
    started = stamp(action.build({}, done.stream_id, done.version), **who)
    client.kit_command("StartWidget", started)
    assert client.list_register("P123", "widgets").total == 3

    # the web says the same words: it takes the screen functions through ``present``
    page = kit_ui.page(register, detail, Labels(), technical=False)
    assert "By the terminal" in page.identity and "New" in page.state

    # an agent tool reads a register only when the declaration allows agents
    def tool() -> dict[str, object]:
        context = McpContext(SqliteUowFactory(db), "user:lead", lambda *a: None, cast(Any, None))
        return list_register_impl(
            context,
            project="P123",
            register="widgets",
            list_name="all",
            filters=None,
            limit=50,
        )

    try:
        tool()
    except RecordNotFoundError:
        pass
    else:
        raise AssertionError("the agent tool reads a register that does not allow agents")
    assert spec.kit is not None
    (record,) = spec.kit.records
    opened = replace(spec, kit=replace(spec.kit, records=(replace(record, agent_read=True),)))
    others = [m for m in load_modules() if m.name != spec.name]
    with use_modules([*others, opened]):
        assert tool()["total"] == 3


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
