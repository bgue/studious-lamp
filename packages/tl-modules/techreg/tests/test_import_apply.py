"""``ApplyRegisterImport`` and ``tl techreg import`` on a ledger (S6b), both databases."""

from __future__ import annotations

import csv
import os
import random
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
from tl_core.services.errors import NoChangesError, ServiceError
from tl_mod_techreg import testing
from tl_mod_techreg.handlers.imports import make_plan
from tl_mod_techreg.imports.mapping import MappingError, parse_mapping
from tl_mod_techreg.imports.plan import Plan
from tl_mod_techreg.imports.reading import MAX_BYTES, read_file
from tl_mod_techreg.rules import ItemTypeRule, NumberingRule
from tl_mod_techreg.testing import PACK, ItemWorld
from tl_testkit.quality.punch_world import SCOPE
from typer.testing import CliRunner

from . import upgrade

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
    assert [(r["line"], r["unreadable"]) for r in rows] == [(3, []), (6, ["Rev"])]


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

    def run(*more: str, file: Path = data) -> Any:
        argv = ["--db", str(world.db), "techreg", "import", str(file), "--pack", PACK]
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
    assert (
        out.output.splitlines()[-1]
        == "applied piping: created=3  changed=0  skipped=1  nonconforming=0"
    )
    from openpyxl import Workbook

    book = Workbook()
    assert book.active is not None
    book.active.append(HEADERS)
    bad = row(ISO, Key="I-7", Parent="NOPE")
    book.active.append([bad.get(h) for h in HEADERS])
    book.save(tmp_path / "piping.xlsx")
    out = run(file=tmp_path / "piping.xlsx")  # no sheet line numbers there: it says "row"
    assert "! row 2: parent not found" in out.output.splitlines(), out.output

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


PLUS = {
    **MAP,
    "columns": [
        *MAP["columns"],
        {"column": "Qty", "to": "credit_qty"},
        {"column": "Welder", "to": "psets.weld.welder"},
        {"column": "Nope", "to": "psets.weld.nope"},
        {"column": "Other", "to": "psets.nothing.p"},
        {"column": "Proj", "to": "psets.prj.p"},
        {"column": "X", "to": "psets.weld.x"},
    ],
}
PLUS_HEADERS = (*HEADERS, "Qty", "Welder", "Nope", "Other", "Proj", "X")


def wide(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    return [
        {"line": n, "cells": {h: r.get(h) for h in PLUS_HEADERS}} for n, r in enumerate(rows, 2)
    ]


def planned(world: ItemWorld, rows: list[Any], mapping: Any, pack: str = PACK) -> Plan:
    from tl_adapters.db import open_uow

    with open_uow(world.db, readonly=True) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), "user:ada")):
            return make_plan(uow.conn(), SCOPE, pack, parse_mapping(mapping), rows).plan


def applied(
    world: ItemWorld, rows: list[Any], mapping: Any, digest: str | None = None, pack: str = PACK
) -> Any:
    return world.run(
        "ada",
        "ApplyRegisterImport",
        pack=pack,
        mapping=mapping,
        rows=rows,
        plan_digest=planned(world, rows, mapping, pack).digest() if digest is None else digest,
        skip_invalid=True,
        run="x",
    )


def weld(local: str, **more: str) -> dict[str, str]:
    return row(WELD, Local=local, Parent="I-1", **{"Size": "6", "Rev": "A", **more})


