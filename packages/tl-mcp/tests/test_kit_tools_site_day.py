"""``list_register`` counts due and overdue from the site's day (P2-SITEFORMS-S14d round 2). The
clock is patched and the days are far from any day the test can run on."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import DbTarget, open_uow
from tl_core.modules import ModuleSpec, load_modules, use_modules
from tl_mcp.server import build_server
from tl_testkit.mcp.mcp_harness import ACTOR, McpHarness, grant_filing
from tl_testkit.scaffold.scaffold_world import World


def open_to_agents() -> list[ModuleSpec]:
    """The installed modules with the scaffold register open to agents."""
    made: list[ModuleSpec] = []
    for spec in load_modules():
        if spec.name == "scaffold":
            assert spec.kit is not None
            records = tuple(replace(r, agent_read=True) if r.slug else r for r in spec.kit.records)
            spec = replace(spec, kit=replace(spec.kit, records=records))
        made.append(spec)
    return made


@pytest.mark.parametrize(
    ("now", "due", "overdue"),
    [
        (datetime(2090, 1, 23, 2, tzinfo=UTC), 1, 0),  # Toronto 21:00 on the due day
        (datetime(2090, 1, 23, 12, tzinfo=UTC), 1, 1),
    ],
)
def test_the_tool_counts_from_the_site_day(
    tmp_path: Path,
    db: DbTarget,
    monkeypatch: pytest.MonkeyPatch,
    now: datetime,
    due: int,
    overdue: int,
) -> None:
    env = McpHarness.build(tmp_path, target=db)
    try:
        world = World(env.db)
        world.people()
        with open_uow(env.db) as uow:
            grant_filing(uow, ACTOR.partition(":")[2], projects=("project:P123",))
        world.standing_due("2090-01-22")
        monkeypatch.setattr("tl_core.kit.common.utcnow", lambda: now)

        def total(**more: Any) -> int:
            server = build_server(env.factory, actor=ACTOR)
            arguments = {"project": "P123", "register": "scaffolds", **more}
            result = asyncio.run(server.call_tool("list_register", arguments))
            return int(result.structured_content["total"])  # type: ignore[union-attr,index]

        with use_modules(open_to_agents()):
            assert total(filters={"overdue": "true"}) == overdue
            assert total(list_name="due") == due
    finally:
        env.close()
