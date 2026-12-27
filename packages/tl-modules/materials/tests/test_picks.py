"""The reads requisitions takes from materials (P2-REQ1-S1, ADR-0060 d2): ``pick_fifo``,
``item_facts``, ``po_cover`` and ``coverage``. Visible only; nothing here writes."""

from __future__ import annotations

import dataclasses
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import event, text
from tl_adapters.db import open_uow
from tl_core import confidentiality
from tl_core.modules import ConfidentialSource, load_modules, use_modules
from tl_core.util import new_ulid
from tl_mod_materials import api, picks
from tl_mod_materials.common import qty_text
from tl_mod_materials.handlers.movements import (
    ReserveStock,
    TransferStock,
    handle_reserve_stock,
    handle_transfer_stock,
)
from tl_mod_materials.handlers.po_lines import RecordPoLine, handle_record_po_line
from tl_mod_materials.handlers.receipts import (
    CreateReceipt,
    InspectReceipt,
    RejectReceipt,
    handle_create_receipt,
    handle_inspect_receipt,
    handle_reject_receipt,
)
from tl_testkit.materials import acc_s3

D = Decimal
NOV = "2026-11-"


class Yard:
    """A location tree, one flange item and the deliveries a test makes of it."""

    def __init__(self, w: acc_s3.World) -> None:
        self.w = w
        w.tree()
        self.code = w.code("FLG")
        self.item = w.item(self.code, category="flange")

    def lot(
        self,
        qty: str,
        day: int = 2,
        *,
        location: str = "LA",
        code: str | None = None,
        po_line: str | None = None,
    ) -> str:
        made = self.w.deliver(
            [{"item_code": code or self.code, "qty": qty}],
            location=location,
            received_on=f"{NOV}{day:02d}",
            po_line=po_line,
        )
        return self.w.lot(made.stream_id)

    def receipt_of(self, lot: str) -> str:
        row = self.w.one("SELECT receipt_id FROM cur_materials_lot WHERE id = :i", i=lot)
        return str(row["receipt_id"])

    def reserve(self, lot: str, qty: str, line: str, *, location: str = "LA") -> None:
        key = self.w.lot_key(lot)
        movement = acc_s3.mv(key, qty, from_location=location, mto_line_id=line)
        self.w.run(handle_reserve_stock, ReserveStock, movements=[movement])

    def move(self, lot: str, qty: str, to: str) -> None:
        movement = acc_s3.mv(self.w.lot_key(lot), qty, from_location="LA", to_location=to)
        self.w.run(handle_transfer_stock, TransferStock, movements=[movement])

    def po(self, number: str, qty: str, promised: str | None) -> str:
        return self.w.run(
            handle_record_po_line,
            RecordPoLine,
            po_number=number,
            line_no=1,
            item_code=self.code,
            qty_ordered=qty,
            uom="EA",
            promised_date=promised,
        ).stream_id

    def booked(self, qty: str) -> str:
        """A receipt still in Received: nothing in stock yet."""
        return self.w.run(
            handle_create_receipt,
            CreateReceipt,
            received_on=f"{NOV}05",
            location_code="LA",
            lines=[{"item_code": self.code, "qty": qty}],
        ).stream_id

    def pick(
        self,
        qty: str,
        *,
        location: str | None = None,
        wp: str | None = None,
        taken: api.Taken | None = None,
        item: str | None = None,
        uom: str = "EA",
        scope: str | None = None,
    ) -> list[api.Pick]:
        before = self.w.events()
        with open_uow(self.w.target, readonly=True) as uow:
            found = api.pick_fifo(
                uow.conn(),
                scope or self.w.project,
                project_item_id=item or self.item,
                uom=uom,
                qty=D(qty),
                location_id=location,
                work_package_id=wp,
                taken={} if taken is None else taken,
            )
        assert self.w.events() == before
        return found

    def cover(self, by_date: str | None = None, *, item: str | None = None) -> list[api.POCover]:
        before = self.w.events()
        with open_uow(self.w.target, readonly=True) as uow:
            found = api.po_cover(
                uow.conn(),
                self.w.project,
                project_item_id=item or self.item,
                uom="EA",
                by_date=by_date,
            )
        assert self.w.events() == before
        return found

    def coverage(
        self, *items: str, by_date: str | None = None, wp: str | None = None
    ) -> dict[str, api.Coverage]:
        before = self.w.events()
        with open_uow(self.w.target, readonly=True) as uow:
            found = api.coverage(
                uow.conn(), self.w.project, items=items, by_date=by_date, work_package_id=wp
            )
        assert self.w.events() == before
        return found

    def facts(self, *ids: str) -> dict[str, api.ItemFacts]:
        before = self.w.events()
        with open_uow(self.w.target, readonly=True) as uow:
            found = api.item_facts(uow.conn(), self.w.project, ids)
        assert self.w.events() == before
        return found

    def post(self, picks: list[api.Pick]) -> None:
        movements = [
            api.PostedMovement(
                kind="issue",
                scope=self.w.project,
                lot_key=p.lot_key,
                qty=qty_text(p.qty),
                uom="EA",
                from_location=p.location_code,
                mto_line_id=p.mto_line_id,
            )
            for p in picks
        ]
        with open_uow(self.w.target) as uow:
            api.post_movements(uow, movements, actor=acc_s3.ACTOR, source=acc_s3.SOURCE)


