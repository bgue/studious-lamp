"""ItemProjector: the seven events, the rebuild, and what the module keeps (P2-REGISTER S1)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from tl_adapters.db import open_uow, rebuild_projections
from tl_core.ledger import NewEvent
from tl_core.util import new_ulid
from tl_mod_techreg.names import ITEM, SAMPLE_TABLE
from tl_mod_techreg.testing import ItemWorld
from tl_testkit.quality.punch_world import SCOPE


def _append(world: ItemWorld, item: str, event_type: str, **payload: Any) -> str:
    with open_uow(world.db) as uow:
        version = int(
            uow.conn()
            .execute(text("SELECT version FROM cur_core_record WHERE id = :i"), {"i": item})
            .scalar_one()
        )
        done = uow.append(
            stream_id=item,
            stream_type=ITEM,
            scope=SCOPE,
            expected_version=version,
            events=[
                NewEvent(
                    event_type=event_type,
                    payload={"record_id": item, "feed_policy": "none", **payload},
                )
            ],
            actor="user:con",
            source="test",
            correlation_id=new_ulid(),
            causation_id=None,
        )
    return str(done.events[0].event_id)


def test_revised_moves_the_listed_columns_and_never_the_parent(world: ItemWorld) -> None:
    line = world.item("6-P-200", "piping.line")
    iso = world.item("200-1045-01", "piping.iso", line, revision="C", source_ref="rev C")
    _append(
        world, iso, "Item.Revised", revision="D", source_ref="rev D",
        changes={
            "credit_qty": ["1", "3"],
            "parent_id": [line, "other"],
            "key_status": ["ok", "violation"],
        },
    )  # fmt: skip
    row = world.item_row(iso)
    assert (row["revision"], row["source_ref"]) == ("D", "rev D")
    assert (row["credit_qty"], row["key_status"]) == ("3", "violation")
    assert row["parent_id"] == line  # a `parent_id` change is never applied


def test_superseded_flagged_voided_and_sample_selected(world: ItemWorld) -> None:
    line = world.item("6-P-200", "piping.line")
    iso = world.item("200-1045-01", "piping.iso", line)
    new = world.item("200-1045-01A", "piping.iso", line)
    _append(world, iso, "Item.Superseded", by_item_id=new, reason="key change")
    _append(
        world, iso, "Item.ReconfigFlagged", traveler_id=new_ulid(), inputs=["psets.weld.size_in"]
    )
    _append(world, iso, "Item.Voided", reason="test")
    first = _append(world, iso, "Item.SampleSelected", exam="rt", lot="J1", reason="random")
    second = _append(world, iso, "Item.SampleSelected", exam="rt", lot="J1", reason="penalty")
    _append(world, iso, "Item.SampleSelected", exam="ut", lot=None, reason="full")
    row = world.item_row(iso)
    assert row["superseded_by"] == new and row["reconfig_due"] in (1, True)
    samples = world.rows(f"SELECT * FROM {SAMPLE_TABLE} WHERE item_id = :i ORDER BY exam", i=iso)
    assert [(s["exam"], s["reason"], s["lot"]) for s in samples] == [
        ("rt", "penalty", "J1"),
        ("ut", "full", None),
    ]
    assert samples[0]["selected_by_event"] == second != first


def test_every_column_is_rebuilt_from_the_ledger(world: ItemWorld) -> None:
    line = world.item("6-P-200", "piping.line")
    iso = world.item("200-1045-01", "piping.iso", line, revision="C")
    world.set_class(iso, "restricted")
    _append(world, iso, "Item.Revised", revision="D", source_ref=None, changes={})
    _append(world, iso, "Item.SampleSelected", exam="mt", lot="L", reason="random")
    before = (
        world.rows("SELECT * FROM cur_techreg_item ORDER BY item_key"),
        world.rows("SELECT * FROM cur_techreg_sample"),
    )
    rebuild_projections(world.db)
    after = (
        world.rows("SELECT * FROM cur_techreg_item ORDER BY item_key"),
        world.rows("SELECT * FROM cur_techreg_sample"),
    )
    assert after == before


def test_last_seq_follows_the_items_own_events_only(world: ItemWorld) -> None:
    line = world.item("6-P-200", "piping.line")
    other = world.item("6-P-201", "piping.line")
    before = world.item_row(line)["last_seq"]
    _append(world, other, "Item.Voided", reason="test")
    assert world.item_row(line)["last_seq"] == before
    assert world.item_row(other)["last_seq"] > before


def test_the_table_holds_no_total_of_its_children(world: ItemWorld) -> None:
    wanted = {"children", "child_count", "total", "rollup", "sum_credit"}
    row = world.item_row(world.item("6-P-200", "piping.line"))
    assert not wanted & set(row)
