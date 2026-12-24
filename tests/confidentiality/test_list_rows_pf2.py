"""P2-REGISTER PF2: each list whose class filter was moved to the rows it reads leaves out what that
filter names, column by column, before the limit and out of the total.

The rows are plain rows in the tables the list reads. "Hidden" is set here: ``hidden_sql`` is
replaced by one that hides exactly the ids of a test, so a filter that names another column (and so
never meets the id) fails it. What is hidden for whom is the core's own tests."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.kit import reads
from tl_mod_awp.iwp_views import iwp_detail, iwp_list
from tl_mod_forms.views import submission_list
from tl_mod_materials.views import items, stock
from tl_mod_permits.iso_views import isolation_list
from tl_mod_permits.names import PERMIT, PERMIT_ISOLATION_LINKED
from tl_mod_quality.insp_views import inspection_detail, inspection_list
from tl_mod_requisitions.views import work_order_list
from tl_mod_scaffold.views import scaffold_list
from tl_mod_techreg._kit import KIT as TECHREG

SCOPE = "project:P1"

Put = Callable[..., str]


def _default(kind: str) -> Any:
    """A value of the column type the database names."""
    kind = kind.lower()
    if "json" in kind:
        return "[]"
    if "bool" in kind:
        return False
    if "timestamp" in kind or "datetime" in kind:
        return datetime(2026, 1, 1)
    if "date" in kind:
        return date(2026, 1, 1)
    if "int" in kind or "numeric" in kind or "double" in kind:
        return 0
    return "x"


def _required(conn: sa.Connection, table: str) -> list[tuple[str, str]]:
    """The NOT NULL columns of ``table`` that have no default, with their types."""
    if conn.dialect.name == "sqlite":
        rows = conn.execute(sa.text(f"PRAGMA table_info({table})")).all()
        return [(str(r[1]), str(r[2])) for r in rows if r[3] and r[4] is None and not r[5]]
    rows = conn.execute(
        sa.text(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = :t AND is_nullable = 'NO' "
            "AND column_default IS NULL AND is_identity = 'NO'"
        ),
        {"t": table},
    ).all()
    return [(str(r[0]), str(r[1])) for r in rows]


def _put(conn: sa.Connection, table: str, **values: Any) -> None:
    """One row; every other NOT NULL column without a default gets a value of its type."""
    for name, kind in _required(conn, table):
        values.setdefault(name, _default(kind))
    names = ", ".join(values)
    marks = ", ".join(f":{n}" for n in values)
    conn.execute(sa.text(f"INSERT INTO {table} ({names}) VALUES ({marks})"), values)


class World:
    def __init__(self, conn: sa.Connection) -> None:
        self.conn = conn
        self.made = 0

    def record(self, type_: str, key: str, *, scope: str = SCOPE, **more: Any) -> str:
        self.made += 1
        record_id = f"01PF2{self.made:021d}"
        values: dict[str, Any] = {"voided": False, "version": 1, "title": key, **more}
        _put(
            self.conn,
            "cur_core_record",
            id=record_id,
            key=key,
            type=type_,
            scope=scope,
            **values,
        )
        return record_id

    def row(self, table: str, **values: Any) -> None:
        _put(self.conn, table, **values)


@pytest.fixture
def world(db: str | Path) -> Iterator[World]:
    with open_uow(db) as uow:
        yield World(uow.conn())


@pytest.fixture
def hide(monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    def set_hidden(*ids: str) -> None:
        listed = ", ".join(f"'{i}'" for i in ids)

        def hidden_sql(viewer: Any = None, *, only: str | None = None) -> str:
            extra = f" AND {only}" if only else ""
            return f"SELECT hr.id FROM cur_core_record hr WHERE hr.id IN ({listed}){extra}"

        monkeypatch.setattr(cf, "hidden_sql", hidden_sql)

    return set_hidden


def test_form_submissions(world: World, hide: Callable[..., None]) -> None:
    made = []
    for key in ("S1", "S2"):
        sid = world.record("forms.Submission", key, status="Submitted")
        world.row(
            "cur_forms_submission", id=sid, scope=SCOPE, author="user:a", submitted_on="2026-01-01"
        )
        made.append(sid)
    hide(made[0])
    page = submission_list(world.conn, SCOPE, limit=1)
    assert [r.key for r in page.rows] == ["S2"]
    assert page.total == 1


def test_work_orders(world: World, hide: Callable[..., None]) -> None:
    made: dict[str, tuple[str, str]] = {}
    for key in ("W1", "W2", "W3"):
        requisition = world.record("requisitions.LaborRequisition", f"Q-{key}")
        order = world.record("requisitions.WorkOrder", key)
        world.row("cur_requisitions_work_order", id=order, scope=SCOPE, requisition_id=requisition)
        made[key] = (order, requisition)
    hide(made["W1"][0], made["W2"][1])  # an order, and another order's requisition
    assert [r.key for r in work_order_list(world.conn, SCOPE, limit=1)] == ["W3"]


def test_inspections(world: World, hide: Callable[..., None]) -> None:
    iwp = world.record("awp.IWP", "IWP-1")
    original = world.record("quality.Inspection", "I0")
    world.row("cur_quality_inspection", id=original, scope=SCOPE)
    first = world.record("quality.Inspection", "I1")
    world.row("cur_quality_inspection", id=first, scope=SCOPE)
    second = world.record("quality.Inspection", "I2")
    world.row(
        "cur_quality_inspection",
        id=second,
        scope=SCOPE,
        for_iwp_id=iwp,
        reinspection_of_id=original,
        answers_json="[]",
    )
    hide(first, iwp, original)
    page = inspection_list(world.conn, SCOPE, limit=1)
    assert [(r.key, r.for_key) for r in page.rows] == [("I2", None)]  # I0 and I1 are hidden
    assert page.total == 1
    assert inspection_list(world.conn, SCOPE, for_key="IWP-1").total == 0
    detail = inspection_detail(world.conn, SCOPE, "I2")
    assert detail is not None
    assert detail.reinspection_of_key is None


def test_iwps(world: World, hide: Callable[..., None]) -> None:
    cwp = world.record("awp.CWP", "CWP-1")
    made = []
    for key in ("IWP-1", "IWP-2"):
        iwp = world.record("awp.IWP", key)
        world.row("cur_awp_iwp", id=iwp, scope=SCOPE, cwp_id=cwp)
        made.append(iwp)
    tags = [world.record("engineering.Tag", f"T{n}") for n in (1, 2)]
    for n, tag in enumerate(tags):
        world.row(
            "cur_links",
            link_id=f"L{n}",
            scope=SCOPE,
            from_id=tag,
            to_id=made[1],
            relation="belongs_to",
            source="rule",
            status="active",
        )
    hide(made[0], tags[0], cwp)
    rows = iwp_list(world.conn, SCOPE, limit=1)
    assert [(r.number, r.scope_count, r.cwp_number) for r in rows] == [("IWP-2", 1, None)]
    assert iwp_detail(world.conn, SCOPE, "IWP-1") is None


def _stock_world(world: World) -> list[dict[str, str]]:
    made = []
    for n in (1, 2, 3, 4):
        item = world.record("materials.ProjectItem", f"ITEM-{n}")
        lot = world.record("materials.Lot", f"LOT-{n}")
        place = world.record("materials.Location", f"R-{n}")
        world.row(
            "cur_materials_lot",
            id=lot,
            scope=SCOPE,
            project_item_id=item,
            heat_no=None,
            receipt_line=n,
        )
        world.row("cur_materials_location", id=place, scope=SCOPE, code=f"LOC-{n}")
        world.row("cur_materials_stock", scope=SCOPE, lot_id=lot, location_id=place, on_hand=n)
        made.append({"lot": lot, "place": place, "item": item})
    return made


def test_materials_stock(world: World, hide: Callable[..., None]) -> None:
    made = _stock_world(world)
    hide(made[0]["lot"], made[1]["place"], made[2]["item"])
    assert [r.lot for r in stock(world.conn, SCOPE, limit=1)] == ["LOT-4"]
    assert stock(world.conn, SCOPE, lot="LOT-2") == []


def test_materials_items(world: World, hide: Callable[..., None]) -> None:
    masters = []
    for code in ("A", "B"):
        master = world.record("materials.ItemMaster", code, scope="company")
        world.row("cur_materials_item_master", id=master, scope="company", code=code)
        masters.append(master)
    copies = []
    for n in (1, 2):
        copy = world.record("materials.ProjectItem", f"P-{n}")
        world.row("cur_materials_project_item", id=copy, scope=SCOPE, item_master_id=masters[1])
        copies.append(copy)
    hide(masters[0], copies[0])
    assert [(r.code, r.projects) for r in items(world.conn, limit=1)] == [("B", 1)]


def test_isolations(world: World, hide: Callable[..., None]) -> None:
    point = world.record("engineering.Tag", "PT-1")
    made = {}
    for key, point_id in (("E1", None), ("E2", point), ("E3", None)):
        iso = world.record("permits.Isolation", key)
        world.row(
            "cur_permits_isolation",
            id=iso,
            scope=SCOPE,
            point_record_id=point_id,
            applied_at=datetime(2026, 1, 1),
        )
        made[key] = iso
    permits = [world.record(PERMIT, f"PTW-{n}", status="Active") for n in (1, 2)]
    for n, permit in enumerate(permits):
        world.row(
            "events",
            event_id=f"EV{n}",
            stream_id=permit,
            stream_type=PERMIT,
            event_type=PERMIT_ISOLATION_LINKED,
            stream_version=1,
            seq=n + 1,
            payload=f'{{"isolation_id": "{made["E3"]}"}}',
        )
    hide(made["E1"], point, permits[0])
    page = isolation_list(world.conn, SCOPE, limit=1)
    assert [(r.key, r.depends) for r in page.rows] == [("E3", 1)]
    assert page.total == 1


def test_register_pages_and_totals(world: World, hide: Callable[..., None]) -> None:
    made = []
    for n in range(1, 8):
        item = world.record("techreg.Item", f"K-{n}")
        world.row("cur_techreg_item", id=item, item_key=f"K-{n}", item_type="piping.weld")
        made.append(item)
    hide(made[0], made[2], made[3])
    record = TECHREG.record("Item")

    def page(limit: int, offset: int = 0) -> tuple[list[str], int]:
        found = reads.list_register(
            world.conn, record, SCOPE, today="2026-01-01", limit=limit, offset=offset
        )
        return [r["key"] for r in found.rows], found.total

    assert page(2) == (["K-2", "K-5"], 4)
    assert page(2, 1) == (["K-5", "K-6"], 4)
    assert page(2, 3) == (["K-7"], 4)
    assert page(2, 4) == ([], 4)
    assert page(500, cf.PAGE_ROWS_MAX) == ([], 4)  # past the page size: the filtered statement


def test_register_page_behind_many_hidden_rows(world: World, hide: Callable[..., None]) -> None:
    made = []
    for n in range(100, 180):
        item = world.record("techreg.Item", f"K-{n}")
        world.row("cur_techreg_item", id=item, item_key=f"K-{n}", item_type="piping.weld")
        made.append(item)
    hide(*made[:70])  # more than one wider read covers
    found = reads.list_register(
        world.conn, TECHREG.record("Item"), SCOPE, today="2026-01-01", limit=2, offset=1
    )
    assert ([r["key"] for r in found.rows], found.total) == (["K-171", "K-172"], 10)


def test_scaffolds(world: World, hide: Callable[..., None]) -> None:
    made = []
    for key in ("SC1", "SC2"):
        scaffold = world.record("scaffold.Scaffold", key, status="Erected")
        world.row("cur_scaffold_scaffold", id=scaffold)
        made.append(scaffold)
    hide(made[0])
    page = scaffold_list(world.conn, SCOPE, limit=1)
    assert [r.key for r in page.rows] == ["SC2"]
    assert page.total == 1