def got(picks: list[api.Pick]) -> list[tuple[str, str, Decimal, str | None]]:
    return [(p.lot_id, p.location_code, p.qty, p.mto_line_id) for p in picks]


def sql(w: acc_s3.World, statement: str, **params: Any) -> None:
    """A hand edit of a projected column, for a state no command makes."""
    with open_uow(w.target) as uow:
        uow.conn().execute(text(statement), params)


@contextmanager
def classes(w: acc_s3.World, *hidden: str) -> Iterator[None]:
    """Every record of the five kinds is ``internal``, the ``hidden`` ones ``restricted``; the
    block reads as the lowest viewer."""
    types = ["StockLot", "InventoryLocation", "MTOLine", "ProjectItem", "POLineRef", "Receipt"]
    names = ", ".join(f"'materials.{t}'" for t in types)
    with open_uow(w.target) as uow:
        conn = uow.conn()
        conn.execute(text("CREATE TABLE x_class (id TEXT PRIMARY KEY, cls TEXT)"))
        conn.execute(
            text(
                "INSERT INTO x_class SELECT id, 'internal' FROM cur_core_record "
                f"WHERE type IN ({names})"
            )
        )
        for record_id in hidden:
            conn.execute(
                text("UPDATE x_class SET cls = 'restricted' WHERE id = :i"), {"i": record_id}
            )
    source = ConfidentialSource(
        record_types=frozenset(f"materials.{t}" for t in types),
        table="x_class",
        id_column="id",
        class_column="cls",
    )
    changed = [
        dataclasses.replace(m, confidential=(source,)) if m.name == "materials" else m
        for m in load_modules()
    ]
    with use_modules(changed), confidentiality.use_viewer(confidentiality.LOWEST):
        yield


# --- order and scope -----------------------------------------------------------------------------


def test_order_by_received_date_then_created_then_id(world3: acc_s3.World) -> None:
    y = Yard(world3)
    late, early, same = y.lot("2", 9), y.lot("2", 2), y.lot("2", 9)
    assert got(y.pick("6")) == [
        (early, "LA", D(2), None),
        (late, "LA", D(2), None),
        (same, "LA", D(2), None),
    ]
    # the creation time decides before the id, and the id decides a tie
    stamp = "UPDATE cur_core_record SET created_at = :t WHERE id = :i"
    sql(world3, stamp, t="2030-01-01T00:00:00+00:00", i=late)
    sql(world3, stamp, t="2020-01-01T00:00:00+00:00", i=same)
    assert [p.lot_id for p in y.pick("6")] == [early, same, late]
    sql(world3, stamp, t="2030-01-01T00:00:00+00:00", i=same)
    assert [p.lot_id for p in y.pick("6")] == [early, *sorted([late, same])]


