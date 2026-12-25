"""The roll-up of the confirmed steps under a parent (P2-REGISTER S4b)."""

from __future__ import annotations

import time
from collections.abc import Iterator

import pytest
from tl_adapters.db import is_postgres, open_uow
from tl_core import confidentiality as cf
from tl_core.services.errors import RecordNotFoundError
from tl_mod_assign.walk_world import count_statements
from tl_mod_route.subject_reads import live_step_states
from tl_mod_techreg import errors as e
from tl_mod_techreg import views
from tl_mod_techreg.views import StepCount, TypeRow, rollup
from tl_testkit.kit.world import OTHER_SCOPE, SCOPE

from .s4b_world import (
    AGENT,
    CONTROLLER,
    INTERNAL_READER,
    Target,
    Views,
    pack_text,
    views_world,
)


@pytest.fixture
def world(new_db: Target) -> Iterator[Views]:
    with views_world(new_db()) as made:
        yield made


def figures(row: TypeRow) -> dict[str, tuple[int, int]]:
    return {s.key: (s.confirmed, s.total) for s in row.steps}


def test_the_confirmed_steps_of_a_line_with_a_spool_level(world: Views) -> None:
    line, iso, welds = world.line_of(spool_welds=24, welds=24)
    with_pwht = world.weld(iso, pwht_required=True)
    # superseded and void items are out, their traveler and their confirmed work with them
    old, gone = world.weld(iso), world.weld(iso)
    world.confirm_step(world.traveler(old))
    world.call("SupersedeItem", item=old, reason="cut out")
    successor = str(world.scalar("SELECT superseded_by FROM cur_techreg_item WHERE id = :i", i=old))
    world.call("VoidItem", item=gone, reason="twice")
    for weld in [*welds[:12], *welds[-3:]]:
        world.traveler(weld)
    for weld in welds[:12]:
        traveler = world.scalar("SELECT id FROM cur_route_traveler WHERE subject_id = :i", i=weld)
        world.confirm_step(str(traveler))
    world.record_step(
        str(world.scalar("SELECT id FROM cur_route_traveler WHERE subject_id = :i", i=welds[-1]))
    )
    world.traveler(with_pwht)
    assert successor  # an Active weld, counted
    found = world.roll(line)
    assert (found.item_type, [r.item_type for r in found.rows]) == ("piping.line", ["piping.weld"])
    row = found.rows[0]
    assert (row.items, row.with_traveler) == (50, 16)
    # 48 welds, the pwht one and the successor; the 15 travelers without pwht exclude it, and every
    # traveler excludes nde (no sampling yet)
    assert figures(row) == {
        "fitup": (12, 50),
        "weld": (0, 50),
        "visual": (0, 50),
        "pwht": (0, 35),
        "nde": (0, 34),
    }
    assert row.steps[0] == StepCount("fitup", "Fit-up", 12, 50)


def test_retiring_the_pack_the_travelers_run_on_changes_no_figure(world: Views) -> None:
    line, _, welds = world.line_of(welds=3)
    world.confirm_step(world.traveler(welds[0]))
    world.verify_hold(world.traveler(welds[1]))
    before = world.roll(line)
    assert before.rows[0].with_traveler == 2
    world.upgrade(pack_text())
    assert world.roll(line) == before


def test_a_step_the_route_of_an_older_traveler_lacks_leaves_it_out_of_the_total(
    world: Views,
) -> None:
    line, _, welds = world.line_of(welds=3)
    world.traveler(welds[0])
    more = "      - {key: paint, name: Paint, instruction: Paint the joint., after: [visual]}\n"
    world.upgrade(pack_text(**{"      - key: pwht\n": more + "      - key: pwht\n"}))
    totals = figures(world.welds_row(line))
    assert totals["paint"] == (0, 2) and totals["fitup"] == (0, 3)


def test_travelers_read_in_parts_give_the_same_figures(
    world: Views, monkeypatch: pytest.MonkeyPatch
) -> None:
    line, _, welds = world.line_of(spool_welds=2, welds=3)
    for weld in welds[:4]:
        world.confirm_step(world.traveler(weld))
    whole = world.roll(line)
    monkeypatch.setattr(views, "BATCH", 2)
    monkeypatch.setattr(views, "TRAVELER_BATCH", 2)
    assert world.roll(line) == whole
    assert figures(whole.rows[0])["fitup"] == (4, 5)


