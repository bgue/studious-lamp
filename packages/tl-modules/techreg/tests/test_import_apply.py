"""``ApplyRegisterImport`` and ``tl techreg import`` on a ledger (S6b), both databases."""

from __future__ import annotations

import csv
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from tl_adapters.db import is_postgres
from tl_cli.main import app as cli_app
from tl_core import confidentiality as cf
from tl_core.kit.errors import KitRuleError, KitStaleError
from tl_core.ledger import iso_utc
from tl_core.services.errors import ServiceError
from tl_mod_techreg import testing
from tl_mod_techreg.handlers.imports import make_plan
from tl_mod_techreg.imports.mapping import MappingError, parse_mapping
from tl_mod_techreg.imports.plan import Plan
from tl_mod_techreg.imports.reading import MAX_BYTES, read_file
from tl_mod_techreg.rules import ItemTypeRule, NumberingRule
from tl_mod_techreg.testing import PACK, ItemWorld
from tl_testkit.quality.punch_world import SCOPE
from typer.testing import CliRunner

SPOOL = ItemTypeRule("piping.spool", ("piping.iso",), NumberingRule("composed"))
HEADERS = ("Type", "Key", "Local", "Parent", "Rev", "Size", "Scope")
MAP = {
    "name": "piping",
    "columns": [
        {"column": "Type", "to": "type"},
        {"column": "Key", "to": "key"},
        {"column": "Local", "to": "local_no"},
        {"column": "Parent", "to": "parent"},
        {"column": "Rev", "to": "revision"},
        {"column": "Size", "to": "psets.weld.size_in", "type": "decimal"},
        {"column": "Scope", "to": "scope_item"},
    ],
}
LINE, ISO, WELD = "piping.line", "piping.iso", "piping.weld"


@pytest.fixture(autouse=True)
def spools(world: ItemWorld) -> Iterator[None]:
    with testing.use_rules((*testing.RULES, SPOOL)):
        yield


def row(item_type: str = "", **given: str) -> dict[str, str]:
    return {"Type": item_type, **given}


def numbered(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    return [{"line": n, "cells": {h: r.get(h) for h in HEADERS}} for n, r in enumerate(rows, 2)]


def first_file() -> list[dict[str, str]]:
    """1 line, 4 isos, 6 spools, 48 welds and 2 invalid rows; children stand before parents."""
    welds = [
        row(WELD, Local=f"W{n:02d}", Parent=f"I-{1 + n % 4}", Size="6", Rev="A") for n in range(48)
    ]
    welds[0]["Scope"] = "P123-SCI-000001"
    spools = [row(SPOOL.key, Local=f"S{n}", Parent=f"I-{1 + n % 4}", Rev="A") for n in range(6)]
    isos = [row(ISO, Key=f"I-{n}", Parent="L-1", Rev="A") for n in range(1, 5)]
    bad = [row(ISO, Key="I-9", Parent="NOPE"), row(WELD, Parent="I-1", Size="x")]
    return [*welds, *spools, *bad, *isos, row(LINE, Key="L-1")]


def plan_of(world: ItemWorld, rows: list[dict[str, str]], who: str = "ada") -> Plan:
    from tl_adapters.db import open_uow

    with open_uow(world.db, readonly=True) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), f"user:{who}")
        with cf.use_viewer(viewer):
            return make_plan(uow.conn(), SCOPE, PACK, parse_mapping(MAP), numbered(rows)).plan


def apply(
    world: ItemWorld,
    rows: list[dict[str, str]],
    who: str = "ada",
    *,
    digest: str | None = None,
    skip: bool = False,
    run: str = "welds-a",
) -> Any:
    return world.run(
        who,
        "ApplyRegisterImport",
        pack=PACK,
        mapping=MAP,
        rows=numbered(rows),
        plan_digest=plan_of(world, rows, who).digest() if digest is None else digest,
        skip_invalid=skip,
        run=run,
    )


def stamp(world: ItemWorld, key: str) -> str:
    return str(world.scalar("SELECT updated_at FROM cur_core_record WHERE key = :k", k=key))


def refused(world: ItemWorld, kind: type[Exception], text: str, call: Any) -> None:
    before = world.count("events")
    with pytest.raises(kind) as caught:
        call()
    assert str(caught.value) == text
    assert world.count("events") == before


