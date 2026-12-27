"""``views.stock`` by location walks only locations the viewer may read (P2-REQ1 T06, ADR-0016)."""

from __future__ import annotations

from test_picks import Yard, classes
from tl_adapters.db import open_uow
from tl_mod_materials import views
from tl_testkit.materials import acc_s3


def places(w: acc_s3.World, location: str, *, subtree: bool) -> list[str]:
    with open_uow(w.target, readonly=True) as uow:
        found = views.stock(uow.conn(), w.project, location=location, subtree=subtree)
    return [row.location for row in found]


def test_a_hidden_location_answers_as_a_missing_one(world3: acc_s3.World) -> None:
    y = Yard(world3)
    y.lot("3", 2)
    warehouse = world3.id_of("WH")
    assert places(world3, "WH", subtree=True) == ["LA"]
    with classes(world3, warehouse):
        for subtree in (False, True):
            assert places(world3, "WH", subtree=subtree) == places(
                world3, "NOPE", subtree=subtree
            )


def test_stock_is_not_reached_through_a_hidden_parent(world3: acc_s3.World) -> None:
    y = Yard(world3)
    y.lot("3", 2)
    warehouse = world3.id_of("WH")
    assert places(world3, "P1", subtree=True) == ["LA"]
    with classes(world3, warehouse):
        assert places(world3, "P1", subtree=True) == []
        assert places(world3, "LA", subtree=True) == ["LA"]
