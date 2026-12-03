"""``list_project_people`` as five kinds of reader (P2-UX1-U1b; the confidentiality-walk pattern).

A member, a person on another project, a document controller, an admin and an agent call the tool
for a real project and for one that does not exist. A project the reader is not on answers exactly
as a missing one; the agent is refused by the real authorizer for both, with the same words; the
answer holds an actor id and a name and nothing else.
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from tl_core.auth import accounts
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.password import prepare_password
from tl_mcp.identity import MCP_ACTIONS, token_authorizer
from tl_mcp.people_tools import CLOSED_MCP_ACTIONS
from tl_mcp.server import build_server
from tl_testkit.mcp.mcp_harness import McpHarness

PASSWORD = "correct horse battery"


class World:
    def __init__(self, root: Path) -> None:
        self.harness = McpHarness.build(root)
        self.factory = self.harness.factory
        self.ids: dict[str, str] = {}
        with self.factory(False) as uow:
            for name, roles, kind in (
                ("ada", ["admin"], "person"),
                ("maria", ["user"], "person"),
                ("rob", ["user"], "person"),
                ("outsider", ["user"], "person"),
                ("dora", ["user", "document_controller"], "person"),
                ("triage", ["user"], "agent"),
            ):
                view = accounts.create_account(
                    uow, username=name, display_name=name.title(), kind=kind,  # type: ignore[arg-type]
                    roles=roles, password=None if kind == "agent" else prepare_password(PASSWORD),
                    by="svc:test",
                )  # fmt: skip
                self.ids[name] = view.account_id
            for who, project in (
                ("maria", "project:P1"),
                ("rob", "project:P1"),
                ("triage", "project:P1"),
                ("outsider", "project:P2"),
            ):
                grant_module_role(
                    uow,
                    GrantModuleRole(
                        actor="user:ada", source="test", scope="company",
                        account_id=self.ids[who], project=project, module="*", role="user",
                        reason="test",
                    ),
                )  # fmt: skip
            _, self.agent_token = accounts.issue_agent_token(
                uow, account_id=self.ids["triage"], label="t",
                expires_at=datetime.now(UTC) + timedelta(days=1), by="svc:test",
            )  # fmt: skip

    def tool(self, who: str, project: str) -> list[dict[str, str]]:
        server = build_server(
            self.factory, actor=f"user:{who}", lake_dir=Path(self.harness.db).parent / "lake"
        )
        result = asyncio.run(server.call_tool("list_project_people", {"project": project}))
        content: Any = getattr(result, "structured_content", None)
        assert content is not None
        return list(content["result"])

    def agent(self, project: str) -> ToolError:
        server = build_server(
            self.factory,
            actor="agent:triage",
            authorize_hook=token_authorizer(self.factory, self.agent_token),
            lake_dir=Path(self.harness.db).parent / "lake",
        )
        with pytest.raises(ToolError) as raised:
            asyncio.run(server.call_tool("list_project_people", {"project": project}))
        return raised.value


@pytest.fixture
def world(tmp_path: Path):  # type: ignore[no-untyped-def]
    built = World(tmp_path)
    yield built
    built.harness.close()


def pairs(found: list[dict[str, str]]) -> list[tuple[str, str]]:
    return [(p["actor"], p["display_name"]) for p in found]


def test_a_member_reads_the_names_and_only_actor_and_name(world: World) -> None:
    found = world.tool("maria", "P1")
    assert pairs(found) == [("user:maria", "Maria"), ("user:rob", "Rob")]
    assert all(set(p) == {"actor", "display_name"} for p in found)
    for word in ("email", "role", "account_id", "triage"):
        assert word not in json.dumps(found)


@pytest.mark.parametrize("reader", ["outsider", "dora"])
def test_a_hidden_project_answers_as_a_missing_one(world: World, reader: str) -> None:
    hidden, missing = world.tool(reader, "P1"), world.tool(reader, "NOPE")
    assert hidden == missing == [{"actor": f"user:{reader}", "display_name": reader.title()}]
    assert "Maria" not in json.dumps(hidden)


def test_an_admin_reads_any_project(world: World) -> None:
    assert pairs(world.tool("ada", "P1")) == [
        ("user:maria", "Maria"),
        ("user:rob", "Rob"),
        ("user:ada", "Ada"),
    ]
    assert pairs(world.tool("ada", "NOPE")) == [("user:ada", "Ada")]


def test_an_agent_is_refused_for_a_real_and_a_missing_project_in_the_same_words(
    world: World,
) -> None:
    real, missing = world.agent("P1"), world.agent("NOPE")
    assert str(real) == str(missing)
    assert "not open to agents" in str(real)
    assert "Maria" not in str(real)


def test_the_tool_is_closed_and_not_on_the_agent_allow_list() -> None:
    assert CLOSED_MCP_ACTIONS == {"mcp.list_project_people"}
    assert not CLOSED_MCP_ACTIONS & MCP_ACTIONS


def test_under_the_admin_source_a_member_reads_only_themself(world: World) -> None:
    from tl_core import settings

    with world.factory(False) as uow:
        settings.set_setting(
            uow, key="ui.people_source", layer="company", value="admin", actor="user:ada",
            source="test",
        )  # fmt: skip
    assert pairs(world.tool("maria", "P1")) == [("user:maria", "Maria")]
    assert world.tool("maria", "P1") == world.tool("maria", "NOPE")
    assert len(world.tool("ada", "P1")) == 3
