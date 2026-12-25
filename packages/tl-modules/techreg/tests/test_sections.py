"""The roll-up and the inspection and test plan on an item's record read (P2-REGISTER T05)."""

from __future__ import annotations

import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from tl_adapters.db import is_postgres, open_uow
from tl_core import confidentiality as cf
from tl_core.kit import reads
from tl_core.kit.registry import Register, find_register
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_mod_techreg.sections import (
    ITP_COLUMNS,
    ITP_HEADING,
    ROLLUP_COLUMNS,
    ROLLUP_HEADING,
    ROLLUP_NOTE,
)
from tl_testkit.kit.world import SCOPE
from tl_tui import kit_ui
from tl_tui.display import Labels
from tl_tui.layout import Prop

from .s4b_world import INTERNAL_READER, Target, Views, views_world

FIXTURES = Path(__file__).resolve().parents[4] / "schema" / "fixtures"


@pytest.fixture
def world(new_db: Target) -> Iterator[Views]:
    with views_world(new_db()) as made:
        yield made


def register() -> Register:
    found = find_register("technical-items")
    assert found is not None
    return found


def key_of(world: Views, item: str) -> str:
    return str(world.scalar("SELECT item_key FROM cur_techreg_item WHERE id = :i", i=item))


def detail(world: Views, item: str) -> reads.KitDetail:
    reg = register()
    with open_uow(world.db, readonly=True) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), INTERNAL_READER)
        found = reads.read_register(
            uow.conn(), reg.kit, reg.record, SCOPE, key_of(world, item), viewer=viewer
        )
    assert found is not None
    return found


def section(found: reads.KitDetail, name: str) -> reads.KitSection | None:
    return next((s for s in found.sections if s.name == name), None)


def shown(found: reads.KitDetail) -> str:
    return repr(found.sections)


def test_a_line_with_an_iso_and_a_spool_gives_the_figures_by_type_and_step(world: Views) -> None:
    line, _, welds = world.line_of(spool_welds=2, welds=2)
    world.confirm_step(world.traveler(welds[0]))
    found = detail(world, line)
    assert [s.name for s in found.sections] == ["rollup"]
    rollup = found.sections[0]
    assert (rollup.heading, rollup.note) == (ROLLUP_HEADING, ROLLUP_NOTE)
    assert rollup.columns == ROLLUP_COLUMNS
    assert rollup.rows[0] == ("Weld", "4", "1", "Fit-up", "1 of 4")
    names = ["Fit-up", "Weld", "Visual inspection", "Post-weld heat treatment", "Radiography"]
    assert [r[3] for r in rollup.rows] == names
    assert "techreg" not in shown(found)


def test_a_weld_has_the_plan_and_no_roll_up(world: Views) -> None:
    _, _, (weld,) = world.line_of(welds=1)
    found = detail(world, weld)
    assert [s.name for s in found.sections] == ["itp"]
    plan = found.sections[0]
    assert (plan.heading, plan.note, plan.columns) == (ITP_HEADING, "", ITP_COLUMNS)
    assert plan.rows == (("Visual inspection", "hold", "contractor", "weld-visual"),)
    assert "techreg" not in shown(found)


def test_an_iso_with_nothing_under_it_has_neither(world: Views) -> None:
    line, iso, _ = world.line_of()
    assert detail(world, iso).sections == ()
    assert detail(world, line).sections == ()


def test_without_a_pack_in_force_the_record_still_reads(world: Views) -> None:
    line, _, (weld,) = world.line_of(welds=1)
    with use_provider(DirectorySchemaProvider(FIXTURES)):
        for item in (line, weld):
            found = detail(world, item)
            assert found.sections == ()
            assert found.row["key"]


def test_the_flag_shows_yes_in_the_detail_and_in_the_list(world: Views) -> None:
    _, _, (weld,) = world.line_of(welds=1)
    with open_uow(world.db) as uow:
        uow.conn().exec_driver_sql(
            f"UPDATE cur_techreg_item SET reconfig_due = TRUE WHERE id = '{weld}'"
        )
    page = kit_ui.page(register(), detail(world, weld), Labels(people={}), technical=False)
    flags = [
        i.value
        for s in page.sections
        for i in s.items
        if isinstance(i, Prop) and i.label == "Reconfiguration due"
    ]
    assert flags == ["yes"] or flags == ["Yes"]
    with open_uow(world.db, readonly=True) as uow:
        listed = reads.list_register(
            uow.conn(), register().record, SCOPE, today="2026-12-01", list_name="reconfiguration"
        )
    assert [r["id"] for r in listed.rows] == [weld]


def test_the_read_of_a_line_of_two_thousand_welds_is_under_a_second(world: Views) -> None:
    line, _, (weld,) = world.line_of(welds=1)
    world.confirm_step(world.traveler(weld))
    world.copy_weld(weld, 1_999)
    found = detail(world, line)  # the first read loads the packs
    spent: list[float] = []
    for _ in range(3):  # the best of three, as the roll-up's own speed test takes it
        began = time.perf_counter()
        found = detail(world, line)
        spent.append(time.perf_counter() - began)
    rollup = section(found, "rollup")
    assert rollup is not None and rollup.rows[0][1] == "2000"
    print(f"record read of a line of 2000 welds: {min(spent):.3f} s")
    if not is_postgres(world.db):
        assert min(spent) < 1.0, spent
