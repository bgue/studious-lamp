"""The four read-only certified-schedule tools (P2-SCH2-T05): closed by default, one refusal.

The server's actor is an agent with the ``user`` role, which derives ``schedule.view``
(P2-AGENTREAD: each tool asks that word on the project before any read;
``test_certified_agent_open`` walks it).
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from tl_adapters.db import open_uow
from tl_api.auth import Forbidden
from tl_core.auth import accounts
from tl_mod_schedule import certified
from tl_mod_schedule.certified import NOT_FOUND
from tl_mod_schedule.certified_tools import CERTIFIED_MCP_ACTIONS
from tl_mod_schedule.testing import ScheduleWorld
from tl_testkit.mcp.mcp_harness import McpHarness

PROJECT = "P123"
SCOPE = f"project:{PROJECT}"
TOOLS = (
    "list_certified_schedules",
    "get_certified_schedule",
    "list_certified_activities",
    "list_certified_relationships",
)


@dataclass
class Seeded:
    h: McpHarness
    world: ScheduleWorld
    one: str
    two: str


def allow_only_the_four(actor: str, action: str, resource: str) -> None:
    """The test identity: the four certified actions and nothing else (not ``identity.py``)."""
    if action not in CERTIFIED_MCP_ACTIONS:
        raise Forbidden("closed")


def seeded(root: Path, authorize_hook: Any = allow_only_the_four) -> Seeded:
    """Two published snapshots: the first certified as baseline, the second as update."""
    harness = McpHarness.build(root, authorize_hook=authorize_hook)
    with harness.factory(False) as uow:  # the server's actor: an agent, role ``user``
        accounts.create_account(
            uow, username="triage", display_name="Triage", kind="agent", roles=["user"],
            password=None, by="svc:test",
        )  # fmt: skip
    world = ScheduleWorld(harness.db, root / "objects")
    world.define()
    one, two = world.two_weeks()
    world.publish(one)
    world.publish(two)
    world.certify(one, kind="baseline")
    world.certify(two, kind="update")
    return Seeded(harness, world, one, two)


@pytest.fixture
def env(tmp_path: Path) -> Iterator[Seeded]:
    seed = seeded(tmp_path)
    try:
        yield seed
    finally:
        seed.h.close()


def test_the_four_tools_are_listed_and_read_only(env: Seeded) -> None:
    tools = {t.name: t for t in asyncio.run(env.h.server.list_tools())}
    for name in TOOLS:
        annotations = tools[name].annotations
        assert annotations is not None
        assert annotations.read_only_hint is True
        assert annotations.destructive_hint is False


def test_each_tool_returns_the_rows_of_the_view_for_the_same_arguments(env: Seeded) -> None:
    with open_uow(env.h.db, readonly=True) as uow:
        conn = uow.conn()
        listed = certified.certified_list(conn, SCOPE, status="all")
        header = certified.certified_header(conn, SCOPE, "MAIN", 2)
        acts = certified.certified_activities(conn, SCOPE, "MAIN", 2, limit=2, offset=1)
        rels = certified.certified_relationships(conn, SCOPE, "MAIN", 2, limit=3)

    got = certified.CertifiedList.model_validate(
        env.h.structured("list_certified_schedules", project=PROJECT, status="all")
    )
    assert got == listed
    assert listed.total == 2
    got_header = certified.CertifiedScheduleView.model_validate(
        env.h.structured("get_certified_schedule", project=PROJECT, schedule="MAIN", number=2)
    )
    assert got_header == header
    got_acts = certified.ActivityTable.model_validate(
        env.h.structured(
            "list_certified_activities",
            project=PROJECT,
            schedule="MAIN",
            number=2,
            limit=2,
            offset=1,
        )
    )
    assert got_acts == acts
    got_rels = certified.RelationshipTable.model_validate(
        env.h.structured(
            "list_certified_relationships", project=PROJECT, schedule="MAIN", number=2, limit=3
        )
    )
    assert got_rels == rels


def test_an_agent_without_the_actions_is_refused_before_any_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    allowed: set[str] = set()

    def authorizer(actor: str, action: str, resource: str) -> None:
        if action not in allowed:
            raise Forbidden("closed")

    seed = seeded(tmp_path, authorizer)
    try:

        def no_read(*args: object, **kwargs: object) -> None:
            raise AssertionError("a refused call must not read the certified schedule")

        for name in (
            "certified_list",
            "certified_header",
            "certified_activities",
            "certified_relationships",
        ):
            monkeypatch.setattr(certified, name, no_read)
        calls: tuple[tuple[str, dict[str, Any]], ...] = (
            ("list_certified_schedules", {"project": PROJECT}),
            ("get_certified_schedule", {"project": PROJECT, "schedule": "MAIN", "number": 2}),
            (
                "list_certified_activities",
                {"project": PROJECT, "schedule": "MAIN", "number": 2},
            ),
            (
                "list_certified_relationships",
                {"project": PROJECT, "schedule": "MAIN", "number": 2},
            ),
        )
        for name, arguments in calls:
            with pytest.raises(ToolError, match="not allowed"):
                seed.h.call(name, **arguments)
        monkeypatch.undo()
        allowed.update(CERTIFIED_MCP_ACTIONS)
        assert seed.h.structured("list_certified_schedules", project=PROJECT)["total"] == 2
    finally:
        seed.h.close()


def test_the_refusals_are_one_text_for_another_project_an_unknown_schedule_and_number(
    env: Seeded,
) -> None:
    cases: tuple[tuple[str, dict[str, Any]], ...] = (
        ("list_certified_schedules", {"project": "P999", "schedule": "MAIN"}),
        ("list_certified_schedules", {"project": PROJECT, "schedule": "NOPE"}),
        ("get_certified_schedule", {"project": "P999", "schedule": "MAIN", "number": 2}),
        ("get_certified_schedule", {"project": PROJECT, "schedule": "NOPE", "number": 2}),
        ("get_certified_schedule", {"project": PROJECT, "schedule": "MAIN", "number": 99}),
        ("list_certified_activities", {"project": "P999", "schedule": "MAIN", "number": 2}),
        ("list_certified_relationships", {"project": PROJECT, "schedule": "NOPE", "number": 2}),
        ("list_certified_relationships", {"project": PROJECT, "schedule": "MAIN", "number": 99}),
    )
    for name, arguments in cases:
        with pytest.raises(ToolError) as refused:
            env.h.call(name, **arguments)
        assert str(refused.value) == f"Error executing tool {name}: {NOT_FOUND}", name


def test_a_limit_above_the_maximum_is_refused_not_clamped(env: Seeded) -> None:
    for name, extra in (
        ("list_certified_schedules", {}),
        ("list_certified_activities", {"schedule": "MAIN", "number": 2}),
        ("list_certified_relationships", {"schedule": "MAIN", "number": 2}),
    ):
        with pytest.raises(ToolError):
            env.h.call(name, project=PROJECT, limit=certified.MAX_ROWS + 1, **extra)
    listed = env.h.structured("list_certified_schedules", project=PROJECT, limit=certified.MAX_ROWS)
    assert listed["limit"] == certified.MAX_ROWS


def test_the_action_set_is_the_registered_names_with_the_mcp_prefix(env: Seeded) -> None:
    registered = {t.name for t in asyncio.run(env.h.server.list_tools()) if t.name in TOOLS}
    assert registered == set(TOOLS)
    assert CERTIFIED_MCP_ACTIONS == {f"mcp.{name}" for name in registered}
