"""Reader 5 over MCP: an agent token is closed to the four certified-schedule tools (P2-SCH2-T07).

The server runs with the real per-call authorizer (``identity.token_authorizer``, ``MCP_ACTIONS``
plus ``AGENT_ACTIONS``), not the open harness default. Each of the four tools is called by an agent
holding a valid token: it is refused ``not allowed`` and no certified read runs. Owner decision Q9
keeps the tools closed; a failing disjointness test means someone opened them.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from tl_core.auth import accounts
from tl_core.auth.provider import AGENT_ACTIONS
from tl_mcp.identity import MCP_ACTIONS, token_authorizer
from tl_mod_schedule import certified
from tl_mod_schedule.certified_tools import CERTIFIED_MCP_ACTIONS
from tl_mod_schedule.testing import ScheduleWorld
from tl_testkit.mcp.mcp_harness import McpHarness

PROJECT = "P123"
TOOLS: tuple[tuple[str, dict[str, Any]], ...] = (
    ("list_certified_schedules", {"project": PROJECT}),
    ("get_certified_schedule", {"project": PROJECT, "schedule": "MAIN", "number": 1}),
    ("list_certified_activities", {"project": PROJECT, "schedule": "MAIN", "number": 1}),
    ("list_certified_relationships", {"project": PROJECT, "schedule": "MAIN", "number": 1}),
)
CLOSED_MESSAGE = "owner decision Q9, see P2-SCH2 STATE: agents stay closed to certified schedules"
READS = ("certified_list", "certified_header", "certified_activities", "certified_relationships")


def build(root: Path) -> tuple[McpHarness, str]:
    """A ledger with two certified weeks (the demo pair) and an agent ``triage`` with a token. The
    server's authorizer is the real one for that token; the hook is bound once the token exists."""
    chosen: dict[str, Any] = {}

    def hook(actor: str, action: str, resource: str) -> None:
        chosen["hook"](actor, action, resource)

    harness = McpHarness.build(root, authorize_hook=hook)
    with harness.factory(False) as uow:
        bot = accounts.create_account(
            uow, username="triage", display_name="Triage", kind="agent", roles=["user"],
            password=None, by="svc:test",
        )  # fmt: skip
        _, token = accounts.issue_agent_token(
            uow, account_id=bot.account_id, label="walk",
            expires_at=datetime.now(UTC) + timedelta(days=1), by="svc:test",
        )  # fmt: skip
    chosen["hook"] = token_authorizer(harness.factory, token)
    world = ScheduleWorld(harness.db, root / "objects")
    world.define()
    one, two = world.two_weeks()
    world.publish(one)
    world.publish(two)
    world.certify(one, kind="baseline")
    world.certify(two, kind="update")
    return harness, token


@pytest.fixture
def agent(tmp_path: Path) -> Iterator[tuple[McpHarness, str]]:
    harness, token = build(tmp_path)
    try:
        yield harness, token
    finally:
        harness.close()


def test_the_four_tools_are_registered(agent: tuple[McpHarness, str]) -> None:
    harness, _ = agent
    names = {t.name for t in asyncio.run(harness.server.list_tools())}
    assert {name for name, _ in TOOLS} <= names


def test_the_certified_actions_are_outside_the_agent_allowance() -> None:
    assert CERTIFIED_MCP_ACTIONS.isdisjoint(MCP_ACTIONS), CLOSED_MESSAGE
    assert CERTIFIED_MCP_ACTIONS.isdisjoint(AGENT_ACTIONS), CLOSED_MESSAGE


def test_an_agent_is_refused_each_tool_and_no_certified_read_runs(
    agent: tuple[McpHarness, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    harness, token = agent

    def must_not_read(*args: object, **kwargs: object) -> None:
        raise AssertionError("a refused agent must not read a certified schedule")

    for name in READS:
        monkeypatch.setattr(certified, name, must_not_read)
    for tool, arguments in TOOLS:
        # the real authorizer's refusal text (the ticket's "not allowed" is T05's test hook's text)
        with pytest.raises(ToolError, match=f"mcp.{tool} is not open to agents"):
            harness.call(tool, **arguments)
    # the control: the same token passes an action the agent does hold, so the refusal is the
    # closed set and not a broken token
    token_authorizer(harness.factory, token)("agent:triage", "mcp.get_settings", "x")
