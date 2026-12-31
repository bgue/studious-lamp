"""A reconfigured traveler of an item clears ``reconfig_due`` (P2-RT2A S6a)."""

from __future__ import annotations

import json
from collections.abc import Iterator

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core.services.errors import UnsupportedRecordTypeError
from tl_mod_route.readiness import load_row
from tl_mod_route.reconfigure import Plan, plan
from tl_testkit.kit.world import LEAD

from .s4b_world import Target, Views, views_world
from .test_reconfig_flag import due, item_rows, revise


@pytest.fixture
def world(new_db: Target) -> Iterator[Views]:
    with views_world(new_db()) as made:
        yield made


def preview(world: Views, traveler: str) -> Plan:
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        with cf.use_viewer(cf.viewer_for_actor(conn, f"user:{LEAD}")):
            row = load_row(conn, traveler)
            assert row is not None
            return plan(conn, row, 1)


def reconfigure(world: Views, traveler: str, digest: str) -> None:
    world.call(
        "ReconfigureTraveler",
        who="ada",
        traveler_id=traveler,
        target_version=1,
        delta_hash=digest,
        reason="revised",
    )


def test_a_reconfigure_clears_the_flag_and_a_rebuild_agrees(world: Views) -> None:
    weld = world.weld()
    traveler = world.traveler(weld)
    revise(world, weld, True)
    assert due(world, weld)
    reconfigure(world, traveler, preview(world, traveler).delta_hash)
    assert not due(world, weld)
    live = item_rows(world)
    rebuild_projections(world.db)
    assert item_rows(world) == live


def test_a_missing_required_value_refuses_and_keeps_the_flag(world: Views) -> None:
    weld = world.weld()
    traveler = world.traveler(weld)
    revise(world, weld, True)
    digest = preview(world, traveler).delta_hash
    raw = world.scalar("SELECT psets_json FROM cur_core_record WHERE id = :i", i=weld)
    psets = json.loads(raw) if isinstance(raw, str) else raw
    assert psets["weld"].pop("size_in") is not None
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET psets_json = :v WHERE id = :i"),
            {"v": json.dumps(psets), "i": weld},
        )
    events = world.scalar("SELECT COUNT(*) FROM events")
    with pytest.raises(UnsupportedRecordTypeError, match=r"weld\.size_in"):
        reconfigure(world, traveler, digest)
    assert world.scalar("SELECT COUNT(*) FROM events") == events and due(world, weld)
