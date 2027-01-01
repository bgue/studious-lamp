"""A null character in a project is refused as a tool error, before the authorise hook (T3)."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from tl_adapters.db import DbTarget
from tl_mcp.server import build_server
from tl_testkit.mcp.mcp_harness import ACTOR, McpHarness

NUL_TEXT = "a name must not hold a null character"


@pytest.fixture
def env(tmp_path: Path, db: DbTarget) -> Iterator[McpHarness]:
    built = McpHarness.build(tmp_path, target=db)
    try:
        yield built
    finally:
        built.close()


def refusal(env: McpHarness, tool: str, **arguments: Any) -> str:
    server = build_server(env.factory, actor=ACTOR)
    with pytest.raises(ToolError) as info:
        asyncio.run(server.call_tool(tool, arguments))
    return str(info.value)


def test_list_register_refuses_a_null_project(env: McpHarness) -> None:
    said = refusal(env, "list_register", project="P1\x00", register="scaffolds")
    assert NUL_TEXT in said, said


def test_get_register_record_refuses_a_null_project(env: McpHarness) -> None:
    said = refusal(env, "get_register_record", project="P1\x00", register="scaffolds", key="K-1")
    assert NUL_TEXT in said, said
