"""What another module reads to plan an issue or judge a shortage (P2-REQ1-S1, ADR-0060 d2).

Four read-only calls, re-exported by ``tl_mod_materials.api``, so that no other module reads a
``cur_materials_*`` table (ADR-0010). All of them read as the **context viewer** (ADR-0016): a lot,
location, take-off line, item, PO line or receipt that the viewer may not read, that is voided or
that belongs to another scope is not there, and nothing in an answer tells these apart from a
record that never existed. A hidden line's reservation stays reserved. Nothing here writes, nothing
checks an access word, and quantities are added in Python as ``Decimal`` (3 places).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal
from typing import Any

from sqlalchemy import Connection, bindparam, text
from tl_core.confidentiality import hidden_among

from tl_mod_materials.common import ZERO, dec
from tl_mod_materials.limits import QTY_STEP
from tl_mod_materials.names import (
    LOCATION_TABLE,
    LOT_TABLE,
    MTO_LINE_TABLE,
    PO_LINE_TABLE,
    PROJECT_ITEM_TABLE,
    RECEIPT_LINE_TABLE,
    RECEIPT_TABLE,
    RESERVATION_TABLE,
    STOCK_TABLE,
)
from tl_mod_materials.views import _subtree  # pyright: ignore[reportPrivateUsage]

#: What earlier picks of the same batch claimed: ``(lot_id, location_id, mto_line_id or None)``.
Taken = dict[tuple[str, str, str | None], Decimal]


@dataclass(frozen=True)
class Pick:
    """Stock to issue from one lot at one location, against ``mto_line_id``'s reservation or
    (``None``) from free stock."""

    lot_id: str
    lot_key: str
    location_id: str
    location_code: str
    qty: Decimal
    mto_line_id: str | None


@dataclass(frozen=True)
class ItemFacts:
    """A project item's code, unit and consumable flag."""

    code: str
    uom: str
    consumable: bool


@dataclass(frozen=True)
class POCover:
    """A PO line with something still to come."""

    po_line_id: str
    promised_date: str | None
    open_qty: Decimal


@dataclass(frozen=True)
class Coverage:
    """What covers a shortage of one item: free stock, a receipt not yet decided, PO lines."""

    available: Decimal
    open_receipt: bool
    po_lines: tuple[POCover, ...]


def _rows(conn: Connection, sql: str, **params: Any) -> list[Any]:
    """The rows of ``sql``; a list parameter is bound as an ``IN`` list."""
    statement = text(sql)
    for name, value in params.items():
        if isinstance(value, list):
            statement = statement.bindparams(bindparam(name, expanding=True))
    return list(conn.execute(statement, params))


def _shown(conn: Connection, rows: list[Any], column: str = "id") -> list[Any]:
    """The rows whose record in ``column`` the context viewer may read (one question a call)."""
    hidden = hidden_among(conn, [str(getattr(r, column)) for r in rows])
    return [r for r in rows if str(getattr(r, column)) not in hidden]


def item_facts(conn: Connection, scope: str, ids: Sequence[str]) -> dict[str, ItemFacts]:
    """The facts of the project items among ``ids``; an item that is not there has no entry."""
    if not ids:
        return {}
    rows = _rows(
        conn,
        f"SELECT t.id, r.key, t.uom, t.consumable FROM {PROJECT_ITEM_TABLE} t "
        "JOIN cur_core_record r ON r.id = t.id "
        "WHERE t.scope = :scope AND r.voided = :no AND t.id IN :ids",
        scope=scope,
        no=False,
        ids=list(ids),
    )
    return {
        str(r.id): ItemFacts(code=str(r.key), uom=str(r.uom), consumable=bool(r.consumable))
        for r in _shown(conn, rows)
    }


def _stock(conn: Connection, scope: str, items: list[str]) -> list[Any]:
    """The balances of the lots of ``items`` whose lot the viewer may read."""
    rows = _rows(
        conn,
        "SELECT s.lot_id, s.location_id, s.on_hand, s.reserved, l.project_item_id, l.uom, "
        "l.receipt_id, r.key AS lot_key, r.created_at "
        f"FROM {STOCK_TABLE} s JOIN {LOT_TABLE} l ON l.id = s.lot_id "
        "JOIN cur_core_record r ON r.id = l.id "
        "WHERE l.scope = :scope AND r.voided = :no AND l.project_item_id IN :items",
        scope=scope,
        no=False,
        items=items,
    )
    return _shown(conn, rows, "lot_id")