def test_ties_do_not_depend_on_the_order_of_the_rows(
    world3: acc_s3.World, monkeypatch: pytest.MonkeyPatch
) -> None:
    y = Yard(world3)
    one, two = y.lot("4"), y.lot("4")
    y.move(one, "2", "LB")
    y.move(two, "2", "LB")
    stamp = "UPDATE cur_core_record SET created_at = :t WHERE id IN (:a, :b)"
    sql(world3, stamp, t="2030-01-01T00:00:00+00:00", a=one, b=two)
    codes = {world3.id_of(c): c for c in ("LA", "LB")}
    real = picks._stock  # pyright: ignore[reportPrivateUsage]

    def backwards(*args: Any) -> list[Any]:
        """The rows by lot id and location code, last first: LB comes before LA."""
        rows = real(*args)
        return sorted(rows, key=lambda r: (str(r.lot_id), codes[str(r.location_id)]), reverse=True)

    monkeypatch.setattr(picks, "_stock", backwards)
    assert got(y.pick("8")) == [
        (lot, code, D(2), None) for lot in sorted([one, two]) for code in ("LA", "LB")
    ]


def test_a_pick_never_exceeds_the_quantity_asked(world3: acc_s3.World) -> None:
    y = Yard(world3)
    lot = y.lot("5")
    assert got(y.pick("1.0015")) == [(lot, "LA", D("1.001"), None)]
    assert y.pick("0.0009") == []


def test_split_across_lots_and_locations(world3: acc_s3.World) -> None:
    y = Yard(world3)
    a, b = y.lot("6", 2), y.lot("10", 9)
    y.move(a, "2", "LB")
    picks = y.pick("8")
    assert got(picks) == [(a, "LA", D(4), None), (a, "LB", D(2), None), (b, "LA", D(2), None)]
    assert [p.lot_key for p in picks] == [world3.lot_key(x) for x in (a, a, b)]
    assert [p.location_id for p in picks] == [world3.id_of(c) for c in ("LA", "LB", "LA")]
    assert sum(p.qty for p in y.pick("100")) == D(16)
    assert y.pick("0") == [] and y.pick("-1") == []


def test_location_and_its_subtree(world3: acc_s3.World) -> None:
    y = Yard(world3)
    a, b = y.lot("3", 2, location="LA"), y.lot("4", 9, location="LB")
    both = [(a, "LA", D(3), None), (b, "LB", D(4), None)]
    assert got(y.pick("9")) == both
    assert got(y.pick("9", location=world3.id_of("WH"))) == both
    assert got(y.pick("9", location=world3.id_of("LB"))) == [(b, "LB", D(4), None)]
    assert y.pick("9", location=new_ulid()) == []


def test_other_unit_voided_and_other_scope(world3: acc_s3.World) -> None:
    y = Yard(world3)
    a, b = y.lot("3", 2), y.lot("4", 9)
    sql(world3, "UPDATE cur_materials_lot SET uom = 'm' WHERE id = :i", i=a)
    assert got(y.pick("9")) == [(b, "LA", D(4), None)]
    assert y.coverage(y.item)[y.item].available == D(4)
    sql(world3, "UPDATE cur_core_record SET voided = :v WHERE id = :i", v=True, i=b)
    assert y.pick("9") == []
    assert y.pick("9", uom="m", scope="project:other") == []
    assert [p.lot_id for p in y.pick("9", uom="m")] == [a]


@contextmanager
def gone(w: acc_s3.World, how: str, table: str, record_id: str) -> Iterator[None]:
    """``record_id`` is voided, or its row of ``table`` is another project's, for the block."""
    if how == "voided":
        statement = "UPDATE cur_core_record SET voided = :v WHERE id = :i"
        there, away = False, True
    else:
        statement = f"UPDATE {table} SET scope = :v WHERE id = :i"
        there, away = w.project, "project:other"
    sql(w, statement, v=away, i=record_id)
    yield
    sql(w, statement, v=there, i=record_id)