@pytest.mark.parametrize(
    ("cells", "problem"),
    [
        ({"Welder": "ab\u202ecd"}, "Welder: holds a control character"),
        ({"Welder": "ab\u009b"}, "Welder: holds a control character"),
        ({"Welder": "a\nb"}, "Welder: holds a control character"),
        ({"Welder": "a\tb"}, "Welder: holds a control character"),
        ({"Nope": "q"}, "Nope: not a property of the item"),
        ({"Other": "q"}, "Other: not a property of the item"),
        ({"Proj": "q"}, "Proj: not a property of the item"),
        ({"X": "q"}, "X: not a property of the item"),
    ],
)
def test_what_apply_would_refuse_is_an_invalid_row_new_or_changed(
    world: ItemWorld, cells: dict[str, str], problem: str
) -> None:
    apply(world, tree())
    rows = wide([weld("W1", **cells), weld("W2", **cells), weld("W3")])
    plan = planned(world, rows, PLUS)
    assert [(r.line, r.problems) for r in plan.invalid] == [(2, (problem,)), (3, (problem,))]
    assert [r.key for r in plan.new] == ["I-1-W3"] and plan.changed == ()
    applied(world, rows, PLUS)
    assert world.has("I-1-W3") and not world.has("I-1-W2")


def test_a_value_of_the_wrong_type_is_an_invalid_row(world: ItemWorld) -> None:
    apply(world, tree())
    untyped = {
        **MAP,
        "columns": [
            {"column": c["column"], "to": c["to"]} if c["column"] == "Size" else c
            for c in MAP["columns"]
        ],
    }
    rows = numbered([weld("W1", Size="8"), weld("W2", Size="8"), weld("W3", Size="")])
    plan = planned(world, rows, untyped)
    problem = ("Size: wrong type of value",)
    assert [(r.line, r.problems) for r in plan.invalid] == [(2, problem), (3, problem)]
    applied(world, rows, untyped)
    assert world.has("I-1-W3") and not world.has("I-1-W2")


@pytest.mark.parametrize(
    ("local", "problem"),
    [("x" * 62, "Local: too long"), ("a@b", "Local: a key may not hold '@'")],
)
def test_a_composed_key_that_no_item_may_hold_is_an_invalid_row(
    world: ItemWorld, local: str, problem: str
) -> None:
    apply(world, tree())
    rows = numbered([weld(local), weld("x" * 60)])  # 64 characters: the longest key
    plan = planned(world, rows, MAP)
    assert [(r.line, r.problems) for r in plan.invalid] == [(2, (problem,))]
    applied(world, rows, MAP)
    assert world.has("I-1-" + "x" * 60)


def test_the_digest_names_the_pack_and_the_map(world: ItemWorld) -> None:
    rows = numbered(tree())
    old = planned(world, rows, MAP).digest()
    for mapping, pack in (({**MAP, "name": "other"}, PACK), (MAP, "co.test.register@1.0.1")):
        assert planned(world, rows, mapping, pack).digest() != old
        refused(
            world,
            KitStaleError,
            "the register changed since the plan was made; run the plan again",
            lambda m=mapping, p=pack: applied(world, rows, m, old, p),
        )


def test_a_file_with_more_problems_than_are_listed_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "f.csv"
    path.write_text("Key,Rev\n" + "".join(f"k{n},\x07\n" for n in range(1000)), "utf-8")
    assert all(r["unreadable"] == ["Rev"] for r in read_file(path))
    path.write_text("Key,Rev\n" + "".join(f"k{n},\x07\n" for n in range(1001)), "utf-8")
    text = "^the file has more problems than can be listed; fix it and run the plan again$"
    with pytest.raises(MappingError, match=text):
        read_file(path)


DIRTY: dict[str, tuple[str, ...]] = {
    "Type": (WELD, WELD, WELD, ISO, SPOOL.key, LINE, "piping.none", ""),
    "Key": ("", "", "", "I-1", "I-2", "L-1", "K" * 64, "K" * 65, "a@b", "=1", "I-1-W1", "a\u202e"),
    "Local": ("", "W1", "W2", "W3", "a@b", "x" * 61, "x" * 62, "W\u0085x", "W.1", "W 1"),
    "Parent": ("I-1", "I-1", "I-1", "I-2", "L-1", "NOPE", ""),
    "Rev": ("", "A", "B", "R" * 17, "A\tB"),
    "Size": ("", "6", "6.0", "8", "x", "-1", "1e-7", "1e999", "0.1234567", "6\n7"),
    "Scope": ("", "", "P123-SCI-000001", "NOPE"),
    "Qty": ("", "", "6", "6.0", "-1", "1" * 13),
    "Welder": ("", "AB", "a\u202eb", "w" * 3000, "true"),
    "Nope": ("", "", "", "q"),
    "Other": ("", "", "", "q"),
    "Proj": ("", "", "", "q"),
    "X": ("", "", "", "q"),
}


