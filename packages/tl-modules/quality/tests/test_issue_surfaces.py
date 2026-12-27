"""An issue under a restricted root on the surfaces the kit suite does not walk: webhooks, the lake,
the MCP server and the command line (P2-QUAL Q2). Each test has a visible issue as its control."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import typer
from mcp.server.mcpserver.exceptions import ToolError
from test_issue_commands import raise_issue, row, schema_dir
from tl_adapters.db import DbTarget, create_schema, make_engine, open_uow
from tl_cli import kit_group
from tl_core.util import new_ulid
from tl_core.webhooks.dispatch import Dispatcher
from tl_core.webhooks.subscriptions import CreateWebhookSubscription, create_subscription
from tl_lake import LakeConfig, read_snapshot, sync_lake
from tl_lake.duck import open_lake
from tl_mod_assign.testing import RtWorld
from tl_mod_quality.module import spec
from tl_testkit.mcp.mcp_harness import McpHarness
from tl_testkit.quality.punch_world import SCOPE
from typer.testing import CliRunner

__all__ = ["schema_dir"]  # the fixture of the test routes, used by ``pair``


@dataclass
class Pair:
    world: RtWorld
    shown: str
    unseen: str

    def told(self, record: str) -> list[str]:
        """What names the issue: its id, its traveler's, its key and its title."""
        found = self.world.rows("SELECT key, title FROM cur_core_record WHERE id = :i", i=record)
        return [record, str(row(self.world, record)["traveler_id"]), *map(str, found[0].values())]

    def check(self, said: str, control: str) -> None:
        assert control in said, "the visible issue is not there, so the absence proves nothing"
        assert not [v for v in self.told(self.unseen) if v in said]


@pytest.fixture
def pair(new_db: Callable[[], DbTarget], schema_dir: Path) -> Pair:
    target = new_db()
    create_schema(target)
    world = RtWorld(target)
    world.people()
    world.editions()
    world.person("dora", ("user", "document_controller"))
    world.grant("dora", "quality", "superuser")
    shown = raise_issue(world, title="Shownissue", about_id=world.record("awp.IWP", "I-1"))
    secret = world.hidden_record()
    unseen = raise_issue(world, who="dora", title="Unseenissue", about_id=secret)
    return Pair(world, shown, unseen)


def test_a_webhook_of_the_lowest_reader_delivers_nothing_of_it(pair: Pair) -> None:
    db = pair.world.db
    with open_uow(db) as uow:
        create_subscription(
            uow,
            CreateWebhookSubscription(
                actor="user:uma",
                source="test",
                scope=SCOPE,
                name="all",
                target_url="https://hook.test/in",
                payload_mode="full",
            ),
        )
    Dispatcher(lambda readonly=False: open_uow(db, readonly=readonly)).run_until_idle()
    # a subscription sends what happens after it is made
    for issue in (pair.shown, pair.unseen):
        pair.world.call("dora", "EditIssue", issue=issue, area="A7")
    Dispatcher(lambda readonly=False: open_uow(db, readonly=readonly)).run_until_idle()
    bodies = "\n".join(str(r["body"]) for r in pair.world.rows("SELECT body FROM wh_delivery"))
    pair.check(bodies, pair.shown)


def test_the_lake_has_nothing_of_it(pair: Pair, tmp_path: Path) -> None:
    lake = LakeConfig.at(tmp_path / "lake")
    engine = make_engine(pair.world.db)
    try:
        with read_snapshot(engine) as conn:
            sync_lake(lake, conn)
    finally:
        engine.dispose()
    said: list[str] = []
    with open_lake(lake, write=False) as con:
        names = con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main'"
        ).fetchall()
        for (name,) in names:
            said += [str(found) for found in con.execute(f'SELECT * FROM "{name}"').fetchall()]
    pair.check("\n".join(said), "Shownissue")


def test_the_mcp_server_has_no_issue_register_and_answers_it_as_a_missing_record(
    pair: Pair, tmp_path: Path
) -> None:
    env = McpHarness.build(tmp_path, target=pair.world.db)

    def reply(tool: str, **arguments: Any) -> str:
        try:
            result = asyncio.run(env.server.call_tool(tool, arguments))
        except ToolError as exc:
            return f"ERROR {exc}"
        return json.dumps(result.structured_content, sort_keys=True)  # type: ignore[union-attr]

    try:
        listed = reply("list_register", project="P123", register="issues")
        assert "unknown register" in listed
        assert listed == reply("list_register", project="P123", register="nothing")
        missing = new_ulid()
        for tool in ("get_record", "get_links"):
            hidden = reply(tool, record=pair.unseen).replace(pair.unseen, "X")
            assert hidden == reply(tool, record=missing).replace(missing, "X"), tool
        assert "Shownissue" in reply("get_record", record=pair.shown)
        found = reply("search_records", scope=SCOPE, q="type:quality.Issue")
        pair.check(found, pair.shown)
    finally:
        env.close()


def test_the_command_line_reads_the_register_without_it(
    pair: Pair, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # who is signed in is not under test, and a Postgres ledger takes no bare --actor
    monkeypatch.setattr(kit_group, "acting", lambda db, actor: actor)
    root = typer.Typer()

    @root.callback()
    def main_(ctx: typer.Context) -> None:
        ctx.obj = pair.world.db

    kit_group.add_kit_groups(root, [spec()])
    env = {
        "TL_ENV": "dev",
        "TL_DB": str(pair.world.db),
        "TL_SESSION_FILE": str(tmp_path / "session.json"),
    }

    def run(*argv: str) -> tuple[int, str]:
        done = CliRunner().invoke(
            root, ["quality", *argv, "--project", "P123", "--actor", "user:uma"], env=env
        )
        return done.exit_code, done.output

    shown_key, unseen_key = pair.told(pair.shown)[2], pair.told(pair.unseen)[2]
    for argv in (("list", "--all-columns"), ("open", "--json"), ("export",)):
        code, said = run(*argv)
        assert code == 0, said
        pair.check(said, shown_key)
    code, said = run("show", shown_key)
    assert code == 0 and "Shownissue" in said, said
    missing_key = "P123-NCR-9999"
    hidden_code, hidden = run("show", unseen_key)
    code, missing = run("show", missing_key)
    assert hidden_code == code != 0
    assert hidden.replace(unseen_key, "X") == missing.replace(missing_key, "X")
