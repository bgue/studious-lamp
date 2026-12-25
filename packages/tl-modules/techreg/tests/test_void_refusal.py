"""``VoidItem`` refuses an item with confirmed work (P2-REGISTER S4b, R8)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.kit.errors import KitStateError
from tl_core.services.errors import RecordNotFoundError
from tl_mod_route.subject_reads import live_step_states
from tl_mod_techreg import errors as e

from .s4b_world import Target, Views, pack_text, views_world

MESSAGE = "the item has confirmed work; replace it instead"


@pytest.fixture
def world(new_db: Target) -> Iterator[Views]:
    with views_world(new_db()) as made:
        yield made


def void(world: Views, item: str) -> None:
    world.call("VoidItem", item=item, reason="entered twice")


def status(world: Views, item: str) -> str | None:
    return world.scalar("SELECT status FROM cur_core_record WHERE id = :i", i=item)


def refused(world: Views, item: str) -> None:
    before = world.event_count()
    with pytest.raises(KitStateError) as caught:
        void(world, item)
    assert str(caught.value) == MESSAGE == e.MSG_CONFIRMED_WORK
    assert world.event_count() == before


def test_a_confirmed_step_refuses_the_void_and_supersede_stays_allowed(world: Views) -> None:
    weld = world.weld()
    world.confirm_step(world.traveler(weld))
    refused(world, weld)
    world.call("SupersedeItem", item=weld, reason="cut out")
    assert status(world, weld) == "Superseded"


def test_a_verified_hold_refuses_the_void(world: Views) -> None:
    weld = world.weld()
    world.verify_hold(world.traveler(weld))
    refused(world, weld)


def test_retiring_the_pack_the_traveler_runs_on_does_not_open_the_void(world: Views) -> None:
    confirmed, held = world.weld(), world.weld()
    world.confirm_step(world.traveler(confirmed))
    world.verify_hold(world.traveler(held))
    world.upgrade(pack_text())
    with open_uow(world.db, readonly=True) as uow, cf.system_view():
        found = live_step_states(uow.conn(), [confirmed, held])
    assert [t.route for t in found.values()] == [None, None]  # the premise
    refused(world, confirmed)
    refused(world, held)


def test_work_that_cannot_be_read_refuses_the_void(world: Views) -> None:
    weld = world.weld()
    traveler = world.traveler(weld)
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_route_traveler SET steps_json = '[1]' WHERE id = :i"), {"i": traveler}
        )
    with pytest.raises(KitStateError) as caught:
        void(world, weld)
    assert str(caught.value) == e.MSG_WORK_UNREAD


def test_a_recorded_step_alone_does_not_refuse(world: Views) -> None:
    weld = world.weld()
    world.record_step(world.traveler(weld))
    void(world, weld)
    assert status(world, weld) == "Void"


def test_an_item_without_a_traveler_is_voided(world: Views) -> None:
    weld = world.weld()
    void(world, weld)
    assert status(world, weld) == "Void"


def test_a_hidden_item_answers_as_absent_before_its_work_is_read(world: Views) -> None:
    weld = world.weld()
    world.confirm_step(world.traveler(weld))
    world.restrict(weld)
    with pytest.raises(RecordNotFoundError) as hidden:
        void(world, weld)
    with pytest.raises(RecordNotFoundError) as absent:
        void(world, "01J00000000000000000000000")
    assert str(hidden.value) == str(absent.value) != MESSAGE
