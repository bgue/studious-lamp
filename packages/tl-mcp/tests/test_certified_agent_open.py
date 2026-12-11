"""Reader 5 over MCP: an agent token reads the four certified-schedule tools with the word.

Owner decision Q9 (2026-12-11, piece P2-AGENTREAD; the orchestrator ruling D23 that closed these
tools is withdrawn): agents are expected to act, and reading a certified schedule is a read like
any other. The server runs with the real per-call authorizer (``identity.token_authorizer``,
``MCP_ACTIONS`` plus ``AGENT_ACTIONS``), not the open harness default. An agent holding the module
word ``schedule.view`` on the project reads the same rows as a person; an agent that does not hold
it there is refused with one text and no certified read runs. Certifying stays a person's act: no
tool certifies, and ``CertifyScheduleSnapshot`` is neither a direct command nor proposable for an
agent.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from tl_api.auth import AGENT_DIRECT_COMMANDS
from tl_core.auth import accounts, module_roles
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.provider import AGENT_ACTIONS, RoleAuthorizer, agent_may
from tl_core.auth.types import Principal
from tl_mcp.identity import MCP_ACTIONS, token_authorizer
from tl_mod_schedule import certified
from tl_mod_schedule.certified_tools import CERTIFIED_MCP_ACTIONS
from tl_mod_schedule.testing import ScheduleWorld
from tl_testkit.mcp.mcp_harness import McpHarness

PROJECT = "P123"
OTHER_SCOPE = "project:OTHER"
TOOLS: tuple[tuple[str, dict[str, Any]], ...] = (
    ("list_certified_schedules", {"project": PROJECT}),
    ("get_certified_schedule", {"project": PROJECT, "schedule": "MAIN", "number": 1}),
    ("list_certified_activities", {"project": PROJECT, "schedule": "MAIN", "number": 1}),
    ("list_certified_relationships", {"project": PROJECT, "schedule": "MAIN", "number": 1}),
)
READS = ("certified_list", "certified_header", "certified_activities", "certified_relationships")
VIEW = "schedule.view"


def build(root: Path) -> tuple[McpHarness, str]:
    """A ledger with two certified weeks (the demo pair) and an agent ``triage`` (role ``user``)
    with a token. The server's authorizer is the real one for that token; the hook is bound once
    the token exists. The agent's ``schedule.view`` comes from its account role, as a person's."""
    chosen: dict[str, Any] = {}

    def hook(actor: str, action: str, resource: str) -> None:
        chosen["hook"](actor, action, resource)

    harness = McpHarness.build(root, authorize_hook=hook)
    with harness.factory(False) as uow:
        accounts.create_account(
            uow, username="gadmin", display_name="Admin", kind="person", roles=["admin"],
            password=None, by="svc:test",
        )  # fmt: skip
        bot = accounts.create_account(
            uow, username="triage", display_name="Triage", kind="agent", roles=["user"],
            password=None, by="svc:test",
        )  # fmt: skip
        _, token = accounts.issue_agent_token(
            uow, account_id=bot.account_id, label="walk",
            expires_at=datetime.now(UTC) + timedelta(days=1), by="svc:test",
        )  # fmt: skip
        grant_module_role(  # one viewer grant on the other project only (an explicit grant)
            uow,
            GrantModuleRole(
                actor="user:gadmin", source="test", scope="company", account_id=bot.account_id,
                project=OTHER_SCOPE, module="schedule", role="viewer", reason="test",
            ),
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


@pytest.fixture
def no_view_word(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test-only, as the HTTP walk does: the agent's derived role words are removed, so it holds
    ``schedule.view`` nowhere by derivation (its one explicit grant is on another project)."""
    real = module_roles._derived  # pyright: ignore[reportPrivateUsage]

    def derived(table: Any, holder: Any, module: str) -> frozenset[str]:
        if holder.actor == "agent:triage":
            return frozenset()
        return real(table, holder, module)

    monkeypatch.setattr(module_roles, "_derived", derived)


def test_the_four_tools_are_registered(agent: tuple[McpHarness, str]) -> None:
    harness, _ = agent
    names = {t.name for t in asyncio.run(harness.server.list_tools())}
    assert {name for name, _ in TOOLS} <= names


def test_the_certified_actions_are_inside_the_agent_allowance() -> None:
    assert CERTIFIED_MCP_ACTIONS <= MCP_ACTIONS
    assert agent_may("mcp.list_certified_schedules", MCP_ACTIONS | AGENT_ACTIONS)
    assert agent_may("schedule.certified.read", AGENT_ACTIONS)


def test_an_agent_with_the_word_reads_each_tool_as_a_person_would(
    agent: tuple[McpHarness, str],
) -> None:
    harness, token = agent
    # the control: the real authorizer passes each of the four actions for this token
    for action in sorted(CERTIFIED_MCP_ACTIONS):
        token_authorizer(harness.factory, token)("agent:triage", action, "x")
    listed = harness.structured("list_certified_schedules", project=PROJECT, status="all")
    assert listed["total"] == 2
    header = harness.structured(
        "get_certified_schedule", project=PROJECT, schedule="MAIN", number=1
    )
    assert header["number"] == 1
    for tool in ("list_certified_activities", "list_certified_relationships"):
        page = harness.structured(tool, project=PROJECT, schedule="MAIN", number=1, limit=2)
        assert page["rows"] and page["total"] >= len(page["rows"])


def test_an_agent_without_the_word_on_the_project_is_refused_with_one_text_and_reads_nothing(
    agent: tuple[McpHarness, str], no_view_word: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    harness, token = agent

    def must_not_read(*args: object, **kwargs: object) -> None:
        raise AssertionError("a refused agent must not read a certified schedule")

    for name in READS:
        monkeypatch.setattr(certified, name, must_not_read)
    texts: set[str] = set()
    for tool, arguments in TOOLS:
        with pytest.raises(ToolError, match=f"{VIEW} needs the read access word") as refused:
            harness.call(tool, **arguments)
        texts.add(str(refused.value).removeprefix(f"Error executing tool {tool}: "))
    assert len(texts) == 1, "one refusal text for every tool"
    # the same token still passes an action it holds, so the refusal is the word and not the token
    token_authorizer(harness.factory, token)("agent:triage", "mcp.get_settings", "x")


def test_the_word_on_another_project_does_not_read_this_one(
    agent: tuple[McpHarness, str], no_view_word: None
) -> None:
    harness, _ = agent
    # the agent's viewer grant on OTHER holds the word there (control: past the word, not found)
    with pytest.raises(ToolError, match=certified.NOT_FOUND):
        harness.call("get_certified_schedule", project="OTHER", schedule="MAIN", number=1)
    with pytest.raises(ToolError, match=f"{VIEW} needs the read access word"):
        harness.call("get_certified_schedule", project=PROJECT, schedule="MAIN", number=1)


def test_certifying_stays_a_persons_act_no_tool_no_action_no_command_for_an_agent() -> None:
    assert not [a for a in MCP_ACTIONS | AGENT_ACTIONS if "certify" in a]
    assert "CertifyScheduleSnapshot" not in AGENT_DIRECT_COMMANDS
    assert not agent_may("command.CertifyScheduleSnapshot", MCP_ACTIONS | AGENT_ACTIONS)
    bot = Principal(
        actor="agent:x", account_id="a", kind="agent", roles=["user"], via="agent_token"
    )
    for action in ("command.CertifyScheduleSnapshot", "control.command.CertifyScheduleSnapshot"):
        with pytest.raises(ForbiddenError):
            RoleAuthorizer(agent_actions=AGENT_ACTIONS | MCP_ACTIONS).authorize(bot, action, "x")
