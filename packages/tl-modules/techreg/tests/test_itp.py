"""The inspection and test plan of an item type (P2-REGISTER S4b)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from tl_adapters.db import open_uow
from tl_core.services.errors import RecordNotFoundError
from tl_mod_techreg import errors as e
from tl_mod_techreg.views import ItpRow, itp
from tl_testkit.kit.world import OTHER_SCOPE, SCOPE

from .s4b_world import PACK, Target, Views, views_world


@pytest.fixture
def world(new_db: Target) -> Iterator[Views]:
    with views_world(new_db()) as made:
        yield made


def plan(world: Views, item_type: str, scope: str = SCOPE) -> tuple[ItpRow, ...]:
    with open_uow(world.db, readonly=True) as uow:
        return itp(uow.conn(), scope, PACK, item_type)


def test_the_plan_is_the_inspection_steps_of_the_route(world: Views) -> None:
    # pwht has no inspection, and the design's nde step has none either: not listed (Q21)
    assert plan(world, "piping.weld") == (
        ItpRow("visual", "Visual inspection", "hold", "contractor", "weld-visual"),
    )


def test_a_type_without_a_route_has_an_empty_plan(world: Views) -> None:
    assert plan(world, "piping.line") == ()


@pytest.mark.parametrize(
    ("item_type", "scope"), [("piping.valve", SCOPE), ("piping.weld", OTHER_SCOPE)]
)
def test_an_unknown_type_and_an_unadopted_pack_are_refused(
    world: Views, item_type: str, scope: str
) -> None:
    with pytest.raises(RecordNotFoundError) as caught:
        plan(world, item_type, scope)
    assert str(caught.value) == e.MSG_ITEM_TYPE