@pytest.mark.parametrize("seed", range(4))
def test_every_dirty_sheet_applies_what_its_plan_calls_new_or_changed(
    world: ItemWorld, seed: int
) -> None:
    world.record("awp.ScopeItem", "P123-SCI-000001")
    apply(world, tree())
    pick = random.Random(seed)
    done = {"new": 0, "changed": 0, "invalid": 0}
    for _ in range(12):
        mapping = PLUS
        if pick.random() < 0.3:  # the same columns with the sizes and stamps of another type
            kinds = {"Size": "string", "Welder": "int"}
            mapping = {
                **PLUS,
                "columns": [
                    {**c, "type": kinds[c["column"]]} if c["column"] in kinds else c
                    for c in PLUS["columns"]
                ],
            }
        sheet = []
        for _ in range(pick.randint(1, 8)):
            start = weld(f"W{pick.randint(1, 9)}")
            for column in pick.sample(sorted(DIRTY), pick.randint(0, 3)):
                start[column] = pick.choice(DIRTY[column])
            sheet.append(start)
        rows = wide(sheet)
        plan = planned(world, rows, mapping)
        for name in done:
            done[name] += plan.counts()[name]
        if plan.new or plan.changed:
            applied(world, rows, mapping, plan.digest())
        else:
            with pytest.raises(NoChangesError):
                applied(world, rows, mapping, plan.digest())
    assert all(done.values()), done  # the sheets reach all three


# --- an item keeps its rules after its pack is upgraded (S6d) -----------------------------------

WELDS = {
    "name": "welds",
    "item_type": WELD,
    "columns": [
        {"column": "Parent", "to": "parent"},
        {"column": "Local", "to": "local_no"},
        {"column": "Rev", "to": "revision"},
        {"column": "Size", "to": "psets.pack_weld.size_in", "type": "decimal"},
    ],
}
PACK_GONE = "the project no longer has the pack of this item"


def sized(world: ItemWorld, item: str, size: str, rev: str = "B") -> list[dict[str, Any]]:
    local = world.item_row(item)["local_no"]
    cells = {"Parent": "6-P-200", "Local": local, "Rev": rev, "Size": size}
    return [{"line": 2, "cells": cells}]


def weld_map(world: ItemWorld, pack: str, rows: list[Any], who: str = "ada") -> Plan:
    from tl_adapters.db import open_uow

    with open_uow(world.db, readonly=True) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), f"user:{who}")):
            return make_plan(uow.conn(), SCOPE, pack, parse_mapping(WELDS), rows).plan


def test_an_import_derives_the_credit_of_an_item_of_an_earlier_version(world: ItemWorld) -> None:
    with upgrade.adopted(world) as registry:
        item = upgrade.weld(world, upgrade.line(world))
        upgrade.upgrade(registry)
        same = weld_map(world, upgrade.NEW, sized(world, item, "6", rev=""))
        assert same.counts()["unchanged"] == 1
        plan = weld_map(world, upgrade.NEW, sized(world, item, "8"))
        assert plan.changed[0].changes["credit_qty"] == ["6", "8"]
        applied(world, sized(world, item, "8"), WELDS, plan.digest(), upgrade.NEW)
        row_ = world.item_row(item)
        assert (row_["credit_qty"], row_["pack"]) == ("8", upgrade.OLD)


