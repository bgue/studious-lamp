"""P2-RT2A S7a: ``list_travelers``, ``get_traveler``, ``list_assignments`` and ``get_assignment``
as five kinds of reader, over the walk world (an open line of work and a restricted one)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from tl_adapters.db import DbTarget, create_schema
from tl_core.auth import accounts
from tl_mcp.identity import MCP_ACTIONS, token_authorizer
from tl_mcp.server import build_server
from tl_mod_assign.testing import provider
from tl_mod_assign.walk_world import WalkWorld
from tl_testkit.mcp.mcp_harness import McpHarness

TOOLS = ("list_travelers", "get_traveler", "list_assignments", "get_assignment")
#: The first three may not read the restricted line; the other two may.
BELOW = ("agent:bot", "user:rob", "user:vera")
CLEARED = ("user:dora", "user:ada")
NO_WORD = "agent:nobody"
NUL_TEXT = "a name must not hold a null character"


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


@pytest.fixture
def db(new_db: Callable[[], DbTarget], schema_dir: Path) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


@pytest.fixture
def world(db: DbTarget, monkeypatch: pytest.MonkeyPatch) -> WalkWorld:
    w = WalkWorld(db)
    w.people()
    w.editions()
    w.build()
    w.classify(monkeypatch)
    return w


@pytest.fixture
def env(tmp_path: Path, world: WalkWorld) -> Iterator[McpHarness]:
    built = McpHarness.build(tmp_path, target=world.db)
    with built.factory(False) as uow:
        accounts.create_account(
            uow, username="bot", display_name="Bot", kind="agent", roles=["user"], password=None,
            by="svc:test",
        )  # fmt: skip
    try:
        yield built
    finally:
        built.close()


def reply(env: McpHarness, actor: str, tool: str, **arguments: Any) -> str:
    """The reply as one comparable text, errors included."""
    server = build_server(env.factory, actor=actor)
    try:
        result = asyncio.run(server.call_tool(tool, arguments))
    except ToolError as exc:
        return f"ERROR {exc}"
    return json.dumps(result.structured_content, sort_keys=True)  # type: ignore[union-attr]


def one(env: McpHarness, actor: str, tool: str, key: str, project: str = "P123") -> str:
    return reply(env, actor, tool, project=project, key=key)


def cases(world: WalkWorld) -> list[tuple[str, str, str, str, str]]:
    """(list tool, get tool, noun, the open key, the restricted key)."""
    return [
        (
            "list_travelers",
            "get_traveler",
            "traveler",
            world.key(world.open_traveler),
            world.key(world.secret_traveler),
        ),
        (
            "list_assignments",
            "get_assignment",
            "assignment",
            world.key(world.open_assignment),
            world.key(world.secret_assignment),
        ),
    ]


def test_the_four_tools_are_read_only_and_named_for_agents(env: McpHarness) -> None:
    tools = {t.name: t for t in asyncio.run(env.server.list_tools())}
    for name in TOOLS:
        notes = tools[name].annotations
        assert notes is not None and notes.read_only_hint is True
        assert f"mcp.{name}" in MCP_ACTIONS
    verbs = ("confirm", "refuse", "accept", "answer")
    assert not [a for a in MCP_ACTIONS for v in verbs if v in a and "traveler" in a]
    assert not [a for a in MCP_ACTIONS for v in verbs if v in a and "assignment" in a]


@pytest.mark.parametrize("reader", BELOW)
def test_a_hidden_record_answers_as_a_missing_one(
    env: McpHarness, world: WalkWorld, reader: str
) -> None:
    for listing, getting, noun, shown, hidden in cases(world):
        page = json.loads(reply(env, reader, listing, project="P123"))
        assert page["total"] == 1 and [r["key"] for r in page["rows"]] == [shown], (reader, noun)
        assert json.loads(one(env, reader, getting, shown))["row"]["key"] == shown
        never = f"{hidden[:-4]}9999"
        for key in (hidden, never):
            said = one(env, reader, getting, key)
            assert said.startswith("ERROR") and said.endswith(f"no {noun} {key}"), said
        other = one(env, reader, getting, shown, project="P1")
        assert f"no {noun} {shown}" in other or "not allowed" in other or "needs the" in other


@pytest.mark.parametrize("reader", CLEARED)
def test_a_cleared_person_reads_both(env: McpHarness, world: WalkWorld, reader: str) -> None:
    for listing, getting, _, shown, hidden in cases(world):
        page = json.loads(reply(env, reader, listing, project="P123"))
        assert sorted(r["key"] for r in page["rows"]) == sorted([shown, hidden]), reader
        assert json.loads(one(env, reader, getting, hidden))["row"]["key"] == hidden


def test_an_agent_without_the_view_word_is_refused(env: McpHarness, world: WalkWorld) -> None:
    for listing, getting, noun, shown, _ in cases(world):
        word = f"{'route' if noun == 'traveler' else 'assign'}.view needs"
        assert word in reply(env, NO_WORD, listing, project="P123")
        assert word in one(env, NO_WORD, getting, shown)


def test_the_filters_narrow_the_lists(env: McpHarness, world: WalkWorld) -> None:
    def total(tool: str, **more: Any) -> int:
        return int(json.loads(reply(env, "agent:bot", tool, project="P123", **more))["total"])

    subject = str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=world.open_item))
    assert total("list_travelers", state="Open", subject_key=subject) == 1
    assert total("list_travelers", state="Closed") == 0
    assert total("list_travelers", subject_key="x") == 0
    assert total("list_assignments", state="Offered", assignee="user:rob", on="2026-12-02") == 1
    assert total("list_assignments", state="Done") == 0
    assert total("list_assignments", assignee="user:ria") == 0
    assert total("list_assignments", on="2026-12-09") == 0


def test_a_null_character_is_refused_before_any_lookup(env: McpHarness, world: WalkWorld) -> None:
    """In a key or a project, for a reader with the word and for one without it (P2-READY T3)."""
    for listing, getting, _, shown, _ in cases(world):
        for project, key in (("P123", "a\x00"), ("P1\x00", shown)):
            for who in ("agent:bot", NO_WORD):
                assert NUL_TEXT in one(env, who, getting, key, project), (getting, who)
        assert NUL_TEXT in reply(env, "agent:bot", listing, project="P1\x00"), listing
    for tool, name in (("list_travelers", "subject_key"), ("list_assignments", "assignee")):
        said = reply(env, "agent:bot", tool, project="P123", **{name: "a\x00"})
        assert json.loads(said) == {"rows": [], "total": 0}


def test_an_agent_token_may_call_the_four_tools(env: McpHarness, world: WalkWorld) -> None:
    with env.factory(False) as uow:
        bot = accounts.create_account(
            uow, username="reader", display_name="Reader", kind="agent", roles=["user"],
            password=None, by="svc:test",
        )  # fmt: skip
        _, token = accounts.issue_agent_token(
            uow,
            account_id=bot.account_id,
            label="t",
            expires_at=datetime.now(UTC) + timedelta(days=1),
            by="svc:test",
        )
    hook = token_authorizer(env.factory, token)
    for name in TOOLS:
        hook("agent:reader", f"mcp.{name}", "x")
