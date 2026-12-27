"""The agent reads of the declared registers (P2-KIT-S6): ``list_register`` and
``get_register_record``, over the scaffold world.

The scaffold register does not allow agents, so it is the "off" case. The "on" case is a test
module put in its place with ``use_modules``: the same records under another register name.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_core.modules import ModuleSpec, load_modules, use_modules
from tl_mcp.identity import MCP_ACTIONS
from tl_mcp.server import build_server
from tl_testkit.mcp.mcp_harness import ACTOR, McpHarness, grant_filing
from tl_testkit.scaffold.scaffold_world import World
from tl_testkit.subjects import fill_subjects

PROJECT = "P123"
SLUG = "towers"
NEVER = "P123-SCF-9999"
AGENT_WITHOUT_WORD = "agent:nobody"
#: Five kinds of reader; the document controller alone reads the restricted record.
READERS = (ACTOR, "user:uma", "user:vera", "user:rob", "user:dora")


def open_to_agents(on: bool) -> list[ModuleSpec]:
    made: list[ModuleSpec] = []
    for spec in load_modules():
        if spec.name == "scaffold":
            assert spec.kit is not None
            records = tuple(
                replace(r, slug=SLUG, agent_read=on) if r.slug else r for r in spec.kit.records
            )
            spec = replace(spec, kit=replace(spec.kit, records=records))
        made.append(spec)
    return made


@pytest.fixture
def env(tmp_path: Path, db: DbTarget) -> Iterator[McpHarness]:
    built = McpHarness.build(tmp_path, target=db)
    try:
        yield built
    finally:
        built.close()


@pytest.fixture
def world(env: McpHarness) -> World:
    made = World(env.db)
    made.people()
    with open_uow(env.db) as uow:
        grant_filing(uow, ACTOR.partition(":")[2], projects=(f"project:{PROJECT}",))
    return made


@pytest.fixture
def on() -> Iterator[None]:
    with use_modules(open_to_agents(True)):
        yield


def reply(env: McpHarness, actor: str, tool: str, **arguments: Any) -> str:
    """The reply as one comparable text, errors included."""
    server = build_server(env.factory, actor=actor)
    try:
        result = asyncio.run(server.call_tool(tool, arguments))
    except ToolError as exc:
        return f"ERROR {exc}"
    return json.dumps(result.structured_content, sort_keys=True)  # type: ignore[union-attr]


def listed(env: McpHarness, actor: str = ACTOR, register: str = SLUG, **more: Any) -> str:
    return reply(env, actor, "list_register", project=PROJECT, register=register, **more)


def got(env: McpHarness, key: str, actor: str = ACTOR, register: str = SLUG) -> str:
    return reply(env, actor, "get_register_record", project=PROJECT, register=register, key=key)


def key_of(world: World, record: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


def hidden_one(world: World) -> str:
    """A record that serves a restricted one, so it is hidden from all but a cleared person."""
    made = world.register()
    secret = world.hidden_record()
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_scaffold_scaffold SET for_record_id = :s WHERE id = :i"),
            {"s": secret, "i": made},
        )
        fill_subjects(uow.conn(), [made])
    return made


def test_the_two_tools_are_decided_and_read_only(env: McpHarness) -> None:
    assert {"mcp.list_register", "mcp.get_register_record"} <= MCP_ACTIONS
    tools = {t.name: t for t in asyncio.run(env.server.list_tools())}
    for name in ("list_register", "get_register_record"):
        notes = tools[name].annotations
        assert notes is not None and notes.read_only_hint is True
    assert set(tools["list_register"].input_schema["properties"]) == {
        "project", "register", "list", "filters", "limit",
    }  # fmt: skip


@pytest.mark.usefixtures("on")
def test_an_agent_reads_a_register_that_allows_it(env: McpHarness, world: World) -> None:
    made = world.register()
    key = key_of(world, made)
    body = json.loads(listed(env))
    assert body["total"] == 1 and body["rows"][0]["key"] == key
    assert "id" not in body["rows"][0] and made not in listed(env)
    detail = json.loads(got(env, key))
    assert detail["row"]["key"] == key and detail["row"]["version"] >= 1
    assert detail["children"] == {"inspections": []} and made not in got(env, key)
    assert json.loads(listed(env, list="due"))["total"] == 0
    assert json.loads(listed(env, filters={"state": "Requested"}))["total"] == 1
    assert json.loads(listed(env, filters={"state": "Removed"}))["total"] == 0
    assert "unknown filter" in listed(env, filters={"nope": "1"})
    assert "unknown list" in listed(env, list="nope")
    assert "no such record" in got(env, NEVER)
    assert made not in got(env, made) and "no such record" in got(env, made)


def test_a_register_without_agent_read_answers_as_an_unknown_one(
    env: McpHarness, world: World
) -> None:
    key = key_of(world, world.register())
    with use_modules(open_to_agents(False)):
        for actor in READERS:
            off, unknown = listed(env, actor), listed(env, actor, register="nothing")
            assert off == unknown and "unknown register" in off, actor
            assert got(env, key, actor) == got(env, key, actor, register="nothing"), actor
        # before any word: an agent with none learns no more
        assert listed(env, AGENT_WITHOUT_WORD) == listed(env, ACTOR)
    # the shipped register of this module allows no agent
    assert "unknown register" in listed(env, register="scaffolds")


@pytest.mark.usefixtures("on")
def test_an_agent_without_the_view_word_reads_nothing(env: McpHarness, world: World) -> None:
    key = key_of(world, world.register())
    hidden = key_of(world, hidden_one(world))
    refused = listed(env, AGENT_WITHOUT_WORD)
    assert "scaffold.view needs the read access word" in refused and key not in refused
    said = {got(env, k, AGENT_WITHOUT_WORD) for k in (key, hidden, NEVER)}
    assert len(said) == 1 and "needs the read access word" in next(iter(said)), said


@pytest.mark.usefixtures("on")
@pytest.mark.parametrize("actor", READERS)
def test_a_hidden_record_answers_as_a_missing_one(
    env: McpHarness, world: World, actor: str
) -> None:
    key_of(world, world.register())
    before = [listed(env, actor), listed(env, actor, list="due")]
    hidden = key_of(world, hidden_one(world))
    after = [listed(env, actor), listed(env, actor, list="due")]
    found = got(env, hidden, actor)
    if actor == "user:dora":
        assert hidden in after[0] and hidden in found
    else:
        assert after == before
        assert found == got(env, NEVER, actor) and "no such record" in found


@pytest.mark.usefixtures("on")
def test_filters_over_the_bounds_are_refused_with_a_fixed_text(
    env: McpHarness, world: World
) -> None:
    world.register()
    said = {
        listed(env, filters=filters)
        for filters in (
            {"state": "q" * 129},
            {"q" * 129: "1"},
            {f"q{i}": "1" for i in range(21)},
        )
    }
    assert len(said) == 1, said
    refused = next(iter(said))
    assert "at most 20 filters" in refused and "qqq" not in refused
    assert "unknown filter value" in listed(env, filters={"state": "q" * 128})