def test_a_file_is_applied_in_one_unit_and_a_second_one_changes_it(world: ItemWorld) -> None:
    budget = world.record("awp.ScopeItem", "P123-SCI-000001")
    rows = first_file()
    plan = plan_of(world, rows)
    assert plan.counts() == {
        "new": 59, "changed": 0, "unchanged": 0, "removed": 0, "invalid": 2,
    }  # fmt: skip
    assert [r.problems for r in plan.invalid] == [("parent not found",), ("Size: not a number",)]
    refused(
        world,
        KitRuleError,
        "the file has invalid rows; fix them or skip them",
        lambda: apply(world, rows),
    )
    done = apply(world, rows, skip=True)
    assert {e.source for e in done.events} == {"import:welds-a"}
    assert len({e.correlation_id for e in done.events}) == 1
    assert world.count("cur_techreg_item") == 59
    weld = world.item_row(world.item_id("I-1-W00"))
    assert (weld["origin"], weld["local_no"], weld["credit_qty"], weld["revision"]) == (
        "import", "W00", "6", "A",
    )  # fmt: skip
    assert world.created_payload(weld["id"])["scope_item_id"] == budget
    assert world.item_row(world.item_id("I-2-S1"))["local_no"] == "S1"

    second = [r for r in rows if r.get("Parent") != "NOPE" and r.get("Size") != "x"]
    second = [r for r in second if r.get("Local") != "W47"]  # removed
    second[1] = {**second[1], "Size": "8"}
    second[2] = {**second[2], "Rev": "B"}
    second[3] = {**second[3], "Size": "10", "Rev": "B"}
    second += [row(WELD, Local="W90", Parent="I-1", Size="2"), row(ISO, Key="I-5", Parent="L-1")]
    plan = plan_of(world, second)
    assert plan.counts() == {
        "new": 2, "changed": 3, "unchanged": 55, "removed": 1, "invalid": 0,
    }  # fmt: skip
    assert plan.removed == ("I-4-W47",)
    before = {key: stamp(world, key) for key in ("I-2-W01", "I-1-W00", "I-4-W47")}
    done = apply(world, second, run="welds-b")
    changed = world.item_id("I-2-W01")
    revised = next(e for e in done.events if e.stream_id == changed)
    assert revised.payload["changes"]["psets.weld.size_in"] == [6, 8]
    last = max((e for e in done.events if e.stream_id == changed), key=lambda e: e.seq)
    assert stamp(world, "I-2-W01") == iso_utc(last.recorded_at) != before["I-2-W01"]  # D21
    assert stamp(world, "I-1-W00") == before["I-1-W00"]  # unchanged: not written
    assert stamp(world, "I-4-W47") == before["I-4-W47"]  # removed: never touched
    assert world.item_row(changed)["credit_qty"] == "8"
    assert world.count("cur_techreg_item") == 61
    assert plan_of(world, second).counts()["changed"] == 0


def tree(**more: str) -> list[dict[str, str]]:
    return [
        row(LINE, Key="L-1"),
        row(ISO, Key="I-1", Parent="L-1", **more),
        row(WELD, Local="W1", Parent="I-1", Size="6"),
    ]


def test_a_failing_row_writes_nothing(world: ItemWorld) -> None:
    bad = [*tree(), row(ISO, Key="I-2", Parent="L-1")]
    from tl_mod_techreg.handlers import imports
    from tl_mod_techreg.handlers.create import create_item

    real = create_item
    made: list[str] = []

    def fail_at_the_last(*args: Any, **kwargs: Any) -> Any:
        if len(made) == 3:
            raise KitRuleError("the last row fails")
        done = real(*args, **kwargs)
        made.append(done.stream_id)
        return done

    with mock.patch.object(imports, "create_item", fail_at_the_last):
        refused(world, KitRuleError, "the last row fails", lambda: apply(world, bad))
    assert len(made) == 3 and world.count("cur_techreg_item") == 0


def test_a_plan_that_changed_since_it_was_made_is_refused(world: ItemWorld) -> None:
    rows = tree()
    old = plan_of(world, rows).digest()
    world.item("L-1", LINE)
    refused(
        world,
        KitStaleError,
        "the register changed since the plan was made; run the plan again",
        lambda: apply(world, rows, digest=old),
    )


def test_a_file_that_changes_nothing_writes_nothing(world: ItemWorld) -> None:
    apply(world, tree())
    refused(world, ServiceError, "the file changes nothing", lambda: apply(world, tree()))


def test_rows_under_a_restricted_parent_are_restricted(world: ItemWorld) -> None:
    line = world.item("L-1", LINE)
    iso = world.item("I-1", ISO, line)
    rows = [row(WELD, Local="W1", Parent="I-1", Size="6"), row(ISO, Key="I-2", Parent="L-1")]
    old = plan_of(world, rows).digest()
    world.set_class(iso, "restricted")  # raised after the plan: the class is read at the apply
    apply(world, rows, digest=old)
    assert world.item_row(world.item_id("I-1-W1"))["class"] == "restricted"
    assert world.item_row(world.item_id("I-2"))["class"] is None


