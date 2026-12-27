"""The reference filter on the agent tools (P2-KIT-K1, G1): an ``agent_read`` register narrows by
the key of a referenced record, and a hidden key answers as an unknown one.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace

import pytest
import test_kit_tools as tools
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core.modules import use_modules
from tl_schema.kit.ir import FilterIR, Term
from tl_testkit.mcp.mcp_harness import ACTOR, McpHarness
from tl_testkit.scaffold.scaffold_world import World
from tl_testkit.subjects import fill_subjects

env = tools.env
world = tools.world
NEVER = "no-such-key"


@pytest.fixture
def by_reference() -> Iterator[None]:
    specs = []
    for spec in tools.open_to_agents(True):
        if spec.name == "scaffold":
            assert spec.kit is not None
            first, *rest = spec.kit.records
            more = (FilterIR("for_key", "For", "ref", (Term("typed", "for_record_id", "eq"),)),)
            first = replace(first, filters=(*first.filters, *more))
            spec = replace(spec, kit=replace(spec.kit, records=(first, *rest)))
        specs.append(spec)
    with use_modules(specs):
        yield


@pytest.mark.usefixtures("by_reference")
def test_an_agent_narrows_by_the_key(env: McpHarness, world: World) -> None:
    served = world.record("awp.IWP", "IWP-1")
    world.register()
    made = world.register(world.request(for_record_id=served))
    body = json.loads(tools.listed(env, filters={"for_key": "IWP-1"}))
    assert body["total"] == 1
    assert [r["key"] for r in body["rows"]] == [tools.key_of(world, made)]


@pytest.mark.usefixtures("by_reference")
@pytest.mark.parametrize("actor", [ACTOR, "user:vera"])
def test_a_hidden_key_answers_as_an_unknown_one(env: McpHarness, world: World, actor: str) -> None:
    made = world.register()
    secret = world.hidden_record()
    with open_uow(env.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_scaffold_scaffold SET for_record_id = :s WHERE id = :i"),
            {"s": secret, "i": made},
        )
        fill_subjects(uow.conn(), [made])
    hidden = tools.key_of(world, secret)
    said = tools.listed(env, actor, filters={"for_key": hidden})
    assert said == tools.listed(env, actor, filters={"for_key": NEVER})
    assert json.loads(said) == {"rows": [], "total": 0}
    cleared = tools.listed(env, "user:dora", filters={"for_key": hidden})
    assert json.loads(cleared)["total"] == 1
