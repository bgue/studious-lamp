"""The register report of ``tl report technical-register`` (P2-REGISTER T03)."""

from __future__ import annotations

import csv
import io
import time
from collections.abc import Iterator

import pytest
from sqlalchemy import text
from tl_adapters.db import is_postgres, open_uow
from tl_core import confidentiality as cf
from tl_core.modules import module_reports
from tl_core.report_out import render
from tl_mod_techreg import report_rows
from tl_testkit.kit.world import LEAD, SCOPE

from .s4b_world import Target, Views, pack_text, views_world

NAME = "technical-register"
HEADER = (
    "key,item_type,parent,revision,state,credit_qty,credit_unit,steps_confirmed,steps_total,"
    "confirmed,reconfig_due\n"
)
ACTOR = f"user:{LEAD}"


@pytest.fixture
def world(new_db: Target) -> Iterator[Views]:
    with views_world(new_db()) as made:
        yield made


def output(world: Views) -> str:
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        viewer = cf.viewer_for_actor(conn, ACTOR)
        return "".join(render(module_reports()[NAME], conn, SCOPE, viewer))


def table(world: Views) -> dict[str, dict[str, str]]:
    found = list(csv.DictReader(io.StringIO(output(world))))
    rows = {row["key"]: row for row in found}
    assert len(rows) == len(found)  # every key once
    return rows


def key_of(world: Views, record: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


def steps(row: dict[str, str]) -> tuple[str, str, str]:
    return row["steps_confirmed"], row["steps_total"], row["confirmed"]


def run_sql(world: Views, sql: str, **params: object) -> None:
    with open_uow(world.db) as uow:
        uow.conn().execute(text(sql), params)


def test_the_report_is_registered_with_its_columns() -> None:
    report = module_reports()[NAME]
    assert report.title == "Technical register"
    assert ",".join(report.columns) + "\n" == HEADER


def test_one_row_per_item_with_its_parent_and_figures(world: Views) -> None:
    line, iso, (weld,) = world.line_of(welds=1)
    assert output(world).startswith(HEADER)
    rows = table(world)
    assert set(rows) == {key_of(world, i) for i in (line, iso, weld)}
    found = rows[key_of(world, weld)]
    assert (found["item_type"], found["parent"]) == ("piping.weld", key_of(world, iso))
    assert (found["state"], found["reconfig_due"]) == ("Active", "false")
    assert (found["credit_qty"], found["credit_unit"]) == ("6", "inch-dia")
    assert steps(found) == ("", "", "")  # no traveler
    assert rows[key_of(world, line)]["parent"] == ""


def test_the_steps_of_a_weld_before_and_after_a_confirm(world: Views) -> None:
    _, _, (weld,) = world.line_of(welds=1)
    traveler = world.traveler(weld)
    key = key_of(world, weld)
    assert steps(table(world)[key]) == ("0", "3", "")
    fact = world.record_step(traveler)
    assert steps(table(world)[key]) == ("0", "3", "")  # recorded is not confirmed
    world.call(
        "ConfirmStep",
        who="ada",
        traveler_id=traveler,
        step_key="fitup",
        attempt=1,
        seen_fact_event_ids=[fact],
    )
    assert steps(table(world)[key]) == ("1", "3", "Fit-up")
    world.verify_hold(traveler)  # a step with an inspection takes its state from it
    assert steps(table(world)[key]) == ("2", "3", "Fit-up; Visual inspection")


def test_a_step_whose_when_is_false_is_not_in_the_total(world: Views) -> None:
    _, iso, (plain,) = world.line_of(welds=1)
    heated = world.weld(iso, pwht_required=True)
    world.traveler(plain)
    world.traveler(heated)
    rows = table(world)
    assert rows[key_of(world, plain)]["steps_total"] == "3"  # no pwht, no nde
    assert rows[key_of(world, heated)]["steps_total"] == "4"


def test_superseded_and_void_items_are_rows_with_their_state(world: Views) -> None:
    _, iso, _ = world.line_of()
    old, gone = world.weld(iso), world.weld(iso)
    world.call("SupersedeItem", item=old, reason="cut out")
    world.call("VoidItem", item=gone, reason="twice")
    rows = table(world)
    assert rows[key_of(world, old)]["state"] == "Superseded"
    assert rows[key_of(world, gone)]["state"] == "Void"


def test_a_key_or_a_step_name_that_starts_a_formula_is_quoted(new_db: Target) -> None:
    content = pack_text(**{"name: Fit-up": 'name: "=Fit-up"'})
    with views_world(new_db(), content) as world:
        _, iso, (weld,) = world.line_of(welds=1)
        world.item("piping.spool", parent_id=iso, key="=1+1")
        world.confirm_step(world.traveler(weld))
        rows = table(world)
        assert "'=1+1" in rows and "=1+1" not in rows
        assert rows[key_of(world, weld)]["confirmed"] == "'=Fit-up"


def test_a_route_that_no_longer_resolves_names_the_step_keys(world: Views) -> None:
    _, _, (weld,) = world.line_of(welds=1)
    world.confirm_step(world.traveler(weld))
    run_sql(world, "UPDATE cur_route_traveler SET route_hash = :h", h="0" * 64)
    assert steps(table(world)[key_of(world, weld)]) == ("1", "3", "fitup")


def test_steps_that_cannot_be_read_are_unread(world: Views) -> None:
    _, _, (weld,) = world.line_of(welds=1)
    world.confirm_step(world.traveler(weld))
    run_sql(world, "UPDATE cur_route_traveler SET steps_json = :v", v='"damaged"')
    assert steps(table(world)[key_of(world, weld)]) == ("unread", "unread", "unread")


def test_501_items_are_all_rows_once(world: Views) -> None:
    _, _, (weld,) = world.line_of(welds=1)
    world.traveler(weld)
    world.copy_weld(weld, 501 - 3)
    assert report_rows._PAGE == 500  # pyright: ignore[reportPrivateUsage]
    rows = table(world)  # asserts that no key repeats
    assert len(rows) == 501
    assert sum(r["steps_total"] == "3" for r in rows.values()) == 499


def test_two_thousand_welds_are_written_in_under_a_second(world: Views) -> None:
    """On SQLite everything runs in this process, so its processor time is the cost: the clock on
    the wall also counts what else the machine does."""
    _, _, (weld,) = world.line_of(welds=1)
    world.confirm_step(world.traveler(weld))
    world.copy_weld(weld, 1999)
    spent: list[float] = []
    body = ""
    for _ in range(3):
        start = time.process_time()
        body = output(world)
        spent.append(time.process_time() - start)
    welds = [r for r in csv.DictReader(io.StringIO(body)) if r["item_type"] == "piping.weld"]
    assert len(welds) == 2000
    assert {steps(r) for r in welds} == {("1", "3", "Fit-up")}
    print(f"report of 2000 welds: {min(spent):.3f} s")
    if not is_postgres(world.db):
        assert min(spent) < 1.0, spent
