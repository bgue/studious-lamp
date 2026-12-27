"""The fulfilment read of a material requisition (P2-REQ1 T02): lines, picks, the shortage key,
and what a reader of the lowest clearance never sees."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter
from sqlalchemy import event
from sqlalchemy.engine import Engine
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.services import queries
from tl_mod_materials import views as materials_views
from tl_mod_requisitions import views
from tl_testkit.requisitions.fulfil_world import CLEARED, FLANGE, Yard, restrict
from tl_testkit.requisitions.req_world import IWP, SCOPE, World

LINE = views.FulfilmentLine
PICK = views.FulfilmentPick
ITEM = "materials.ProjectItem"
LOT = "materials.StockLot"
LOCATION = "materials.InventoryLocation"
COST_CODE = "cost.CostCode"


@pytest.fixture
def yard(world: World, tmp_path: Path) -> Yard:
    return Yard(world, tmp_path / "objects")


def key_of(yard: Yard, record: str) -> str:
    return str(yard.world.rows("SELECT key FROM cur_core_record WHERE id = :i", i=record)[0]["key"])


def location_id(yard: Yard, code: str) -> str:
    found = yard.world.rows(
        "SELECT id FROM cur_materials_location WHERE scope = :s AND code = :c", s=SCOPE, c=code
    )
    return str(found[0]["id"])


def read(yard: Yard, rid: str, viewer: cf.Viewer = cf.LOWEST) -> views.RequisitionDetail:
    """The detail with its fulfilment, as an entry point builds it."""
    key = key_of(yard, rid)
    with open_uow(yard.world.db, readonly=True) as uow:
        detail = views.requisition_detail(uow.conn(), SCOPE, key, viewer=viewer)
        assert detail is not None
        return dataclasses.replace(detail, fulfilment=views.fulfilment(uow, detail, viewer=viewer))


def fulfilment(yard: Yard, rid: str, viewer: cf.Viewer = cf.LOWEST) -> views.Fulfilment:
    found = read(yard, rid, viewer).fulfilment
    assert found is not None
    return found


def body(detail: views.RequisitionDetail) -> str:
    return TypeAdapter(views.RequisitionDetail).dump_json(detail).decode()


def shortage_of(yard: Yard, rid: str) -> str:
    return key_of(yard, yard.open_constraints(rid)[0]["id"])


def test_quantity_text_drops_trailing_zeros() -> None:
    assert [views.quantity_text(v) for v in ("4.000", "2.500", "10", "0.000", "1000000000")] == [
        "4",
        "2.5",
        "10",
        "0",
        "1000000000",
    ]


def test_a_requested_requisition_shows_every_line_short(yard: Yard) -> None:
    rid = yard.raised((FLANGE, "8"), ("GSK", "2.5"))
    assert fulfilment(yard, rid) == views.Fulfilment(
        lines=[LINE(1, FLANGE, "EA", "8", "0", "8"), LINE(2, "GSK", "EA", "2.5", "0", "2.5")],
        picks=[],
        shortage=None,
    )


def test_a_partial_fulfil_shows_issued_short_picks_and_the_shortage_key(yard: Yard) -> None:
    lot = yard.lot("6")
    rid = yard.approved((FLANGE, "8"))
    yard.fulfil(rid)
    assert fulfilment(yard, rid) == views.Fulfilment(
        lines=[LINE(1, FLANGE, "EA", "8", "6", "2")],
        picks=[PICK(1, yard.mat.lot_key(lot), "LA", "6")],
        shortage=shortage_of(yard, rid),
    )


def test_two_fulfils_list_their_picks_in_order(yard: Yard) -> None:
    first = yard.lot("6", 2)
    rid = yard.approved((FLANGE, "10"), (FLANGE, "1"))
    yard.fulfil(rid)
    second = yard.lot("5", 9, location="LB")
    yard.fulfil(rid)
    found = fulfilment(yard, rid)
    a, b = yard.mat.lot_key(first), yard.mat.lot_key(second)
    assert found.picks == [PICK(1, a, "LA", "6"), PICK(1, b, "LB", "4"), PICK(2, b, "LB", "1")]
    assert [line.short for line in found.lines] == ["0", "0"]
    assert found.shortage is None  # cleared when nothing is short


def test_a_labour_requisition_has_no_fulfilment(world: World, yard: Yard) -> None:
    rid = world.raise_labor()
    assert read(yard, rid).fulfilment is None


def test_a_hidden_lot_drops_its_pick_and_no_count_says_so(
    yard: Yard, monkeypatch: pytest.MonkeyPatch
) -> None:
    first, second = yard.lot("6", 2), yard.lot("5", 9)
    rid = yard.approved((FLANGE, "8"))
    yard.fulfil(rid)
    keys = (yard.mat.lot_key(first), yard.mat.lot_key(second))
    restrict(yard.world, monkeypatch, [LOT], first)
    low = read(yard, rid)
    assert low.fulfilment is not None
    assert low.fulfilment.picks == [PICK(1, keys[1], "LA", "2")]
    assert low.fulfilment.lines == [LINE(1, FLANGE, "EA", "8", "8", "0")]
    assert keys[0] not in body(low) and first not in body(low)
    assert set(dataclasses.asdict(low.fulfilment)) == {
        "lines",
        "picks",
        "shortage",
        "from_location",
    }
    seen = fulfilment(yard, rid, CLEARED)
    assert seen.picks == [PICK(1, keys[0], "LA", "6"), PICK(1, keys[1], "LA", "2")]


def test_the_lot_key_is_filtered_even_when_the_history_is_not(
    yard: Yard, monkeypatch: pytest.MonkeyPatch
) -> None:
    lot = yard.lot("6")
    rid = yard.approved((FLANGE, "4"))
    yard.fulfil(rid)
    restrict(yard.world, monkeypatch, [LOT], lot)
    monkeypatch.setattr(queries, "redact_for_viewer", lambda conn, events: events)
    assert fulfilment(yard, rid).picks == []
    assert len(fulfilment(yard, rid, CLEARED).picks) == 1


def test_picks_come_from_the_history_and_never_from_movements(
    yard: Yard, monkeypatch: pytest.MonkeyPatch
) -> None:
    yard.lot("6")
    rid = yard.approved((FLANGE, "4"))
    yard.fulfil(rid)
    monkeypatch.setattr(views, "record_history", lambda uow, record_id: [])
    found = fulfilment(yard, rid)
    assert found.picks == [] and found.lines[0].issued == "4"


def test_a_hidden_location_drops_its_pick(yard: Yard, monkeypatch: pytest.MonkeyPatch) -> None:
    yard.lot("3", 2)
    second = yard.lot("5", 9, location="LB")
    rid = yard.approved((FLANGE, "8"))
    yard.fulfil(rid)
    restrict(yard.world, monkeypatch, [LOCATION], location_id(yard, "LA"))
    assert fulfilment(yard, rid).picks == [PICK(1, yard.mat.lot_key(second), "LB", "5")]
    assert [p.location for p in fulfilment(yard, rid, CLEARED).picks] == ["LA", "LB"]


def test_a_hidden_item_reads_not_available_and_keeps_its_quantities(
    yard: Yard, monkeypatch: pytest.MonkeyPatch
) -> None:
    yard.lot("6")
    rid = yard.approved((FLANGE, "8"))
    yard.fulfil(rid)
    restrict(yard.world, monkeypatch, [ITEM], yard.items[FLANGE])
    low = read(yard, rid)
    assert low.fulfilment is not None
    assert low.fulfilment.lines == [LINE(1, "not available", "EA", "8", "6", "2")]
    assert FLANGE not in json.dumps(dataclasses.asdict(low.fulfilment)["lines"])
    assert fulfilment(yard, rid, CLEARED).lines[0].item == FLANGE


def test_a_hidden_shortage_has_no_key(yard: Yard, monkeypatch: pytest.MonkeyPatch) -> None:
    yard.lot("6")
    rid = yard.approved((FLANGE, "8"))
    yard.fulfil(rid)
    key = shortage_of(yard, rid)
    # a constraint takes the class of its subject, so hiding the requisition hides the shortage
    restrict(yard.world, monkeypatch, ["requisitions.MaterialRequisition"], rid)
    with open_uow(yard.world.db, readonly=True) as uow:
        assert views.shortage_key(uow.conn(), SCOPE, rid) is None
        assert views.shortage_key(uow.conn(), SCOPE, rid, viewer=CLEARED) == key


def test_the_detail_holds_no_id_of_a_hidden_item_cost_code_or_location(
    yard: Yard, monkeypatch: pytest.MonkeyPatch
) -> None:
    yard.lot("6")
    code = yard.cost_code()
    place = location_id(yard, "LA")
    rid = yard.approved((FLANGE, "8", code), ("GSK", "1"), from_location=place)
    yard.fulfil(rid)
    item = yard.items[FLANGE]
    stored = read(yard, rid, CLEARED).fields
    restrict(yard.world, monkeypatch, [ITEM, COST_CODE, LOCATION], item, code, place)
    low = read(yard, rid)
    whole = body(low)
    for hidden in (item, code, place):
        assert hidden not in whole, hidden
    assert low.fields["from_location_id"] is None
    lines = json.loads(str(low.fields["lines_json"]))
    assert [(x["item_id"], x["cost_code_id"]) for x in lines] == [
        (None, None),
        (yard.items["GSK"], None),
    ]
    assert [(x["qty"], x["uom"], x["fulfilled_qty"]) for x in lines] == [
        ("8", "EA", "6.000"),
        ("1", "EA", "0.000"),
    ]
    assert read(yard, rid, CLEARED).fields == stored
    assert item in str(stored["lines_json"]) and stored["from_location_id"] == place


def test_the_item_code_is_filtered_even_when_the_detail_still_holds_the_id(
    yard: Yard, monkeypatch: pytest.MonkeyPatch
) -> None:
    rid = yard.raised((FLANGE, "8"))
    restrict(yard.world, monkeypatch, [ITEM], yard.items[FLANGE])
    cleared = read(yard, rid, CLEARED)
    with open_uow(yard.world.db, readonly=True) as uow:
        found = views.fulfilment(uow, cleared, viewer=cf.LOWEST)
    assert found is not None
    assert [line.item for line in found.lines] == ["not available"]


def test_picks_and_from_location_do_not_stop_at_the_location_views_limit(
    yard: Yard, monkeypatch: pytest.MonkeyPatch
) -> None:
    lot = yard.lot("6")
    rid = yard.approved((FLANGE, "4"), from_location=location_id(yard, "LA"))
    yard.fulfil(rid)
    monkeypatch.setattr(materials_views, "_limit", lambda limit: 1)  # a very large project
    found = fulfilment(yard, rid)
    assert found.picks == [PICK(1, yard.mat.lot_key(lot), "LA", "4")]
    assert found.from_location == "LA"


def test_a_hidden_from_location_reads_as_none_set(
    yard: Yard, monkeypatch: pytest.MonkeyPatch
) -> None:
    place = location_id(yard, "LA")
    named = yard.raised((FLANGE, "1"), from_location=place)
    bare = yard.raised((FLANGE, "1"))
    restrict(yard.world, monkeypatch, [LOCATION], place)
    low = fulfilment(yard, named)
    assert low.from_location is None and low == fulfilment(yard, bare)
    cleared = read(yard, named, CLEARED)  # the detail still holds the id: the key read filters too
    with open_uow(yard.world.db, readonly=True) as uow:
        found = views.fulfilment(uow, cleared, viewer=cf.LOWEST)
    assert found is not None and found.from_location is None
    assert fulfilment(yard, named, CLEARED).from_location == "LA"
    assert fulfilment(yard, bare).from_location is None


def test_no_lot_key_statement_is_sent_when_every_lot_is_hidden(
    yard: Yard, monkeypatch: pytest.MonkeyPatch
) -> None:
    lot = yard.lot("6")
    rid = yard.approved((FLANGE, "4"))
    yard.fulfil(rid)
    restrict(yard.world, monkeypatch, [LOT], lot)
    monkeypatch.setattr(queries, "redact_for_viewer", lambda conn, events: events)
    sent: list[str] = []

    def record(conn: Any, cursor: Any, statement: str, *rest: Any) -> None:
        sent.append(statement)

    event.listen(Engine, "before_cursor_execute", record)
    try:
        assert fulfilment(yard, rid).picks == []
    finally:
        event.remove(Engine, "before_cursor_execute", record)
    reads = [s for s in sent if s.startswith("SELECT id, key FROM cur_core_record")]
    assert len(reads) == 1  # the locations'; the lots had nothing to ask about


def test_the_location_is_filtered_even_when_the_history_is_not(
    yard: Yard, monkeypatch: pytest.MonkeyPatch
) -> None:
    yard.lot("6")
    rid = yard.approved((FLANGE, "4"))
    yard.fulfil(rid)
    restrict(yard.world, monkeypatch, [LOCATION], location_id(yard, "LA"))
    monkeypatch.setattr(queries, "redact_for_viewer", lambda conn, events: events)
    assert fulfilment(yard, rid).picks == []
    assert len(fulfilment(yard, rid, CLEARED).picks) == 1


def test_a_pick_whose_take_off_line_is_hidden_is_left_out(
    world: World, yard: Yard, monkeypatch: pytest.MonkeyPatch
) -> None:
    iwp = world.record(IWP, "IWP-1")
    lot = yard.lot("6")
    line = yard.mto("2", wp=iwp)
    yard.reserve(lot, "2", line)
    rid = yard.approved((FLANGE, "5"), for_record_id=iwp)
    yard.fulfil(rid)
    key = yard.mat.lot_key(lot)
    restrict(yard.world, monkeypatch, ["materials.MTOLine"], line)
    assert fulfilment(yard, rid).picks == [PICK(1, key, "LA", "3")]
    assert fulfilment(yard, rid, CLEARED).picks == [
        PICK(1, key, "LA", "2"),
        PICK(1, key, "LA", "3"),
    ]