@pytest.mark.parametrize("why", ["type dropped", "pack gone"])
def test_an_import_row_of_an_item_with_no_rule_is_refused(world: ItemWorld, why: str) -> None:
    with upgrade.adopted(world) as registry:
        parent = upgrade.line(world)
        if why == "pack gone":
            item, pack = upgrade.weld_of_a_gone_pack(world, parent), upgrade.OLD
        else:
            item, pack = upgrade.weld(world, parent), upgrade.NEW
            upgrade.upgrade(registry, drop=WELD)
        rows = sized(world, item, "8")
        plan = weld_map(world, pack, rows)
        assert [r.problems for r in plan.invalid] == [(PACK_GONE,)]
        assert not plan.changed and not plan.new
        label_only = weld_map(world, pack, sized(world, item, "6", rev="C"))
        assert [set(c.changes) for c in label_only.changed] == [{"revision"}]
        applied(world, sized(world, item, "6", rev="C"), WELDS, label_only.digest(), pack)
        row_ = world.item_row(item)
        assert (row_["revision"], row_["credit_qty"]) == ("C", "6")


def test_a_dropped_type_takes_no_new_row(world: ItemWorld) -> None:
    with upgrade.adopted(world) as registry:
        upgrade.line(world)
        cells = {"Parent": "6-P-200", "Local": "W9", "Rev": "A", "Size": "6"}
        rows = [{"line": 2, "cells": cells}]
        upgrade.upgrade(registry, drop=WELD)
        # no item of the type: the file is refused as before
        with pytest.raises(ServiceError, match="^item type not found$"):
            weld_map(world, upgrade.NEW, rows)


def test_a_dropped_type_with_items_marks_the_new_rows(world: ItemWorld) -> None:
    with upgrade.adopted(world) as registry:
        item = upgrade.weld(world, upgrade.line(world))
        upgrade.upgrade(registry, drop=WELD)
        new = {"line": 3, "cells": {"Parent": "6-P-200", "Local": "W9", "Rev": "A", "Size": "6"}}
        plan = weld_map(world, upgrade.NEW, [*sized(world, item, "6"), new])
        assert [(r.line, r.problems) for r in plan.invalid] == [(3, ("type: item type not found",))]


@pytest.mark.parametrize(
    ("named", "said"),
    [
        (upgrade.OLD, f"the project has not adopted {upgrade.OLD}; it has {upgrade.NEW}"),
        (upgrade.GONE, f"the project has not adopted {upgrade.GONE}; it has no version of it"),
    ],
)
def test_a_pack_not_in_force_is_refused_once_for_the_file(
    world: ItemWorld, named: str, said: str
) -> None:
    with upgrade.adopted(world) as registry:
        item = upgrade.weld(world, upgrade.line(world))
        upgrade.upgrade(registry)
        rows = sized(world, item, "8") * 2
        refused(world, KitRuleError, said, lambda: weld_map(world, named, rows))
        refused(world, KitRuleError, said, lambda: applied(world, rows, WELDS, "0" * 64, named))


def test_a_plan_after_an_upgrade_reads_no_more_statements(world: ItemWorld) -> None:
    def statements(pack: str, rows: list[Any]) -> int:
        from tl_adapters.db import open_uow

        with (
            open_uow(world.db, readonly=True) as uow,
            cf.use_viewer(cf.viewer_for_actor(uow.conn(), "user:ada")),
        ):
            seen: list[object] = []
            conn = uow.conn()
            real = conn.execute

            def counted(*args: Any, **kwargs: Any) -> Any:
                seen.append(args[0])
                return real(*args, **kwargs)

            with mock.patch.object(conn, "execute", counted):
                make_plan(conn, SCOPE, pack, parse_mapping(WELDS), rows)
            return len(seen)

    with upgrade.adopted(world) as registry:
        item = upgrade.weld(world, upgrade.line(world))
        rows = sized(world, item, "8")
        before = statements(upgrade.OLD, rows)
        upgrade.upgrade(registry)
        assert statements(upgrade.NEW, rows) == before


