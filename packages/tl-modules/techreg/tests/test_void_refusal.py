"""``VoidItem`` refuses an item with confirmed work (P2-REGISTER S4b, R8)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.kit.errors import KitStateError
from tl_core.services import queries
from tl_core.services.errors import RecordNotFoundError
from tl_mod_route.subject_reads import WorkEver, live_step_states, work_ever_confirmed
from tl_mod_techreg import errors as e

from .s4b_world import CONTROLLER, INTERNAL_READER, Target, Views, pack_text, views_world
from .test_travelers import NAME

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


def add_attempt(world: Views, traveler: str, cause: str, key: str = "fitup") -> None:
    world.call("AddStep", who="ada", traveler_id=traveler, step_key=key, cause_ref=cause)


def void_traveler(world: Views, traveler: str) -> None:
    world.call("VoidTraveler", who="ada", traveler_id=traveler, reason="wrong route")


def test_another_attempt_of_a_confirmed_step_does_not_open_the_void(world: Views) -> None:
    weld = world.weld()
    traveler = world.traveler(weld)
    world.confirm_step(traveler)
    add_attempt(world, traveler, weld)
    refused(world, weld)


@pytest.mark.parametrize("work", ["step", "hold"])
def test_voiding_the_traveler_does_not_open_the_void(world: Views, work: str) -> None:
    weld = world.weld()
    traveler = world.traveler(weld)
    if work == "step":
        world.confirm_step(traveler)
    else:
        world.verify_hold(traveler)
    void_traveler(world, traveler)
    refused(world, weld)
    void_traveler(world, world.traveler(weld))  # a second traveler with no work changes nothing
    refused(world, weld)


def test_a_voided_traveler_with_no_confirmed_work_does_not_refuse(world: Views) -> None:
    weld = world.weld()
    traveler = world.traveler(weld)
    world.record_step(traveler)
    void_traveler(world, traveler)
    void(world, weld)
    assert status(world, weld) == "Void"


def test_a_voided_traveler_that_cannot_be_read_refuses_the_void(world: Views) -> None:
    weld = world.weld()
    traveler = world.traveler(weld)
    void_traveler(world, traveler)
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_route_traveler SET steps_json = '[1]' WHERE id = :i"), {"i": traveler}
        )
    with pytest.raises(KitStateError) as caught:
        void(world, weld)
    assert str(caught.value) == e.MSG_WORK_UNREAD


def test_a_traveler_the_viewer_may_not_read_changes_nothing(world: Views) -> None:
    """A traveler's class is its item's, so both are restricted; the read leaves it out."""
    weld = world.weld()
    traveler = world.traveler(weld)
    world.confirm_step(traveler)
    void_traveler(world, traveler)
    world.restrict(weld)
    with open_uow(world.db, readonly=True) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), INTERNAL_READER)):
            assert work_ever_confirmed(uow.conn(), weld) == WorkEver(False, True)
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), CONTROLLER)):
            assert work_ever_confirmed(uow.conn(), weld) == WorkEver(True, True)


def test_a_cause_restricted_later_hides_the_event_that_names_it(world: Views) -> None:
    weld, cause = world.weld(), world.weld()
    traveler = world.traveler(weld)
    world.confirm_step(traveler)
    add_attempt(world, traveler, cause)

    def history(actor: str) -> list[str]:
        with open_uow(world.db, readonly=True) as uow:
            with cf.use_viewer(cf.viewer_for_actor(uow.conn(), actor)):
                return [x.event_type for x in queries.record_history(uow, traveler)]

    assert "Step.Added" in history(INTERNAL_READER)
    world.restrict(cause)
    low = history(INTERNAL_READER)
    assert "Step.Added" not in low and "Step.Confirmed" in low
    assert "Step.Added" in history(CONTROLLER)


def test_a_traveler_is_voided_after_its_pack_version_is_retired(world: Views) -> None:
    weld = world.weld()
    traveler = world.traveler(weld)
    world.upgrade(pack_text())
    with open_uow(world.db, readonly=True) as uow, cf.system_view():
        assert live_step_states(uow.conn(), [weld])[weld].route is None  # the premise
    void_traveler(world, traveler)
    again = world.traveler(weld, route_package=f"{NAME}@1.2.0")
    assert again != traveler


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
