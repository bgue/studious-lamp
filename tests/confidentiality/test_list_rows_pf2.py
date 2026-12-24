"""P2-REGISTER PF2: each list whose class filter was moved to the rows it reads leaves out what that
filter names, column by column, before the limit and out of the total.

The rows are plain rows in the tables the list reads. "Hidden" is set here: ``hidden_sql`` is
replaced by one that hides exactly the ids of a test, so a filter that names another column (and so
never meets the id) fails it. What is hidden for whom is the core's own tests.
P2-REGISTER PF3 adds the register lists, the
filtered ones in both forms of the filter (a lookup by row, or the ledger's set)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy import event
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.kit import reads
from tl_mod_awp.iwp_views import iwp_detail, iwp_list
from tl_mod_awp.views import cwp_detail, cwp_list
from tl_mod_forms.views import submission_list
from tl_mod_materials.views import items, stock
from tl_mod_permits.iso_views import isolation_list
from tl_mod_permits.names import PERMIT, PERMIT_ISOLATION_LINKED
from tl_mod_permits.views import permit_list
from tl_mod_quality.insp_views import checklist_list, inspection_detail, inspection_list
from tl_mod_quality.views import punch_list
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


def test_iwps(world: World, hide: Callable[..., None], form: None) -> None:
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


def test_permits(world: World, hide: Callable[..., None]) -> None:
    made = []
    for key in ("PTW-1", "PTW-2"):
        permit = world.record(PERMIT, key)
        world.row("cur_permits_permit", id=permit, scope=SCOPE)
        made.append(permit)
    hide(made[0])
    page = permit_list(world.conn, SCOPE, now=datetime(2026, 1, 1, tzinfo=UTC), limit=1)
    assert [r.key for r in page.rows] == ["PTW-2"]
    assert page.total == 1


def test_punch(world: World, hide: Callable[..., None]) -> None:
    source = world.record("engineering.Tag", "PT-1")
    made = []
    for key in ("P1", "P2"):
        item = world.record("quality.PunchItem", key)
        world.row("cur_quality_punch_item", id=item, scope=SCOPE, source_id=source)
        made.append(item)
    hide(made[0])
    page = punch_list(world.conn, SCOPE, limit=1)
    assert [r.key for r in page.rows] == ["P2"]
    assert page.total == 1


@pytest.fixture(params=[cf.EACH_ROWS_MAX, 0], ids=["by-row", "by-set"])
def form(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cf, "EACH_ROWS_MAX", request.param)


def _register(world: World, type_: str, table: str) -> list[str]:
    made = []
    for key in ("K1", "K2", "K3"):
        made.append(world.record(type_, key))
        world.row(table, id=made[-1], scope=SCOPE)
    return made


@pytest.mark.parametrize("name", ["technical_register", "scaffolds"])
def test_kit_registers(world: World, hide: Callable[..., None], form: None, name: str) -> None:
    type_, table = (
        ("techreg.Item", "cur_techreg_item")
        if name == "technical_register"
        else ("scaffold.Scaffold", "cur_scaffold_scaffold")
    )
    made = _register(world, type_, table)

    def page(**more: Any) -> tuple[list[str], int]:
        if name == "scaffolds":
            got = scaffold_list(world.conn, SCOPE, **more)
            return [r.key for r in got.rows], got.total
        record = TECHREG.record("Item")
        found = reads.list_register(world.conn, record, SCOPE, today="2026-01-01", **more)
        return [r["key"] for r in found.rows], found.total

    hide(made[0], made[1])  # the two first in key order
    assert page(limit=1) == (["K3"], 1)
    assert page(limit=1, offset=1) == ([], 1)  # past the visible rows: the total still counts them
    assert page(offset=10) == ([], 1)
    hide(*made)
    assert page() == ([], 0)
    assert page(offset=2) == ([], 0)


def test_punch_in_either_form(world: World, hide: Callable[..., None], form: None) -> None:
    made = _register(world, "quality.PunchItem", "cur_quality_punch_item")
    hide(made[0], made[1])
    page = punch_list(world.conn, SCOPE, limit=1)
    assert ([r.key for r in page.rows], page.total) == (["K3"], 1)
    past = punch_list(world.conn, SCOPE, offset=5)
    assert (past.rows, past.total) == ([], 1)


def test_checklists(world: World, hide: Callable[..., None]) -> None:
    made = _register(world, "quality.Checklist", "cur_quality_checklist")
    hide(made[0], made[1])
    page = checklist_list(world.conn, SCOPE, limit=1)
    assert ([r.key for r in page.rows], page.total) == (["K3"], 1)


def test_materials_items(world: World, hide: Callable[..., None]) -> None:
    made = []
    for n in (1, 2):
        item = world.record("materials.ItemMaster", f"IM-{n}", scope="company")
        world.row("cur_materials_item_master", id=item, scope="company", code=f"C-{n}")
        made.append(item)
    copies = []
    for n, scope in enumerate((SCOPE, "project:P2")):
        copy = world.record("materials.ProjectItem", f"PI-{n}", scope=scope)
        world.row("cur_materials_project_item", id=copy, scope=scope, item_master_id=made[1])
        copies.append(copy)
    hide(made[0], copies[0])  # an item, and one project's copy of the other
    assert [(r.code, r.projects) for r in items(world.conn, limit=1)] == [("C-2", 1)]


def test_cwps(world: World, hide: Callable[..., None]) -> None:
    cwa = world.record("awp.CWA", "CWA-1")
    world.row("cur_awp_cwa", id=cwa, scope=SCOPE, code="A-1")
    made = []
    for key in ("CWP-1", "CWP-2"):
        cwp = world.record("awp.CWP", key)
        world.row("cur_awp_cwp", id=cwp, scope=SCOPE, cwa_id=cwa)
        made.append(cwp)
    hide(made[0], cwa)
    assert [(r.number, r.cwa) for r in cwp_list(world.conn, SCOPE)] == [("CWP-2", None)]
    assert cwp_detail(world.conn, SCOPE, "CWP-1") is None


@contextmanager
def _statements(conn: sa.Connection) -> Iterator[list[tuple[str, Any]]]:
    """Every statement ``conn`` runs in the block, with its parameters as the driver gets them."""
    seen: list[tuple[str, Any]] = []

    def keep(_conn: Any, _cursor: Any, statement: str, parameters: Any, *_: Any) -> None:
        seen.append((statement, parameters))

    event.listen(conn, "before_cursor_execute", keep)
    try:
        yield seen
    finally:
        event.remove(conn, "before_cursor_execute", keep)


def test_the_count_that_picks_the_form_is_bounded_and_not_returned(
    world: World, hide: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """PF3 round 2: ``not_hidden_for`` reads at most ``EACH_ROWS_MAX + 1`` rows and answers with
    the clause and its parameters only."""
    monkeypatch.setattr(cf, "EACH_ROWS_MAX", 5)
    made = [world.record("quality.PunchItem", f"K{n}") for n in range(40)]
    rows = "FROM cur_core_record r WHERE r.id IN :ids"
    reader = cf.Viewer(actor="user:a", level=0, account="user:a")
    with _statements(world.conn) as seen, cf.system_view():  # hides nothing: no count
        assert cf.not_hidden_for(world.conn, "r.id", rows, {"ids": made}) == ("1 = 1", {})
    assert seen == []
    hide(made[0])
    for ids, form in ((made, cf.not_hidden), (made[:5], cf.not_hidden_each)):
        with _statements(world.conn) as seen:
            got = cf.not_hidden_for(world.conn, "r.id", rows, {"ids": ids}, reader)
        assert got == form("r.id", reader)
        ((statement, parameters),) = seen
        assert world.conn.exec_driver_sql(statement, parameters).scalar_one() == min(len(ids), 6)


@pytest.mark.parametrize("name", ["technical_register", "scaffolds", "punch", "iwps"])
def test_no_statement_reads_rows_without_the_filter(
    world: World, hide: Callable[..., None], form: None, name: str
) -> None:
    """PF3 round 2: every statement of the list that reads records or the list's own table holds
    the class filter, but for the core's bounded count. The kit reads the keys of the records a row
    refers to by id, after the hidden ids are taken out."""
    type_, table = {
        "technical_register": ("techreg.Item", "cur_techreg_item"),
        "scaffolds": ("scaffold.Scaffold", "cur_scaffold_scaffold"),
        "punch": ("quality.PunchItem", "cur_quality_punch_item"),
        "iwps": ("awp.IWP", "cur_awp_iwp"),
    }[name]
    made = _register(world, type_, table)
    member = world.record("awp.ScopeItem", "SI-1")
    world.row(
        "cur_links", link_id="01LINK", from_id=member, to_id=made[2], relation="scoped_to",
        source="rule", status="active",
    )  # fmt: skip
    hide(made[0])
    calls: dict[str, Callable[[], Any]] = {
        "technical_register": lambda: (
            reads.list_register(world.conn, TECHREG.record("Item"), SCOPE, today="2026-01-01").rows
        ),
        "scaffolds": lambda: scaffold_list(world.conn, SCOPE).rows,
        "punch": lambda: punch_list(world.conn, SCOPE).rows,
        "iwps": lambda: iwp_list(world.conn, SCOPE),
    }
    with _statements(world.conn) as seen:
        assert len(calls[name]()) == 2
    keys = "SELECT id, key, title FROM cur_core_record WHERE id IN ("
    bounded = f" LIMIT {cf.EACH_ROWS_MAX + 1}) AS k_rows"
    reading = [s for s, _ in seen if "cur_core_record" in s or table in s]
    counts = [s for s in reading if s.startswith("SELECT COUNT(*) FROM (SELECT 1 FROM ")]
    assert counts and all(s.endswith(bounded) for s in counts)
    for statement, parameters in seen:
        if statement not in reading or statement in counts or made[0] in statement:
            continue
        assert statement.startswith(keys) and made[0] not in str(parameters), statement