def test_the_row_cap_and_the_file_limits(world: ItemWorld, tmp_path: Path) -> None:
    many = [row(LINE, Key=f"L-{n}") for n in range(5001)]
    refused(
        world,
        KitRuleError,
        "the file has more than 5000 data rows; split the file",
        lambda: apply(world, many, digest="x"),
    )
    path = tmp_path / "many.csv"
    path.write_text("Key\n" + "".join(f"L-{n}\n" for n in range(5001)), "utf-8")
    with pytest.raises(MappingError, match="^the file has more than 5000 data rows; split"):
        read_file(path)
    path.write_text("Key\n" + "".join(f"L-{n}\n" for n in range(5000)), "utf-8")
    assert len(read_file(path)) == 5000
    path.write_bytes(b"Key\n" + b"a" * MAX_BYTES)
    with pytest.raises(MappingError, match="^the file is larger than 5 MiB$"):
        read_file(path)


def test_the_lines_of_a_csv_are_the_files_and_a_control_cell_is_named(tmp_path: Path) -> None:
    path = tmp_path / "f.csv"
    path.write_text('Key;Rev\n\n"a\nb";1\n;\nc;\x07\n', "utf-8")
    rows = read_file(path)
    assert [(r["line"], r["unreadable"]) for r in rows] == [(3, []), (5, ["Rev"])]


def _sheet(path: Path) -> None:
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Lines"
    sheet.append(["Type", "Key", "Local", "Parent", "Rev", "Size", "Scope"])
    sheet.append([LINE, "=1+1", None, None, None, None, None])
    book.save(path)


def test_an_xlsx_formula_is_never_evaluated(tmp_path: Path) -> None:
    path = tmp_path / "f.xlsx"
    _sheet(path)
    (found,) = read_file(path, "Lines")
    assert found["cells"]["Key"] in (None, "=1+1")


def test_the_command_line_plans_and_applies(world: ItemWorld, tmp_path: Path) -> None:
    import yaml

    data = tmp_path / "piping.csv"
    with data.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter[str](handle, HEADERS)
        writer.writeheader()
        writer.writerows([*tree(), row(ISO, Key="I-7", Parent="NOPE")])
    template = tmp_path / "map.yaml"
    template.write_text(yaml.safe_dump(MAP), "utf-8")
    env = {"TL_ENV": "test", "TL_SESSION_FILE": str(tmp_path / "none.json")}

    def run(*more: str) -> Any:
        argv = ["--db", str(world.db), "techreg", "import", str(data), "--pack", PACK]
        argv += ["--map", str(template), "--project", SCOPE.split(":")[1], "--actor", "user:ada"]
        with mock.patch.dict(os.environ, env):
            return CliRunner().invoke(cli_app, [*argv, *more])

    out = run()
    if is_postgres(world.db):  # a database server takes a signed-in actor only
        assert out.exit_code == 1 and "tl login" in out.output, out.output
        return
    assert out.exit_code == 0, out.output
    assert out.output.splitlines() == [
        "new=3  changed=0  unchanged=0  removed=0  invalid=1",
        "new by type: piping.iso 1, piping.line 1, piping.weld 1",
        "+ L-1",
        "+ I-1",
        "+ I-1-W1",
        "! line 5: parent not found",
        "dry run: nothing written; add --apply to write",
    ]
    assert world.count("cur_techreg_item") == 0
    out = run("--apply")
    assert out.exit_code == 1 and "fix them or skip them" in out.output
    out = run("--apply", "--skip-invalid")
    assert out.exit_code == 0, out.output
    assert out.output.splitlines()[-1] == "applied piping: created=3  changed=0  skipped=1"
    data.write_text(data.read_text("utf-8").replace("W1,I-1,,6", "W1,I-1,B,8"), "utf-8")
    out = run()
    assert '~ I-1-W1  revision: - -> "B"; credit_qty: "6" -> "8"' in out.output, out.output


@pytest.mark.parametrize("who", ["uma", "con"])
def test_planning_and_applying_need_the_import_word(world: ItemWorld, who: str) -> None:
    from tl_core.auth.errors import ForbiddenError

    if who == "con":  # the module's controller holds techreg.import
        apply(world, tree(), who)
        return
    with pytest.raises(ForbiddenError):
        apply(world, tree(), who)


def test_a_plan_reads_the_same_number_of_statements_whatever_the_size(world: ItemWorld) -> None:
    from tl_adapters.db import open_uow

    apply(world, first_file()[-5:])

    def statements(rows: list[dict[str, str]]) -> int:
        with (
            open_uow(world.db, readonly=True) as uow,
            cf.use_viewer(cf.viewer_for_actor(uow.conn(), "user:con")),
        ):
            seen: list[object] = []
            conn = uow.conn()
            real = conn.execute

            def counted(*args: Any, **kwargs: Any) -> Any:
                seen.append(args[0])
                return real(*args, **kwargs)

            with mock.patch.object(conn, "execute", counted):
                make_plan(conn, SCOPE, PACK, parse_mapping(MAP), numbered(rows))
            return len(seen)

    few = statements(tree())
    assert few == statements([row(ISO, Key=f"I-{n}", Parent="L-1") for n in range(300)]) <= 6