@pytest.mark.parametrize("how", ["voided", "other_scope"])
def test_voided_and_other_scope_records_are_not_there(world3: acc_s3.World, how: str) -> None:
    y = Yard(world3)
    a, b = y.lot("5", 2), y.lot("4", 9, location="LB")
    wp = world3.create("awp.IWP", "P1-IWP-0001", "IWP 1")
    line = world3.mto_line(y.item, "4", work_package=wp)
    y.reserve(a, "2", line)
    po, booked = y.po("9001", "4", None), y.booked("1")
    full = [(a, "LA", D(2), line), (a, "LA", D(3), None), (b, "LB", D(4), None)]
    only_b = [(b, "LB", D(4), None)]
    assert got(y.pick("9", wp=wp)) == full
    assert y.coverage(y.item)[y.item].open_receipt

    with gone(world3, how, "cur_materials_mto_line", line):
        assert got(y.pick("9", wp=wp)) == full[1:]
    with gone(world3, how, "cur_materials_project_item", y.item):
        assert y.facts(y.item) == {}
        assert y.cover() == []
        assert y.coverage(y.item) == {}
        assert y.pick("9") == []
    with gone(world3, how, "cur_materials_po_line", po):
        assert y.cover() == []
        assert y.coverage(y.item)[y.item].po_lines == ()
    with gone(world3, how, "cur_materials_receipt", booked):
        assert not y.coverage(y.item)[y.item].open_receipt
    with gone(world3, how, "cur_materials_receipt", y.receipt_of(a)):
        assert [p.lot_id for p in y.pick("9")] == [b, a]
    for table, record_id in [
        ("cur_materials_lot", a),
        ("cur_materials_location", world3.id_of("LA")),
    ]:
        with gone(world3, how, table, record_id):
            assert got(y.pick("9", wp=wp)) == only_b
            assert y.coverage(y.item)[y.item].available == D(4)
    assert got(y.pick("9", wp=wp)) == full


# --- reservations and the taken ledger -----------------------------------------------------------


def test_own_reservation_first_and_the_issue_lowers_it(world3: acc_s3.World) -> None:
    y = Yard(world3)
    old, new = y.lot("5", 2), y.lot("5", 9)
    wp = world3.create("awp.IWP", "P1-IWP-0001", "IWP 1")
    line = world3.mto_line(y.item, "4", work_package=wp)
    y.reserve(new, "3", line)
    picks = y.pick("7", wp=wp)
    assert got(picks) == [(new, "LA", D(3), line), (old, "LA", D(4), None)]
    # no work package: the reservation is not this caller's
    assert got(y.pick("10")) == [(old, "LA", D(5), None), (new, "LA", D(2), None)]
    y.post(picks)
    assert world3.balance(new, "LA") == (D(2), D(0), D(2))
    assert world3.balance(old, "LA") == (D(1), D(0), D(1))


def test_reservations_of_one_lot_by_line_id(world3: acc_s3.World) -> None:
    y = Yard(world3)
    lot = y.lot("5")
    wp = world3.create("awp.IWP", "P1-IWP-0001", "IWP 1")
    lines = [world3.mto_line(y.item, "4", work_package=wp, n=n) for n in (1, 2)]
    for line in reversed(sorted(lines)):
        y.reserve(lot, "1", line)
    assert [p.mto_line_id for p in y.pick("2", wp=wp)] == sorted(lines)


def test_another_work_packages_reservation_is_never_taken(world3: acc_s3.World) -> None:
    y = Yard(world3)
    lot = y.lot("5")
    mine = world3.create("awp.IWP", "P1-IWP-0001", "IWP 1")
    theirs = world3.create("awp.IWP", "P1-IWP-0002", "IWP 2")
    line = world3.mto_line(y.item, "5", work_package=theirs)
    y.reserve(lot, "5", line)
    assert y.pick("1", wp=mine) == []
    assert y.pick("1") == []
    assert y.coverage(y.item)[y.item].available == D(0)


def test_two_calls_with_one_taken_post_as_one_batch(world3: acc_s3.World) -> None:
    y = Yard(world3)
    a, b = y.lot("6", 2), y.lot("2", 9)
    wp = world3.create("awp.IWP", "P1-IWP-0001", "IWP 1")
    line = world3.mto_line(y.item, "4", work_package=wp)
    y.reserve(a, "2", line)
    taken: api.Taken = {}
    first = y.pick("5", wp=wp, taken=taken)
    second = y.pick("7", wp=wp, taken=taken)
    assert got(first) == [(a, "LA", D(2), line), (a, "LA", D(3), None)]
    assert got(second) == [(a, "LA", D(1), None), (b, "LA", D(2), None)]
    where = world3.id_of("LA")
    assert taken == {(a, where, line): D(2), (a, where, None): D(4), (b, where, None): D(2)}
    assert y.pick("1", wp=wp, taken=taken) == []
    y.post(first + second)
    assert world3.balance(a, "LA") in (None, (D(0), D(0), D(0)))
    assert world3.balance(b, "LA") in (None, (D(0), D(0), D(0)))