SIZED_AND_LONG = {
    **WELDS,
    "columns": [
        *WELDS["columns"],
        {"column": "Length", "to": "psets.pack_weld.len_m", "type": "decimal"},
    ],
}


def plan_under_new(world: ItemWorld, mapping: dict[str, Any], rows: list[Any]) -> Plan:
    from tl_adapters.db import open_uow

    with open_uow(world.db, readonly=True) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), "user:ada")):
            return make_plan(uow.conn(), SCOPE, upgrade.NEW, parse_mapping(mapping), rows).plan


@pytest.mark.parametrize(
    ("change", "cells", "expected"),
    [
        ({"unit": "m"}, {"Size": "8"}, ("8", "m")),
        ({"source": "len_m"}, {"Size": "8"}, (None, "inch-dia")),
        ({"source": "len_m"}, {"Size": "6", "Length": "12"}, ("12", "inch-dia")),
        ({"unit": "m", "source": "len_m"}, {"Size": "8"}, (None, "m")),
        ({"unit": "m", "source": "len_m"}, {"Size": "6", "Length": "12"}, ("12", "m")),
        ({"unit": "m", "source": "len_m"}, {"Size": "6"}, ("6", "inch-dia")),  # the label only
    ],
)
def test_an_import_row_under_a_changed_credit_rule(
    world: ItemWorld,
    change: dict[str, str],
    cells: dict[str, str],
    expected: tuple[str | None, str],
) -> None:
    with upgrade.adopted(world) as registry:
        item = upgrade.weld(world, upgrade.line(world))
        upgrade.upgrade(registry, **change)
        local = world.item_row(item)["local_no"]
        rows = [
            {
                "line": 2,
                "cells": {
                    "Parent": "6-P-200",
                    "Local": local,
                    "Rev": "B",
                    "Size": None,
                    "Length": None,
                    **cells,
                },
            }
        ]
        plan = plan_under_new(world, SIZED_AND_LONG, rows)
        applied(world, rows, SIZED_AND_LONG, plan.digest(), upgrade.NEW)
        row_ = world.item_row(item)
        assert (row_["credit_qty"], row_["credit_unit"]) == expected


@pytest.mark.parametrize("first", ["composed", "external"])
def test_an_import_row_when_the_pack_numbers_otherwise(world: ItemWorld, first: str) -> None:
    mapping = {**WELDS, "columns": [*WELDS["columns"], {"column": "Key", "to": "key"}]}
    refusal = ("Local: the key does not match its parent and local number",)
    with upgrade.adopted(world, numbering=first) as registry:
        parent = upgrade.line(world)
        given = {} if first == "composed" else {"key": "W-1"}
        item = str(
            world.create(
                "uma", item_type=WELD, pack=upgrade.OLD, parent_id=parent,
                values={"pack_weld": {"size_in": 6}}, **given,
            ).stream_id
        )  # fmt: skip
        upgrade.upgrade(registry, numbering="external" if first == "composed" else "composed")
        was = world.item_row(item)
        cells = {
            "Parent": "6-P-200",
            "Local": "99",
            "Rev": "B",
            "Size": "6",
            "Key": was["item_key"],
        }
        plan = plan_under_new(world, mapping, [{"line": 2, "cells": cells}])
        assert [r.problems for r in plan.invalid] == [refusal]
        if first == "composed":  # a list without a key still finds its items
            cells = {
                "Parent": "6-P-200",
                "Local": was["local_no"],
                "Rev": "B",
                "Size": "8",
                "Key": None,
            }
            plan = plan_under_new(world, mapping, [{"line": 2, "cells": cells}])
            assert [c.key for c in plan.changed] == [was["item_key"]] and not plan.invalid