def _locations(conn: Connection, scope: str) -> dict[str, Any]:
    """The project's locations the viewer may read, by id (retired ones included)."""
    rows = _rows(
        conn,
        f"SELECT t.id, t.parent_id, t.code FROM {LOCATION_TABLE} t "
        "JOIN cur_core_record r ON r.id = t.id WHERE t.scope = :scope AND r.voided = :no",
        scope=scope,
        no=False,
    )
    return {str(r.id): r for r in _shown(conn, rows)}


def _received_on(conn: Connection, scope: str, receipts: list[str]) -> dict[str, str]:
    if not receipts:
        return {}
    rows = _rows(
        conn,
        f"SELECT t.id, t.received_on FROM {RECEIPT_TABLE} t "
        "JOIN cur_core_record r ON r.id = t.id "
        "WHERE t.scope = :scope AND r.voided = :no AND t.id IN :ids",
        scope=scope,
        no=False,
        ids=receipts,
    )
    return {str(r.id): str(r.received_on) for r in _shown(conn, rows)}


def _reservations(
    conn: Connection, scope: str, items: list[str], work_package_id: str
) -> list[Any]:
    """The reservations of the work package's take-off lines of ``items`` the viewer may read."""
    rows = _rows(
        conn,
        f"SELECT x.lot_id, x.location_id, x.mto_line_id, x.qty FROM {RESERVATION_TABLE} x "
        f"JOIN {MTO_LINE_TABLE} l ON l.id = x.mto_line_id "
        "JOIN cur_core_record r ON r.id = l.id "
        "WHERE l.scope = :scope AND r.voided = :no AND l.project_item_id IN :items "
        "AND l.work_package_id = :wp",
        scope=scope,
        no=False,
        items=items,
        wp=work_package_id,
    )
    return _shown(conn, rows, "mto_line_id")


def _reserved_for(
    conn: Connection, scope: str, item: str, work_package_id: str
) -> dict[tuple[str, str], list[tuple[str, Decimal]]]:
    """``(lot, location)`` to ``(line id, quantity)`` of the work package's lines of the item,
    by line id."""
    rows = _reservations(conn, scope, [item], work_package_id)
    found: dict[tuple[str, str], list[tuple[str, Decimal]]] = {}
    for r in sorted(rows, key=lambda x: str(x.mto_line_id)):
        key = (str(r.lot_id), str(r.location_id))
        found.setdefault(key, []).append((str(r.mto_line_id), dec(r.qty)))
    return found


def pick_fifo(
    conn: Connection,
    scope: str,
    *,
    project_item_id: str,
    uom: str,
    qty: Decimal,
    location_id: str | None,
    work_package_id: str | None,
    taken: Taken,
) -> list[Pick]:
    """Up to ``qty`` of the item, oldest stock first, as issues ``post_movements`` accepts in order.

    First the reservations of the take-off lines of ``work_package_id``, then free stock; another
    work package's reservation is never taken. ``location_id`` limits to it and all below it.
    ``taken`` is subtracted from what is there and extended by the answer, so the calls of one
    batch never claim the same stock. The answer is short of ``qty`` when the stock is.
    """
    want = qty.quantize(QTY_STEP, rounding=ROUND_DOWN)  # a pick never exceeds ``qty``
    if want <= ZERO or project_item_id not in item_facts(conn, scope, [project_item_id]):
        return []
    stock = [r for r in _stock(conn, scope, [project_item_id]) if str(r.uom) == uom]
    if not stock:
        return []
    locations = _locations(conn, scope)
    inside = set(locations)
    if location_id is not None:
        if location_id not in locations:
            return []
        inside = _subtree(list(locations.values()), location_id)
    stock = [r for r in stock if str(r.location_id) in inside]
    dates = _received_on(conn, scope, sorted({str(r.receipt_id) for r in stock}))

    def age(r: Any) -> tuple[bool, str, Any, str, str]:
        received = dates.get(str(r.receipt_id))
        return (
            received is None,
            received or "",
            r.created_at,
            str(r.lot_id),
            str(locations[str(r.location_id)].code),
        )

    stock.sort(key=age)
    reserved = (
        {}
        if work_package_id is None
        else _reserved_for(conn, scope, project_item_id, work_package_id)
    )
    picks: list[Pick] = []

    def take(row: Any, line: str | None, there: Decimal) -> None:
        nonlocal want
        key = (str(row.lot_id), str(row.location_id), line)
        amount = min(there - taken.get(key, ZERO), want)
        if amount <= ZERO:
            return
        taken[key] = taken.get(key, ZERO) + amount
        want -= amount
        code = str(locations[key[1]].code)
        picks.append(Pick(key[0], str(row.lot_key), key[1], code, amount, line))

    for row in stock:
        for line, held in reserved.get((str(row.lot_id), str(row.location_id)), []):
            take(row, line, held)
    for row in stock:
        take(row, None, dec(row.on_hand) - dec(row.reserved))
    return picks


