"""The class of an item: copied from the parent at create, kept in the item's own stream (design
2.5, F7)."""

from __future__ import annotations

import pytest
from tl_adapters.db import open_uow, rebuild_projections
from tl_mod_techreg.classes import child_class, normal
from tl_mod_techreg.names import ITEM_TABLE
from tl_mod_techreg.testing import PACK, ItemWorld


def _classes(world: ItemWorld) -> dict[str, str | None]:
    rows = world.rows(f"SELECT item_key, class FROM {ITEM_TABLE}")
    return {r["item_key"]: r["class"] for r in rows}


def test_a_child_under_a_restricted_parent_is_restricted_and_created_says_so(
    world: ItemWorld,
) -> None:
    line = world.item("6-P-200", "piping.line")
    iso = world.item("200-1045-01", "piping.iso", line)
    world.set_class(iso, "restricted")
    weld = world.create("dora", item_type="piping.weld", pack=PACK, parent_id=iso)
    assert world.item_row(weld.stream_id)["class"] == "restricted"
    assert world.created_payload(weld.stream_id)["class"] == "restricted"
    with open_uow(world.db, readonly=True) as uow:
        assert child_class(uow.conn(), iso) == "restricted"
        assert child_class(uow.conn(), line) is None
        assert child_class(uow.conn(), weld.stream_id) == "restricted"


def test_a_child_under_an_internal_parent_is_internal(world: ItemWorld) -> None:
    line = world.item("6-P-200", "piping.line")
    iso = world.item("200-1045-01", "piping.iso", line)
    weld = world.create("uma", item_type="piping.weld", pack=PACK, parent_id=iso)
    assert world.item_row(weld.stream_id)["class"] is None
    assert world.created_payload(weld.stream_id)["class"] is None
    world.set_class(
        iso, "internal"
    )  # the column reads NULL for internal, whichever way it got there
    with open_uow(world.db, readonly=True) as uow:
        assert child_class(uow.conn(), iso) is None


def test_a_restricted_line_makes_restricted_isos_and_welds_to_the_bottom(world: ItemWorld) -> None:
    line = world.item("6-P-200", "piping.line")
    world.set_class(line, "restricted")
    iso = world.item("200-1045-01", "piping.iso", line, who="dora")
    weld = world.create("dora", item_type="piping.weld", pack=PACK, parent_id=iso)
    assert _classes(world) == {
        "6-P-200": "restricted",
        "200-1045-01": "restricted",
        weld.key: "restricted",
    }


def test_the_class_of_a_child_follows_its_own_stream_not_its_parent(world: ItemWorld) -> None:
    line = world.item("6-P-200", "piping.line")
    iso = world.item("200-1045-01", "piping.iso", line)
    world.set_class(iso, "restricted")
    weld = world.create("dora", item_type="piping.weld", pack=PACK, parent_id=iso).stream_id
    world.set_class(iso, "internal")  # lowering the parent leaves a child restricted by its own act
    assert _classes(world)["200-1045-01"] is None
    assert world.item_row(weld)["class"] == "restricted"


def test_a_rebuild_reproduces_every_class_from_the_item_streams(world: ItemWorld) -> None:
    line = world.item("6-P-200", "piping.line")
    iso = world.item("200-1045-01", "piping.iso", line)
    other = world.item("200-1045-02", "piping.iso", line)
    world.set_class(iso, "restricted")
    weld = world.create("dora", item_type="piping.weld", pack=PACK, parent_id=iso)
    world.set_class(other, "restricted")
    world.set_class(other, "internal")
    before = _classes(world)
    assert before["200-1045-01"] == "restricted" and weld.key in before
    assert before[weld.key] == "restricted" and before["200-1045-02"] is None
    rebuild_projections(world.db)
    assert _classes(world) == before


def test_only_internal_and_restricted_are_classes() -> None:
    assert (
        normal(None) is None and normal("internal") is None and normal("restricted") == "restricted"
    )
    with pytest.raises(ValueError):
        normal("privileged")


def test_the_class_of_a_missing_parent_is_an_error_not_internal(world: ItemWorld) -> None:
    with open_uow(world.db, readonly=True) as uow, pytest.raises(LookupError):
        child_class(uow.conn(), "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2")