def test_the_parent_may_be_a_spool_and_a_leaf_has_no_row(world: Views) -> None:
    _, iso, welds = world.line_of(spool_welds=2)
    spool = str(world.scalar("SELECT parent_id FROM cur_techreg_item WHERE id = :i", i=welds[0]))
    assert world.welds_row(spool).items == 2
    assert world.welds_row(iso).items == 2
    assert world.roll(welds[0]).rows == ()


@pytest.mark.parametrize("actor", [INTERNAL_READER, AGENT])
def test_a_restricted_iso_adds_nothing_to_the_line(world: Views, actor: str) -> None:
    line, _, welds = world.line_of(spool_welds=2, welds=2)
    world.confirm_step(world.traveler(welds[0]))
    world.verify_hold(world.traveler(welds[1]))
    before = world.roll(line, actor)
    iso = world.item("piping.iso", key="I-secret", parent_id=line)
    for weld in (world.weld(iso), world.weld(iso)):
        world.confirm_step(world.traveler(weld))
    world.weld(iso)  # no traveler
    assert world.welds_row(line, actor).items == 7  # internal: everyone counts it
    world.restrict(iso)
    assert world.roll(line, actor) == before
    assert world.welds_row(line, CONTROLLER).items == 7
    assert figures(world.welds_row(line, CONTROLLER))["fitup"] == (3, 7)
    with pytest.raises(RecordNotFoundError) as hidden:
        world.roll(iso, actor)
    with pytest.raises(RecordNotFoundError) as absent:
        world.roll("01J00000000000000000000000", actor)
    assert str(hidden.value) == str(absent.value) == e.MSG_ITEM
    assert world.roll(iso, CONTROLLER).rows[0].items == 3


def test_a_parent_of_another_project_answers_as_absent(world: Views) -> None:
    line, _, _ = world.line_of()
    with open_uow(world.db, readonly=True) as uow, pytest.raises(RecordNotFoundError) as caught:
        rollup(uow.conn(), OTHER_SCOPE, line)
    assert str(caught.value) == e.MSG_ITEM


def statements(world: Views, line: str) -> tuple[int, int]:
    """``(of the roll-up, of the travelers' read for the same welds)``."""
    welds = [
        r["id"]
        for r in world.rows("SELECT id FROM cur_techreg_item WHERE item_type = 'piping.weld'")
    ]
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        with cf.use_viewer(cf.viewer_for_actor(conn, INTERNAL_READER)):
            with count_statements(conn) as whole:
                rollup(conn, SCOPE, line)
            with count_statements(conn) as travelers:
                live_step_states(conn, welds)
    return len(whole), len(travelers)


def test_the_statements_do_not_grow_with_the_welds(world: Views) -> None:
    line, _, welds = world.line_of(spool_welds=1, welds=2)
    world.traveler(welds[0])
    few, route_few = statements(world, line)
    world.copy_weld(welds[0], 57)
    assert world.welds_row(line).items == 60
    many, route_many = statements(world, line)
    assert few == many and route_few == route_many
    assert many <= 8 + route_many


def test_no_statement_reads_items_or_travelers_without_the_class_filter(world: Views) -> None:
    """A traveler is hidden with its item (``SUBJECT_LINKS``), so no figure can show a read of the
    travelers that skips the filter: the statements themselves are looked at. The one read before
    the filter is the core's bounded count, which returns no row of a record."""
    line, _, welds = world.line_of(welds=1)
    world.verify_hold(world.traveler(welds[0]))
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        with cf.use_viewer(cf.viewer_for_actor(conn, INTERNAL_READER)):
            with count_statements(conn) as seen:
                rollup(conn, SCOPE, line)
    tables = ("cur_techreg_item", "cur_route_traveler", "cur_quality_inspection")
    reads = [q for q in seen if any(t in q for t in tables) and "AS k_rows" not in q]
    assert {t for t in tables for q in reads if t in q} == set(tables)
    assert [q for q in reads if "NOT IN (" not in q] == []


def test_two_thousand_welds_are_rolled_up_in_under_a_second(world: Views) -> None:
    line, _, welds = world.line_of(welds=1)
    world.confirm_step(world.traveler(welds[0]))
    world.copy_weld(welds[0], 1999)
    spent: list[float] = []
    found: list[TypeRow] = []
    for _ in range(3):
        start = time.perf_counter()
        found.append(world.welds_row(line))
        spent.append(time.perf_counter() - start)
    row = found[-1]
    assert (row.items, row.with_traveler) == (2000, 2000)
    assert figures(row)["fitup"] == (2000, 2000)
    print(f"rollup of 2000 welds: {min(spent):.3f} s")
    if not is_postgres(world.db):
        assert min(spent) < 1.0, spent