# --- hidden answers as absent --------------------------------------------------------------------


def test_hidden_lot_and_receipt(world3: acc_s3.World) -> None:
    y = Yard(world3)
    a, b, c = y.lot("3", 2), y.lot("4", 9), y.lot("5", 12)
    with classes(world3, a, y.receipt_of(b)):
        # b's receipt is not there, so b has no received date and sorts last
        assert got(y.pick("20")) == [(c, "LA", D(5), None), (b, "LA", D(4), None)]
        assert y.coverage(y.item)[y.item].available == D(9)


def test_hidden_location(world3: acc_s3.World) -> None:
    y = Yard(world3)
    y.lot("3", 2, location="LA")
    b = y.lot("4", 9, location="LB")
    warehouse, la = world3.id_of("WH"), world3.id_of("LA")
    with classes(world3, la):
        assert got(y.pick("9")) == [(b, "LB", D(4), None)]
        assert y.pick("9", location=la) == y.pick("9", location=new_ulid()) == []
        assert got(y.pick("9", location=warehouse)) == [(b, "LB", D(4), None)]
        assert y.coverage(y.item)[y.item].available == D(4)


def test_hidden_parent_location(world3: acc_s3.World) -> None:
    y = Yard(world3)
    y.lot("3", 2)
    warehouse = world3.id_of("WH")
    with classes(world3, warehouse):
        assert y.pick("9", location=warehouse) == []
        assert y.pick("9", location=world3.id_of("P1")) == []


def test_hidden_mto_line_stays_reserved(world3: acc_s3.World) -> None:
    y = Yard(world3)
    lot = y.lot("5")
    wp = world3.create("awp.IWP", "P1-IWP-0001", "IWP 1")
    line = world3.mto_line(y.item, "4", work_package=wp)
    y.reserve(lot, "3", line)
    with classes(world3, line):
        assert got(y.pick("9", wp=wp)) == [(lot, "LA", D(2), None)]


def test_hidden_item_answers_as_unknown(world3: acc_s3.World) -> None:
    y = Yard(world3)
    y.lot("5")
    y.po("9001", "4", None)
    other = world3.item(world3.code("OTH"))
    unknown = new_ulid()
    with classes(world3, y.item):
        assert y.pick("1") == y.pick("1", item=unknown) == []
        assert y.cover() == y.cover(item=unknown) == []
        assert set(y.facts(y.item, other, unknown)) == {other}
        assert set(y.coverage(y.item, other, unknown)) == {other}


def test_hidden_po_line_and_receipt_in_cover(world3: acc_s3.World) -> None:
    y = Yard(world3)
    shown, secret = y.po("9001", "4", f"{NOV}20"), y.po("9002", "6", f"{NOV}01")
    booked = y.booked("2")
    with classes(world3, secret, booked):
        assert [c.po_line_id for c in y.cover()] == [shown]
        found = y.coverage(y.item)[y.item]
        assert not found.open_receipt
        assert [c.po_line_id for c in found.po_lines] == [shown]


# --- items, PO cover and coverage ----------------------------------------------------------------


def test_item_facts(world3: acc_s3.World) -> None:
    y = Yard(world3)
    glove = world3.item(world3.code("GLV"), uom="kg", consumable=True)
    assert y.facts(y.item, glove, new_ulid()) == {
        y.item: api.ItemFacts(code=y.code, uom="EA", consumable=False),
        glove: api.ItemFacts(code=world3.code("GLV"), uom="kg", consumable=True),
    }
    assert y.facts() == {}


def test_po_cover_order_and_open_quantity(world3: acc_s3.World) -> None:
    y = Yard(world3)
    undated = y.po("9001", "4", None)
    later = y.po("9002", "6", f"{NOV}20")
    sooner = y.po("9003", "7", f"{NOV}10")
    y.po("9004", "3", f"{NOV}01")
    y.lot("3", po_line="9004-1")
    y.lot("2.5", po_line="9003-1")
    assert y.cover() == [
        api.POCover(sooner, f"{NOV}10", D("4.5")),
        api.POCover(later, f"{NOV}20", D(6)),
        api.POCover(undated, None, D(4)),
    ]
    assert [c.po_line_id for c in y.cover(f"{NOV}10")] == [sooner]
    assert y.cover(f"{NOV}09") == []
    sql(world3, "UPDATE cur_materials_po_line SET uom = 'm' WHERE id = :i", i=later)
    assert [c.po_line_id for c in y.cover()] == [sooner, undated]


