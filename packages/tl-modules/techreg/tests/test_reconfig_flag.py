"""A new traveler of an item clears ``reconfig_due`` (P2-REGISTER S9)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core.kit.reads import KitPage, list_register
from tl_core.ledger import Event
from tl_core.util import new_ulid
from tl_mod_assign import testing as rt
from tl_mod_route.names import TRAVELER_CREATED
from tl_mod_techreg.module import projectors, spec
from tl_mod_techreg.names import ITEM
from tl_mod_techreg.scan_card import provider
from tl_testkit.kit.world import LEAD, SCOPE

from .s4b_world import Target, Views, views_world

CHANGED = ("CHANGED - check before work", "caution")
NORMAL = ("ACTIVE", "neutral")


@pytest.fixture
def world(new_db: Target) -> Iterator[Views]:
    with views_world(new_db()) as made:
        yield made


def due(world: Views, item: str) -> bool:
    return bool(world.scalar("SELECT reconfig_due FROM cur_techreg_item WHERE id = :i", i=item))


def revise(world: Views, item: str, pwht: bool, revision: str = "B") -> None:
    values = {"weld": {"pwht_required": pwht}}
    world.call("ReviseRegisterItem", item=item, revision=revision, values=values)


def void(world: Views, traveler: str) -> None:
    world.call("VoidTraveler", who="ada", traveler_id=traveler, reason="revised")


def flagged_and_voided(world: Views, parent: str | None = None) -> str:
    weld = world.weld(parent)
    traveler = world.traveler(weld)
    revise(world, weld, True)
    void(world, traveler)
    assert due(world, weld)
    return weld


def listed(world: Views) -> KitPage:
    kit = spec().kit
    assert kit is not None
    record = next(r for r in kit.records if r.name == "Item")
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        return list_register(
            conn,
            record,
            SCOPE,
            today="2026-12-25",
            list_name="reconfiguration",
            viewer=cf.viewer_for_actor(conn, f"user:{LEAD}"),
        )


def banner(world: Views, item: str) -> tuple[str, str]:
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        viewer = cf.viewer_for_actor(conn, f"user:{LEAD}")
        card = provider().card(conn, item, viewer, datetime(2026, 12, 25, tzinfo=UTC))
    assert card is not None
    return card.banner, card.tone


def item_rows(world: Views) -> list[dict[str, Any]]:
    return world.rows("SELECT * FROM cur_techreg_item ORDER BY id")


def test_a_new_traveler_clears_the_flag_and_a_void_does_not(world: Views) -> None:
    weld = flagged_and_voided(world)
    assert [r["id"] for r in listed(world).rows] == [weld] and listed(world).total == 1
    assert banner(world, weld) == CHANGED
    world.traveler(weld)
    assert not due(world, weld)
    assert listed(world).rows == [] and listed(world).total == 0
    assert banner(world, weld) == NORMAL


def test_a_later_revise_on_a_condition_of_the_new_traveler_flags_again(world: Views) -> None:
    weld = flagged_and_voided(world)
    world.traveler(weld)
    assert not due(world, weld)
    revise(world, weld, False, "C")
    assert due(world, weld) and banner(world, weld) == CHANGED


def test_create_travelers_clears_the_flagged_items_it_reaches_only(world: Views) -> None:
    iso = world.iso()
    first, second = flagged_and_voided(world, iso), flagged_and_voided(world, iso)
    kept = world.weld(iso)  # it has a live traveler: none is made for it
    world.traveler(kept)
    revise(world, kept, True)
    elsewhere = flagged_and_voided(world)
    world.call("CreateTravelers", under=iso)
    assert [due(world, w) for w in (first, second, kept, elsewhere)] == [False, False, True, True]


def test_the_items_version_envelope_and_other_columns_stay(world: Views) -> None:
    weld = flagged_and_voided(world)

    def state() -> tuple[list[dict[str, Any]], dict[str, Any]]:
        envelope = world.rows("SELECT * FROM cur_core_record WHERE id = :i", i=weld)
        (row,) = world.rows("SELECT * FROM cur_techreg_item WHERE id = :i", i=weld)
        return envelope, row

    envelope, row = state()
    world.traveler(weld)
    after_envelope, after = state()
    assert after_envelope == envelope
    assert bool(row.pop("reconfig_due")) and not after.pop("reconfig_due")
    assert after == row


def test_a_rebuild_gives_the_rows_of_the_live_ledger(world: Views) -> None:
    cleared = flagged_and_voided(world)
    world.traveler(cleared)
    again = flagged_and_voided(world)
    world.traveler(again)
    revise(world, again, False, "C")  # set, clear, set
    live = item_rows(world)
    assert not due(world, cleared) and due(world, again)
    rebuild_projections(world.db)
    assert item_rows(world) == live
    rebuild_projections(world.db, types=[projectors()[0].name])
    assert item_rows(world) == live


def created(item: str, subject_type: str) -> Event:
    now = datetime(2026, 12, 25, tzinfo=UTC)
    return Event(
        event_type=TRAVELER_CREATED,
        payload={"subject_id": item, "subject_type": subject_type},
        effective_at=now,
        recorded_at=now,
        seq=1,
        event_id=new_ulid(),
        stream_id=new_ulid(),
        stream_type="route.Traveler",
        stream_version=2,
        scope=SCOPE,
        actor=f"user:{LEAD}",
        correlation_id=new_ulid(),
        causation_id=None,
        source="test",
        prev_hash=None,
        hash="0" * 64,
    )


@pytest.mark.parametrize(("subject_type", "stays"), [("awp.ScopeItem", True), (ITEM, False)])
def test_only_a_traveler_of_a_register_item_clears(
    world: Views, subject_type: str, stays: bool
) -> None:
    weld = flagged_and_voided(world)
    with open_uow(world.db) as uow:
        projectors()[0].apply(uow.conn(), created(weld, subject_type))
    assert due(world, weld) is stays


def test_a_traveler_of_a_scope_item_changes_no_register_row(
    new_db: Callable[[], DbTarget], tmp_path: Path
) -> None:
    with rt.provider(tmp_path):
        target = new_db()
        create_schema(target)
        world = rt.RtWorld(target)
        world.people()
        world.editions()
        before = world.rows("SELECT * FROM cur_techreg_item")
        assert world.traveler_row(world.traveler())["subject_type"] == "awp.ScopeItem"
        assert world.rows("SELECT * FROM cur_techreg_item") == before