def _po_lines(
    conn: Connection, scope: str, units: dict[str, str], by_date: str | None
) -> dict[str, list[POCover]]:
    """The open PO lines of each item of ``units`` (item id to unit), by promised date, then id;
    undated last."""
    if not units:
        return {}
    rows = _rows(
        conn,
        "SELECT t.id, t.project_item_id, t.uom, t.qty_ordered, t.qty_received, t.promised_date "
        f"FROM {PO_LINE_TABLE} t JOIN cur_core_record r ON r.id = t.id "
        "WHERE t.scope = :scope AND r.voided = :no AND t.project_item_id IN :items",
        scope=scope,
        no=False,
        items=list(units),
    )
    found: dict[str, list[POCover]] = {}
    for r in _shown(conn, rows):
        open_qty = dec(r.qty_ordered) - dec(r.qty_received)
        promised = None if r.promised_date is None else str(r.promised_date)
        if str(r.uom) != units[str(r.project_item_id)] or open_qty <= ZERO:
            continue
        if by_date is not None and (promised is None or promised > by_date):
            continue
        found.setdefault(str(r.project_item_id), []).append(POCover(str(r.id), promised, open_qty))
    for lines in found.values():
        lines.sort(key=lambda c: (c.promised_date is None, c.promised_date or "", c.po_line_id))
    return found


def po_cover(
    conn: Connection, scope: str, *, project_item_id: str, uom: str, by_date: str | None
) -> list[POCover]:
    """The item's PO lines in ``uom`` with something still to come; with ``by_date`` only those
    promised on or before it."""
    if project_item_id not in item_facts(conn, scope, [project_item_id]):
        return []
    return _po_lines(conn, scope, {project_item_id: uom}, by_date).get(project_item_id, [])


def coverage(
    conn: Connection,
    scope: str,
    *,
    items: Sequence[str],
    by_date: str | None,
    work_package_id: str | None = None,
) -> dict[str, Coverage]:
    """Per item of ``items``, in the item's unit: free stock, whether a receipt not yet decided
    holds it, and its ``po_cover``. With ``work_package_id``, what is available also counts what
    is reserved for take-off lines of that work package (a pick takes it first). An item that is
    not there has no entry. The number of statements does not grow with the number of items."""
    facts = item_facts(conn, scope, items)
    if not facts:
        return {}
    units = {item: found.uom for item, found in facts.items()}
    stock = _stock(conn, scope, list(units))
    locations = _locations(conn, scope) if stock else {}
    free = dict.fromkeys(units, ZERO)
    counted: dict[tuple[str, str], str] = {}  # (lot, location) that counts, to its item
    for r in stock:
        item = str(r.project_item_id)
        if str(r.location_id) in locations and str(r.uom) == units[item]:
            free[item] += dec(r.on_hand) - dec(r.reserved)
            counted[(str(r.lot_id), str(r.location_id))] = item
    if work_package_id is not None and counted:
        for r in _reservations(conn, scope, list(units), work_package_id):
            held = counted.get((str(r.lot_id), str(r.location_id)))
            if held is not None:
                free[held] += dec(r.qty)
    # open as ``readiness._OPEN_RECEIPTS``: Received (status NULL) or Inspected
    receipts = _rows(
        conn,
        f"SELECT x.project_item_id, t.id FROM {RECEIPT_LINE_TABLE} x "
        f"JOIN {RECEIPT_TABLE} t ON t.id = x.receipt_id "
        "JOIN cur_core_record r ON r.id = t.id "
        "WHERE t.scope = :scope AND r.voided = :no "
        "AND (r.status IS NULL OR r.status IN ('Received', 'Inspected')) "
        "AND x.project_item_id IN :items",
        scope=scope,
        no=False,
        items=list(units),
    )
    expected = {str(r.project_item_id) for r in _shown(conn, receipts)}
    lines = _po_lines(conn, scope, units, by_date)
    return {
        item: Coverage(free[item], item in expected, tuple(lines.get(item, []))) for item in units
    }


__all__ = [
    "Coverage",
    "ItemFacts",
    "POCover",
    "Pick",
    "Taken",
    "coverage",
    "item_facts",
    "pick_fifo",
    "po_cover",
]