def test_coverage(world3: acc_s3.World) -> None:
    y = Yard(world3)
    other_code = world3.code("OTH")
    other = world3.item(other_code)
    a = y.lot("5")
    y.lot("2", location="LB")
    wp = world3.create("awp.IWP", "P1-IWP-0001", "IWP 1")
    y.reserve(a, "1", world3.mto_line(y.item, "1", work_package=wp))
    line = y.po("9001", "4", f"{NOV}20")
    y.po("9002", "4", f"{NOV}25")
    assert y.coverage(y.item, other, by_date=f"{NOV}20") == {
        y.item: api.Coverage(D(6), False, (api.POCover(line, f"{NOV}20", D(4)),)),
        other: api.Coverage(D(0), False, ()),
    }
    booked = y.booked("3")
    assert y.coverage(y.item)[y.item].open_receipt
    world3.run(handle_inspect_receipt, InspectReceipt, stream_id=booked)
    assert world3.status(booked)[0] == "Inspected"
    assert y.coverage(y.item)[y.item].open_receipt
    world3.run(handle_reject_receipt, RejectReceipt, stream_id=booked, reason="wrong item")
    assert not y.coverage(y.item)[y.item].open_receipt
    assert y.coverage() == {}


def test_coverage_counts_what_is_reserved_for_the_work_package(world3: acc_s3.World) -> None:
    y = Yard(world3)
    a = y.lot("5")
    y.lot("2", location="LB")
    wp = world3.create("awp.IWP", "P1-IWP-0001", "IWP 1")
    other = world3.create("awp.IWP", "P1-IWP-0002", "IWP 2")
    mine = world3.mto_line(y.item, "1.5", work_package=wp, n=1)
    y.reserve(a, "1.5", mine)
    y.reserve(a, "1", world3.mto_line(y.item, "1", work_package=other, n=2))
    assert y.coverage(y.item)[y.item].available == D("4.5")
    assert y.coverage(y.item, wp=wp)[y.item].available == D(6)
    assert y.coverage(y.item, wp=other)[y.item].available == D("5.5")
    with classes(world3, mine):  # a hidden line's reservation stays reserved
        assert y.coverage(y.item, wp=wp)[y.item].available == D("4.5")
    sql(world3, "DROP TABLE x_class")
    with classes(world3, a):  # and nothing of a hidden lot comes back through it
        assert y.coverage(y.item, wp=wp)[y.item].available == D(2)
    sql(world3, "UPDATE cur_core_record SET voided = :y WHERE id = :i", y=True, i=mine)
    assert y.coverage(y.item, wp=wp)[y.item].available == D("4.5")


def test_coverage_statements_do_not_grow_with_the_items(world3: acc_s3.World) -> None:
    y = Yard(world3)
    items = [y.item]
    y.lot("1")
    for n in range(24):
        code = world3.code(f"I{n}")
        items.append(world3.item(code))
        y.lot("1", code=code)

    wp = world3.create("awp.IWP", "P1-IWP-0001", "IWP 1")

    def statements(count: int, work_package_id: str | None = None) -> int:
        seen: list[str] = []

        def watch(conn: Any, cursor: Any, statement: str, *rest: Any) -> None:
            seen.append(statement)

        with open_uow(world3.target, readonly=True) as uow:
            conn = uow.conn()
            event.listen(conn, "before_cursor_execute", watch)
            try:
                found = api.coverage(
                    conn,
                    world3.project,
                    items=items[:count],
                    by_date=None,
                    work_package_id=work_package_id,
                )
            finally:
                event.remove(conn, "before_cursor_execute", watch)
        assert len(found) == count and all(c.available == D(1) for c in found.values())
        return len(seen)

    with classes(world3):
        assert statements(2) == statements(25)
        assert statements(2, wp) == statements(25, wp)
