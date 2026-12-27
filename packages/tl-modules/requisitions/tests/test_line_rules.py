"""Lines of a material requisition at raise and edit: quantity, unit (P2-REQ1 T01)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from tl_mod_materials.api import ItemFacts
from tl_mod_requisitions.errors import RequisitionRuleError
from tl_testkit.requisitions.req_world import World

QTY = "line 1: the quantity must be above zero, with at most 3 decimals, and at most 1000000000"
UNIT = "line 1: the unit is not the item's unit"


def body(item: str, qty: str = "4", uom: str = "EA") -> dict[str, Any]:
    return {
        "kind": "material",
        "subject": "Pipe",
        "lines": [{"item_id": item, "qty": qty, "uom": uom}],
    }


def lines_of(world: World) -> list[dict[str, Any]]:
    row = world.rows("SELECT lines_json FROM cur_requisitions_material_requisition")[0]
    return json.loads(row["lines_json"])


@pytest.fixture
def item(world: World, monkeypatch: pytest.MonkeyPatch) -> str:
    """An item whose project item says the unit is ``m``."""
    found = world.record("materials.ProjectItem", "ITEM-1")

    def facts(conn: Any, scope: str, ids: Any) -> dict[str, ItemFacts]:
        return {i: ItemFacts(code="ITEM-1", uom="m", consumable=False) for i in ids if i == found}

    monkeypatch.setattr("tl_mod_requisitions.handlers.requisitions.item_facts", facts)
    return found


@pytest.mark.parametrize("qty", ["0", "0.000", "1.0001", "1.0000", "1000000001"])
def test_a_quantity_that_cannot_be_issued_is_refused(world: World, item: str, qty: str) -> None:
    with pytest.raises(RequisitionRuleError) as caught:
        world.call("uma", "RaiseRequisition", requisition=body(item, qty=qty, uom="m"))
    assert str(caught.value) == QTY


def test_another_unit_is_refused(world: World, item: str) -> None:
    with pytest.raises(RequisitionRuleError) as caught:
        world.call("uma", "RaiseRequisition", requisition=body(item, uom="EA"))
    assert str(caught.value) == UNIT


def test_the_stored_unit_is_the_items_spelling(world: World, item: str) -> None:
    world.call("uma", "RaiseRequisition", requisition=body(item, qty="2.500", uom="M"))
    assert lines_of(world)[0]["uom"] == "m"


def test_an_edit_of_the_lines_has_the_same_rules(world: World, item: str) -> None:
    made = world.call("uma", "RaiseRequisition", requisition=body(item, uom="m"))
    rid = made.stream_id
    for qty, uom, text in (("0", "m", QTY), ("4", "EA", UNIT)):
        with pytest.raises(RequisitionRuleError) as caught:
            world.call(
                "uma",
                "EditRequisition",
                requisition=rid,
                expected_version=world.version(rid),
                lines=body(item, qty=qty, uom=uom)["lines"],
            )
        assert str(caught.value) == text


def test_an_item_with_no_project_row_keeps_its_unit(world: World) -> None:
    other = world.record("materials.ProjectItem", "ITEM-2")
    world.call("uma", "RaiseRequisition", requisition=body(other, uom="ea"))
    assert lines_of(world)[0]["uom"] == "ea"
