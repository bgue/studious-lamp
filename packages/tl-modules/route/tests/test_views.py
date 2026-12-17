"""The read views of travelers (P2-RT1 S4): order, filters, totals before the limit, effective step
states, the statement bound, and a traveler hidden with its scope item (real filter)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import DbTarget, open_uow
from tl_core import confidentiality as cf
from tl_mod_assign.testing import PACKAGE, RtWorld, write_package
from tl_mod_assign.walk_world import (
    MAY_READ_SECRET,
    MISSING_KEY,
    READERS,
    SECRET_WORD,
    WalkWorld,
    count_statements,
)
from tl_mod_route import views
from tl_testkit.quality.punch_world import SCOPE


@pytest.fixture
def walk(db: DbTarget, monkeypatch: pytest.MonkeyPatch) -> WalkWorld:
    """Two scope items and what hangs on them; the second is restricted (the real filter)."""
    w = WalkWorld(db)
    w.people()
    w.editions()
    w.build()
    w.classify(monkeypatch)
    return w


def key_of(world: RtWorld, record: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


def read(world: RtWorld, fn: Callable[..., Any], *args: Any, **kw: Any) -> Any:
    with open_uow(world.db, readonly=True) as uow:
        return fn(uow.conn(), SCOPE, *args, **kw)


# --- the list ------------------------------------------------------------------------------------


def test_the_list_is_ordered_by_key_and_counts_before_the_limit(world: RtWorld) -> None:
    made = [world.traveler() for _ in range(3)]
    keys = sorted(key_of(world, m) for m in made)
    page = read(world, views.traveler_list)
    assert [r.key for r in page.rows] == keys and page.total == 3
    short = read(world, views.traveler_list, limit=2)
    assert [r.key for r in short.rows] == keys[:2] and short.total == 3
    assert len(read(world, views.traveler_list, limit=0).rows) == 1  # clamped up to one
    assert len(read(world, views.traveler_list, limit=-7).rows) == 1
    assert len(read(world, views.traveler_list, limit=10**9).rows) == 3  # and down to the cap


def test_the_limit_is_clamped_to_the_cap(world: RtWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    for _ in range(3):
        world.traveler()
    monkeypatch.setattr(views, "MAX_LIMIT", 2)
    page = read(world, views.traveler_list, limit=500)
    assert len(page.rows) == 2 and page.total == 3


def test_the_list_filters_by_state_and_by_subject_key(world: RtWorld) -> None:
    first = world.traveler()
    second = world.traveler()
    world.step("rob", first, "formwork")
    states = {r.id: r.state for r in read(world, views.traveler_list).rows}
    assert states == {first: world.state_of(first, "Open"), second: "Open"}
    assert states[first] != "Open"  # the first fact started it
    open_only = read(world, views.traveler_list, state="Open")
    assert [r.id for r in open_only.rows] == [second] and open_only.total == 1
    started = read(world, views.traveler_list, state=states[first])
    assert [r.id for r in started.rows] == [first]
    none = read(world, views.traveler_list, state="Complete")
    assert none.rows == [] and none.total == 0
    subject = world.traveler_row(second)["subject_id"]
    found = read(world, views.traveler_list, subject_key=key_of(world, subject))
    assert [r.id for r in found.rows] == [second] and found.total == 1
    assert read(world, views.traveler_list, subject_key="nope").total == 0
    with pytest.raises(ValueError, match="unknown traveler state"):
        read(world, views.traveler_list, state="Dancing")


def test_a_row_names_the_subject_the_route_and_the_step_counts(world: RtWorld) -> None:
    traveler = world.traveler()
    item = world.traveler_row(traveler)["subject_id"]
    (row,) = read(world, views.traveler_list).rows
    assert row.id == traveler and "-TRV-" in row.key
    assert row.subject_id == item and row.subject_key == key_of(world, item)
    assert row.subject_title == "Slab pour"
    assert (row.route_id, row.route_version, row.route_package) == ("concrete-pour", 1, PACKAGE)
    assert row.state == "Open" and row.location_ref is None
    assert (row.steps_total, row.steps_confirmed) == (6, 0)  # the cold weather step is left out
    world.step("rob", traveler, "formwork")
    world.call(
        "con",
        "ConfirmStep",
        traveler_id=traveler,
        step_key="formwork",
        attempt=1,
        seen_fact_event_ids=world.fact_ids(traveler, "formwork"),
    )
    (after,) = read(world, views.traveler_list).rows
    assert (after.steps_total, after.steps_confirmed) == (6, 1)
    cold = world.traveler(item=world.scope_item(cold=True))
    found = {r.id: r for r in read(world, views.traveler_list).rows}
    assert found[cold].steps_total == 7


# --- the detail ----------------------------------------------------------------------------------


def test_the_detail_gives_the_steps_in_file_order_with_their_effective_state(
    world: RtWorld,
) -> None:
    traveler = world.traveler()
    detail = read(world, views.traveler_detail, key_of(world, traveler))
    assert [s.step_key for s in detail.steps] == [
        "formwork",
        "rebar",
        "embeds",
        "client-hold",
        "pour",
        "cure",
    ]
    assert [s.state for s in detail.steps] == [
        "ready",
        "ready",
        "ready",
        "ready",  # a gate with nothing before it is ready; its inspection does the step
        "not_ready",
        "not_ready",
    ]
    first = detail.steps[0]
    assert first.name == "Formwork" and first.instruction.startswith("Erect the formwork")
    assert first.attempt == 1 and first.recorders == 0 and first.done_at is None
    assert detail.steps[3].inspection_key is not None and "-INS-" in detail.steps[3].inspection_key
    pour = detail.steps[4]
    assert (pour.unit, pour.quantity_planned, pour.quantity) == ("m3", "12", None)
    assert (
        detail.route_package == PACKAGE
        and detail.route_hash == world.traveler_row(traveler)["route_hash"]
    )
    assert detail.version == int(
        world.scalar("SELECT version FROM cur_core_record WHERE id = :i", i=traveler)
    )
    assert detail.row.id == traveler and detail.row.steps_total == 6


def test_a_recorded_step_shows_its_facts_and_a_gate_follows_its_inspection(
    world: RtWorld,
) -> None:
    traveler = world.ready_pour()
    key = key_of(world, traveler)
    world.step("rob", traveler, "formwork")
    world.step("ria", traveler, "formwork", quantity=None)
    steps = {s.step_key: s for s in read(world, views.traveler_detail, key).steps}
    assert steps["formwork"].state == "done" and steps["formwork"].recorders == 2
    assert steps["formwork"].done_at is not None and steps["formwork"].disagrees is False
    assert steps["client-hold"].state == "confirmed" and steps["pour"].state == "ready"
    world.step("rob", traveler, "pour", **world.pour_values())
    pour = {s.step_key: s for s in read(world, views.traveler_detail, key).steps}["pour"]
    assert pour.state == "done" and pour.quantity == "12" and pour.recorders == 1


def test_a_held_step_and_a_blocked_traveler_show_their_state(world: RtWorld) -> None:
    traveler = world.traveler()
    key = key_of(world, traveler)
    world.call("rob", "HoldStep", traveler_id=traveler, step_key="rebar", reason="Wrong grade")
    steps = {s.step_key: s for s in read(world, views.traveler_detail, key).steps}
    assert steps["rebar"].state == "held" and steps["rebar"].held_reason == "Wrong grade"
    assert steps["formwork"].state == "ready"
    world.block(traveler)
    blocked = {s.step_key: s for s in read(world, views.traveler_detail, key).steps}
    assert blocked["formwork"].state == "not_ready" and blocked["rebar"].state == "held"


def test_a_refused_confirmation_shows_the_reason_and_the_next_attempt(world: RtWorld) -> None:
    traveler = world.traveler()
    world.step("rob", traveler, "formwork")
    world.call(
        "con",
        "RefuseStep",
        traveler_id=traveler,
        step_key="formwork",
        attempt=1,
        reason="Out of plumb",
    )
    step = read(world, views.traveler_detail, key_of(world, traveler)).steps[0]
    assert (step.attempt, step.state, step.refused_reason) == (2, "ready", None)


def test_the_assignment_of_a_step_shows_by_key(world: RtWorld) -> None:
    traveler = world.traveler()
    made = world.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:rob",
        window_start="2026-12-02",
        window_end="2026-12-03",
        lines=[{"kind": "step", "traveler_id": traveler, "step_key": "formwork"}],
    )
    world.call("rob", "AcceptAssignment", assignment_id=made.stream_id)
    world.step("rob", traveler, "formwork", assignment_id=made.stream_id)
    steps = read(world, views.traveler_detail, key_of(world, traveler)).steps
    assert steps[0].assignment_key == made.key and steps[1].assignment_key is None


def test_next_ready_step_is_the_first_ready_one_in_file_order(world: RtWorld) -> None:
    traveler = world.traveler()
    key = key_of(world, traveler)
    assert read(world, views.next_ready_step, key).step_key == "formwork"
    world.step("rob", traveler, "formwork")
    assert read(world, views.next_ready_step, key).step_key == "rebar"
    world.call("rob", "HoldStep", traveler_id=traveler, step_key="rebar", reason="Wrong grade")
    assert read(world, views.next_ready_step, key).step_key == "embeds"
    world.step("rob", traveler, "embeds")
    assert read(world, views.next_ready_step, key).step_key == "client-hold"
    world.verify_gate(traveler)
    assert read(world, views.next_ready_step, key).step_key == "pour"


def test_another_project_and_a_missing_key_answer_none(world: RtWorld) -> None:
    traveler = world.traveler()
    key = key_of(world, traveler)
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        assert views.traveler_detail(conn, "project:P999", key) is None
        assert views.next_ready_step(conn, "project:P999", key) is None
        assert views.traveler_list(conn, "project:P999").total == 0
        assert views.traveler_detail(conn, SCOPE, MISSING_KEY) is None
        assert views.next_ready_step(conn, SCOPE, MISSING_KEY) is None


def test_a_traveler_whose_route_changed_still_reads_with_its_stored_states(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.traveler()
    world.step("rob", traveler, "formwork")
    write_package(schema_dir, evidence={"form": "other-form", "version": 1})
    steps = read(world, views.traveler_detail, key_of(world, traveler)).steps
    assert [s.step_key for s in steps][:2] == ["formwork", "rebar"]
    assert steps[0].name == "formwork" and steps[0].state == "done"
    assert steps[1].state == "not_ready"  # without the route nothing is computed ready


# --- the statement bound -------------------------------------------------------------------------


def test_a_call_asks_a_fixed_number_of_statements_whatever_the_page(world: RtWorld) -> None:
    for _ in range(4):
        world.verify_gate(world.traveler())
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        with count_statements(conn) as seen:
            page = views.traveler_list(conn, SCOPE)
        assert len(page.rows) == 4 and len(seen) <= 5
        with count_statements(conn) as seen:
            views.traveler_detail(conn, SCOPE, page.rows[0].key)
        assert len(seen) <= 5
        with count_statements(conn) as seen:
            views.next_ready_step(conn, SCOPE, page.rows[0].key)
        assert len(seen) <= 5
        with count_statements(conn) as seen:  # a hidden-filter reader asks the same number
            views.traveler_list(conn, SCOPE, viewer=cf.LOWEST)
        assert len(seen) <= 5


# --- hidden with the scope item (the real filter) ------------------------------------------------


def test_a_traveler_on_a_restricted_item_is_read_by_the_readers_who_may_read_the_item(
    walk: WalkWorld,
) -> None:
    secret_key = key_of(walk, walk.secret_traveler)
    open_key = key_of(walk, walk.open_traveler)
    for reader in READERS:
        may = reader in MAY_READ_SECRET
        page = walk.read(reader, views.traveler_list)
        assert [r.key for r in page.rows] == sorted([open_key, secret_key] if may else [open_key])
        assert page.total == len(page.rows)
        assert (walk.read(reader, views.traveler_detail, secret_key) is not None) is may
        assert walk.read(reader, views.traveler_detail, open_key) is not None
        assert (walk.read(reader, views.next_ready_step, secret_key) is not None) is may
        assert walk.read(reader, views.next_ready_step, open_key) is not None


@pytest.mark.parametrize("reader", [r for r in READERS if r not in MAY_READ_SECRET])
def test_a_hidden_traveler_answers_as_a_missing_one_on_every_read(
    walk: WalkWorld, reader: str
) -> None:
    secret_key = key_of(walk, walk.secret_traveler)
    for fn in (views.traveler_detail, views.next_ready_step):
        assert walk.read(reader, fn, secret_key) == walk.read(reader, fn, MISSING_KEY) is None
    page = walk.read(reader, views.traveler_list)
    assert walk.secret_traveler not in {r.id for r in page.rows}
    assert walk.read(reader, views.traveler_list, state="Open").total == 1
    assert (
        walk.read(reader, views.traveler_list, subject_key=key_of(walk, walk.secret_item)).total
        == 0
    )
    # nothing the reader gets holds the restricted item's words
    assert SECRET_WORD not in repr(page)
    assert walk.secret_item not in repr(page) and secret_key not in repr(page)


def test_the_total_and_the_page_agree_for_a_reader_who_hides_some(walk: WalkWorld) -> None:
    for _ in range(3):  # three more open travelers around the hidden one
        walk.open_traveler_on_new_item()
    page = walk.read("user", views.traveler_list, limit=2)
    assert (len(page.rows), page.total) == (2, 4)  # the hidden one is not counted, and no gap
    full = walk.read("user", views.traveler_list)
    assert page.rows == full.rows[:2] and full.total == 4
    assert walk.read("controller", views.traveler_list).total == 5
