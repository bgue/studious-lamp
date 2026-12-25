"""``Item.ReconfigFlagged`` (P2-REGISTER S4b, D17): a revise of a value a live traveler's route
chose its steps from flags the item."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import pytest
from tl_adapters.db import open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core.kit.reads import list_register
from tl_core.services import idempotency
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_mod_techreg.handlers.imports import make_plan
from tl_mod_techreg.imports.mapping import parse_mapping
from tl_mod_techreg.module import spec
from tl_mod_techreg.reconfig import condition_inputs
from tl_mod_techreg.rules import package_of_item, route_of_type
from tl_testkit.kit.world import LEAD, SCOPE

from .s4b_world import PACK, Target, Views, pack_text, views_world

PWHT = "psets.weld.pwht_required"
FLAG = "Item.ReconfigFlagged"


@pytest.fixture
def world(new_db: Target) -> Iterator[Views]:
    with views_world(new_db()) as made:
        yield made


def flags(world: Views, item: str) -> list[dict[str, Any]]:
    found = world.rows(
        "SELECT payload FROM events WHERE stream_id = :i AND event_type = :t ORDER BY seq",
        i=item,
        t=FLAG,
    )
    return [
        json.loads(r["payload"]) if isinstance(r["payload"], str) else r["payload"] for r in found
    ]


def due(world: Views, item: str) -> bool:
    return bool(world.scalar("SELECT reconfig_due FROM cur_techreg_item WHERE id = :i", i=item))


def traveler_state(world: Views, traveler: str) -> list[list[dict[str, Any]]]:
    return [
        world.rows("SELECT * FROM cur_route_traveler WHERE id = :i", i=traveler),
        world.rows("SELECT * FROM cur_route_traveler_step WHERE traveler_id = :i", i=traveler),
        world.rows("SELECT * FROM cur_core_record WHERE id = :i", i=traveler),
    ]


def revise(world: Views, item: str, **values: Any) -> Any:
    return world.call("ReviseRegisterItem", item=item, revision="B", values={"weld": values})


def test_a_revise_of_pwht_required_flags_the_item_and_leaves_the_traveler(world: Views) -> None:
    weld = world.weld(pwht_required=False)
    traveler = world.traveler(weld)
    before = traveler_state(world, traveler)
    done = revise(world, weld, pwht_required=True)
    assert flags(world, weld) == [
        {"record_id": weld, "traveler_id": traveler, "inputs": [PWHT], "feed_policy": "none"}
    ]
    assert due(world, weld)
    assert traveler_state(world, traveler) == before
    assert done.version == world.version(weld)
    events = world.rows(
        "SELECT event_type, actor, source, correlation_id FROM events WHERE stream_id = :i "
        "ORDER BY seq",
        i=weld,
    )
    revised, flagged = [r for r in events if r["event_type"] in ("Item.Revised", FLAG)]
    assert {k: flagged[k] for k in ("actor", "source", "correlation_id")} == {
        k: revised[k] for k in ("actor", "source", "correlation_id")
    }


def test_the_flagged_item_is_in_the_reconfiguration_list(world: Views) -> None:
    flagged, other = world.weld(), world.weld()
    world.traveler(flagged)
    world.traveler(other)
    revise(world, flagged, pwht_required=True)
    assert listed(world) == [flagged]


def listed(world: Views) -> list[str]:
    kit = spec().kit
    assert kit is not None
    record = next(r for r in kit.records if r.name == "Item")
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        page = list_register(
            conn,
            record,
            SCOPE,
            today="2026-12-25",
            list_name="reconfiguration",
            viewer=cf.viewer_for_actor(conn, f"user:{LEAD}"),
        )
    return [str(row["id"]) for row in page.rows]


def test_a_change_of_a_value_no_when_reads_flags_nothing(world: Views) -> None:
    weld = world.weld()
    world.traveler(weld)
    revise(world, weld, schedule="80")
    assert flags(world, weld) == [] and not due(world, weld)


def test_an_item_without_a_traveler_is_not_flagged(world: Views) -> None:
    weld = world.weld()
    revise(world, weld, pwht_required=True)
    assert flags(world, weld) == [] and not due(world, weld)


def test_setting_a_value_directly_flags_nothing(world: Views) -> None:
    weld = world.weld()
    world.traveler(weld)
    with open_uow(world.db) as uow:
        handle_set_pset_values(
            uow,
            SetPsetValues(
                actor=f"user:{LEAD}",
                source="test",
                scope=SCOPE,
                stream_id=weld,
                expected_version=world.version(weld),
                pset="weld",
                layer="standard",
                values={"pwht_required": True},
            ),
        )
    assert flags(world, weld) == [] and not due(world, weld)


def test_an_import_row_that_changes_pwht_required_flags_the_item(world: Views) -> None:
    weld = world.weld()
    traveler = world.traveler(weld)
    key = world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=weld)
    mapping = {
        "name": "welds",
        "item_type": "piping.weld",
        "columns": [
            {"column": "Key", "to": "key"},
            {"column": "Rev", "to": "revision"},
            {"column": "Pwht", "to": PWHT, "type": "bool"},
        ],
    }
    rows = [{"line": 2, "cells": {"Key": key, "Rev": "C", "Pwht": "yes"}}]
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        with cf.use_viewer(cf.viewer_for_actor(conn, f"user:{LEAD}")):
            digest = make_plan(conn, SCOPE, PACK, parse_mapping(mapping), rows).plan.digest()
    done = world.call(
        "ApplyRegisterImport",
        pack=PACK,
        mapping=mapping,
        rows=rows,
        plan_digest=digest,
        run="s4b",
    )
    assert [f["traveler_id"] for f in flags(world, weld)] == [traveler]
    assert flags(world, weld)[0]["inputs"] == [PWHT] and due(world, weld)
    assert replayed_version(world, "ApplyRegisterImport", done) == done.version
    assert done.version == world.version(weld)


def test_a_rebuild_keeps_the_flag(world: Views) -> None:
    weld = world.weld()
    world.traveler(weld)
    revise(world, weld, pwht_required=True)
    live = world.rows("SELECT * FROM cur_techreg_item WHERE id = :i", i=weld)
    rebuild_projections(world.db)
    assert due(world, weld)
    assert world.rows("SELECT * FROM cur_techreg_item WHERE id = :i", i=weld) == live


def test_a_traveler_whose_route_is_retired_flags_every_changed_input(world: Views) -> None:
    weld = world.weld()
    traveler = world.traveler(weld)
    world.upgrade(pack_text())
    revise(world, weld, schedule="80")  # no ``when`` reads it, but none can be read
    assert flags(world, weld) == [
        {
            "record_id": weld,
            "traveler_id": traveler,
            "inputs": ["psets.weld.schedule", "revision"],
            "feed_policy": "none",
        }
    ]
    assert due(world, weld)


def replayed_version(world: Views, command: str, done: Any) -> int:
    """What a retry with the same idempotency key is told (``tl_core.services.idempotency``)."""
    replay = idempotency.Replay(command=command, result_ids=idempotency.result_ids_of(done))
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        viewer = cf.viewer_for_actor(conn, f"user:{LEAD}")
        return idempotency.replay_result(conn, replay, viewer).version


def test_a_replayed_revise_gives_the_version_of_the_first_reply(world: Views) -> None:
    weld = world.weld()
    world.traveler(weld)
    done = revise(world, weld, pwht_required=True)
    assert FLAG in [event.event_type for event in done.events]
    assert replayed_version(world, "ReviseRegisterItem", done) == done.version
    assert done.version == world.version(weld)


NESTED = (
    "{any: [{all: [{q: psets.weld.schedule, is: '80'}]}, "
    "{not: {q: psets.weld.pwht_required, is: false}}]}"
)


@pytest.mark.parametrize(("changed", "value"), [("schedule", "80"), ("pwht_required", True)])
def test_the_names_under_any_all_and_not_are_read(new_db: Target, changed: str, value: Any) -> None:
    content = pack_text(**{"{q: psets.weld.pwht_required, is: true}": NESTED})
    with views_world(new_db(), content) as world:
        doc = package_of_item(SCOPE, PACK)
        assert doc is not None
        found = route_of_type(doc, "piping.weld")
        assert found is not None and found[1] is not None
        assert condition_inputs(found[1]) == {
            "psets.weld.schedule",
            PWHT,
            "samples.rt",
        }
        weld = world.weld()
        world.traveler(weld)
        revise(world, weld, **{changed: value})
        assert flags(world, weld)[0]["inputs"] == [f"psets.weld.{changed}"]
