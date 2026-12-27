"""Read views of the requisitions module: the requisition list and detail, the work order list and
detail. Nothing here writes, and no access word is checked (the entry points check it).

Every function takes ``viewer=`` keyword-only; its default is ``confidentiality.LOWEST``, never the
ambient viewer. The hidden filter is the one ``api.py`` applies, inside the statement and before
``LIMIT``: a hidden requisition (or the work order of one) is absent from lists, and its detail is
``None``, as a missing one is. Limits are clamped to 1..``MAX_LIMIT``; an unknown kind is a
``ValueError``. A list runs at most one statement per kind.

The class filter costs what the list holds, not what the ledger holds (P2-REGISTER PF1):
``requisition_list`` reads its own table first (``CROSS JOIN`` fixes that order in SQLite) and the
filter names that table's id, so it is run for the scope's requisitions and not for every record.
The template list in ``tl_mod_forms.views`` names its table's id the same way.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Final

from sqlalchemy import Connection, Row, bindparam, text
from tl_core import confidentiality
from tl_core.constraints.queries import list_constraints
from tl_core.intent import NOT_AVAILABLE
from tl_core.services.queries import record_history
from tl_core.uow import UnitOfWork
from tl_mod_materials.api import item_facts

from tl_mod_requisitions.api import RequisitionRow, WorkOrderRow, work_order_for
from tl_mod_requisitions.names import (
    GENERAL,
    KINDS,
    LABOR,
    MATERIAL,
    MATERIAL_TABLE,
    REQUISITION_FULFILLED,
    REQUISITION_TYPES,
    SCAFFOLD,
    SHORTAGE_CHECK,
    ST_OPEN,
    ST_REQUESTED,
    TABLES,
    WORK_ORDER_TABLE,
)

#: ``RequisitionRow.kind`` of a material requisition.
MATERIAL_KIND: Final = "material"
MAX_LIMIT: Final = 500
MIN_LIMIT: Final = 1
MSG_UNKNOWN_KIND: Final = "unknown requisition kind"

#: The kind-specific columns of each requisition table, as stored (``requisitions`` DDL).
KIND_COLUMNS: Final[dict[str, tuple[str, ...]]] = {
    LABOR: (
        "craft",
        "classification",
        "headcount",
        "start_date",
        "end_date",
        "shift",
        "requirements",
    ),
    MATERIAL: ("from_location_id", "lines_json"),
    GENERAL: ("general_type",),
    SCAFFOLD: (
        "purpose",
        "elevation",
        "gridline",
        "length_m",
        "width_m",
        "height_m",
        "load_class",
        "duration_days",
    ),
}

_REQUISITION_COLUMNS: Final = (
    "t.id, r.key, t.kind, t.subject, COALESCE(r.status, :requested) AS state, "
    "t.requester, t.priority, t.need_by, t.for_record_id, t.approved_by, "
    "t.work_order_id, r.version"
)
_WORK_ORDER_COLUMNS: Final = (
    "w.id, r.key, w.requisition_id, w.work_kind, COALESCE(r.status, :open) AS state, "
    "w.assigned_to, w.planned_start, w.planned_finish, w.actual_start, w.actual_finish, "
    "w.hours_planned, w.hours_actual, r.version"
)


@dataclass(frozen=True)
class FulfilmentLine:
    """One line of a material requisition: the item's code and the quantities as text."""

    line: int
    item: str
    uom: str
    asked: str
    issued: str
    short: str


@dataclass(frozen=True)
class FulfilmentPick:
    """Stock issued for a line, from one lot at one location."""

    line: int
    lot: str
    location: str
    qty: str


@dataclass(frozen=True)
class Fulfilment:
    """What a material requisition asked, got and still lacks, as one reader may see it.
    ``from_location`` is the code of the location it draws from: ``None`` when it names none,
    "not available" when the reader may not read it."""

    lines: list[FulfilmentLine]
    picks: list[FulfilmentPick]
    shortage: str | None
    from_location: str | None = None


@dataclass(frozen=True)
class RequisitionDetail:
    """A requisition with its kind-specific columns as stored (ids of records the reader may not
    read are null), its work order if it has one, and for a material one its fulfilment when the
    caller filled it (``fulfilment``)."""

    row: RequisitionRow
    fields: dict[str, str | None]
    work_order: WorkOrderRow | None
    fulfilment: Fulfilment | None = None


@dataclass(frozen=True)
class WorkOrderDetail:
    """A work order, with the key of the requisition it belongs to."""

    row: WorkOrderRow
    requisition_key: str


def _opt(value: object) -> str | None:
    return None if value is None else str(value)


def _clamp(limit: int) -> int:
    return min(max(int(limit), MIN_LIMIT), MAX_LIMIT)


def _requisition(record_type: str, row: Row[Any]) -> RequisitionRow:
    return RequisitionRow(
        id=str(row.id),
        key=str(row.key),
        kind=str(row.kind),
        record_type=record_type,
        subject=str(row.subject),
        state=str(row.state),
        requester=str(row.requester),
        priority=str(row.priority),
        need_by=_opt(row.need_by),
        for_record_id=_opt(row.for_record_id),
        approved_by=_opt(row.approved_by),
        work_order_id=_opt(row.work_order_id),
        version=int(row.version),
    )


def _work_order(row: Row[Any]) -> WorkOrderRow:
    return WorkOrderRow(
        id=str(row.id),
        key=str(row.key),
        requisition_id=str(row.requisition_id),
        work_kind=str(row.work_kind),
        state=str(row.state),
        assigned_to=_opt(row.assigned_to),
        planned_start=_opt(row.planned_start),
        planned_finish=_opt(row.planned_finish),
        actual_start=_opt(row.actual_start),
        actual_finish=_opt(row.actual_finish),
        hours_planned=_opt(row.hours_planned),
        hours_actual=_opt(row.hours_actual),
        version=int(row.version),
    )


def _readable_fields(
    conn: Connection, fields: dict[str, str | None], viewer: confidentiality.Viewer
) -> dict[str, str | None]:
    """``fields`` with null for every record id (an ``..._id`` column, or such a value in a line of
    ``lines_json``) of a record the viewer may not read. Nothing else changes."""
    stored = fields.get("lines_json")
    lines: list[dict[str, Any]] = [] if stored is None else json.loads(stored)
    held = [value for name, value in fields.items() if name.endswith("_id")]
    held += [value for line in lines for name, value in line.items() if name.endswith("_id")]
    hidden = confidentiality.hidden_among(conn, [str(v) for v in held if v], viewer)
    if not hidden:
        return fields
    found = {
        name: None if name.endswith("_id") and value in hidden else value
        for name, value in fields.items()
    }
    if stored is not None:
        for line in lines:
            line.update({n: None for n, v in line.items() if n.endswith("_id") and v in hidden})
        found["lines_json"] = json.dumps(
            lines, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
    return found


def requisition_list(
    conn: Connection,
    scope: str,
    *,
    kind: str | None = None,
    state: str | None = None,
    requester: str | None = None,
    for_record: str | None = None,
    limit: int = 200,
    offset: int = 0,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> list[RequisitionRow]:
    """The requisitions of ``scope`` (all kinds, or one ``kind``), by key, that match the filters.
    ``for_record`` is a record id (the record the requisition serves). Hidden ones are left out.
    ``offset`` (default 0, keyword) pages past the first ``offset`` rows of the merged order."""
    if kind is not None and kind not in KINDS:
        raise ValueError(MSG_UNKNOWN_KIND)
    wanted = tuple(KINDS.values()) if kind is None else (KINDS[kind],)
    take = _clamp(limit)
    skip = max(0, int(offset))
    visible, extra = confidentiality.not_hidden_each("t.id", viewer)
    found: list[RequisitionRow] = []
    for record_type in wanted:
        conditions = ["r.id = t.id", "t.scope = :scope", "r.scope = :scope", "r.voided = :no"]
        conditions.append(visible)
        params: dict[str, Any] = {
            "scope": scope,
            "no": False,
            "requested": ST_REQUESTED,
            "limit": take + skip,
            **extra,
        }
        if state is not None:
            conditions.append("COALESCE(r.status, :requested) = :state")
            params["state"] = state
        if requester is not None:
            conditions.append("t.requester = :requester")
            params["requester"] = requester
        if for_record is not None:
            conditions.append("t.for_record_id = :record")
            params["record"] = for_record
        statement = text(
            f"SELECT {_REQUISITION_COLUMNS} FROM {TABLES[record_type]} t "
            "CROSS JOIN cur_core_record r "  # SQLite keeps this order: PF1, see the docstring
            f"WHERE {' AND '.join(conditions)} ORDER BY r.key, r.id LIMIT :limit"
        )
        found.extend(_requisition(record_type, row) for row in conn.execute(statement, params))
    return sorted(found, key=lambda r: (r.key, r.id))[skip : skip + take]


def requisition_detail(
    conn: Connection,
    scope: str,
    key: str,
    *,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> RequisitionDetail | None:
    """The requisition of ``scope`` with this key, with its kind-specific fields and its work
    order. ``None`` when there is no such requisition or the viewer may not read it."""
    visible, extra = confidentiality.not_hidden_each("r.id", viewer)
    for record_type in REQUISITION_TYPES:
        columns = KIND_COLUMNS[record_type]
        select = ", ".join(f"t.{column}" for column in columns)
        statement = text(
            f"SELECT {_REQUISITION_COLUMNS}, {select} FROM {TABLES[record_type]} t "
            "JOIN cur_core_record r ON r.id = t.id "
            f"WHERE r.scope = :scope AND r.key = :key AND r.voided = :no AND {visible} LIMIT 1"
        )
        params: dict[str, Any] = {
            "scope": scope,
            "key": key,
            "no": False,
            "requested": ST_REQUESTED,
            **extra,
        }
        row = conn.execute(statement, params).first()
        if row is None:
            continue
        requisition = _requisition(record_type, row)
        return RequisitionDetail(
            row=requisition,
            fields=_readable_fields(
                conn, {column: _opt(getattr(row, column)) for column in columns}, viewer
            ),
            work_order=work_order_for(conn, requisition.id, viewer=viewer),
        )
    return None


def quantity_text(value: str | Decimal) -> str:
    """A quantity without trailing zeros: ``4``, ``2.5``, ``10``."""
    return format(Decimal(value).normalize(), "f")


def shortage_key(
    conn: Connection,
    scope: str,
    requisition_id: str,
    *,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> str | None:
    """The key of the requisition's shortage constraint that is not Cleared or Withdrawn, as the
    viewer may read it; else ``None``."""
    return next(
        (
            c.key
            for c in list_constraints(conn, scope, subject_id=requisition_id, viewer=viewer)
            if c.check_name == SHORTAGE_CHECK and c.state not in ("Cleared", "Withdrawn")
        ),
        None,
    )


def _keys(conn: Connection, ids: list[str], viewer: confidentiality.Viewer) -> dict[str, str]:
    """The key (a lot's number, a location's code) of each record among ``ids`` that the viewer
    may read and that is not voided. It reads the ids asked about, however many the project has."""
    shown = sorted(set(ids) - confidentiality.hidden_among(conn, ids, viewer))
    if not shown:  # Postgres refuses the empty ``IN`` list of a text column
        return {}
    statement = text(
        "SELECT id, key FROM cur_core_record WHERE voided = :no AND id IN :ids"
    ).bindparams(bindparam("ids", expanding=True))
    return {str(r.id): str(r.key) for r in conn.execute(statement, {"no": False, "ids": shown})}


def _from_location(
    conn: Connection, requisition_id: str, viewer: confidentiality.Viewer
) -> str | None:
    """The code of the requisition's from-location, from its own row (the detail a reader gets
    holds no id of a hidden one)."""
    stored = conn.execute(
        text(f"SELECT from_location_id FROM {MATERIAL_TABLE} WHERE id = :id"),
        {"id": requisition_id},
    ).scalar_one()
    if stored is None:
        return None
    return _keys(conn, [str(stored)], viewer).get(str(stored), NOT_AVAILABLE)


def _picks(
    uow: UnitOfWork, requisition_id: str, viewer: confidentiality.Viewer
) -> list[FulfilmentPick]:
    """The picks of every fulfilment, oldest first, from the history as the viewer reads it (never
    from a movement or stock row). A pick whose lot or location has no name is left out."""
    with confidentiality.use_viewer(viewer):
        events = record_history(uow, requisition_id)
    picks: list[tuple[int, dict[str, Any]]] = [
        (int(line["line"]), pick)
        for event in events
        if event.event_type == REQUISITION_FULFILLED
        for line in event.payload["lines"]
        for pick in line["picks"]
    ]
    if not picks:
        return []
    conn = uow.conn()
    lots = _keys(conn, [str(p.get("lot_id")) for _, p in picks], viewer)
    codes = _keys(conn, [str(p.get("location_id")) for _, p in picks], viewer)
    named = (
        (n, lots.get(str(p.get("lot_id"))), codes.get(str(p.get("location_id"))), p)
        for n, p in picks
    )
    return [
        FulfilmentPick(line=n, lot=lot, location=code, qty=quantity_text(p["qty"]))
        for n, lot, code, p in named
        if lot is not None and code is not None
    ]


def fulfilment(
    uow: UnitOfWork,
    detail: RequisitionDetail,
    *,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> Fulfilment | None:
    """The lines, picks and shortage of a material requisition; ``None`` for another kind. Call it
    only with a ``detail`` that ``requisition_detail`` returned for this same viewer. A line whose
    item the viewer may not read says "not available"; nothing counts what was left out."""
    if detail.row.kind != MATERIAL_KIND:
        return None
    conn = uow.conn()
    scope = str(
        conn.execute(
            text("SELECT scope FROM cur_core_record WHERE id = :id"), {"id": detail.row.id}
        ).scalar_one()
    )
    stored: list[dict[str, Any]] = json.loads(detail.fields["lines_json"] or "[]")
    with confidentiality.use_viewer(viewer):
        facts = item_facts(conn, scope, [str(x["item_id"]) for x in stored if x["item_id"]])
    lines: list[FulfilmentLine] = []
    for n, line in enumerate(stored, start=1):
        item = facts.get(str(line["item_id"]))
        asked, issued = Decimal(line["qty"]), Decimal(line["fulfilled_qty"])
        lines.append(
            FulfilmentLine(
                line=n,
                item=NOT_AVAILABLE if item is None else item.code,
                uom=str(line["uom"]),
                asked=quantity_text(asked),
                issued=quantity_text(issued),
                short=quantity_text(asked - issued),
            )
        )
    return Fulfilment(
        lines=lines,
        picks=_picks(uow, detail.row.id, viewer),
        shortage=shortage_key(conn, scope, detail.row.id, viewer=viewer),
        from_location=_from_location(conn, detail.row.id, viewer),
    )


def work_order_list(
    conn: Connection,
    scope: str,
    *,
    state: str | None = None,
    assigned_to: str | None = None,
    limit: int = 200,
    offset: int = 0,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> list[WorkOrderRow]:
    """The work orders of ``scope``, by key, that match the filters. A work order of a hidden
    requisition is left out, as is a hidden work order. ``offset`` (default 0) pages past the
    first ``limit`` rows."""
    take = _clamp(limit)
    # both filters name the work order table's own columns, and that table is read first: they are
    # run for the work orders and not for every record of the scope (PF2)
    visible, extra = confidentiality.not_hidden_each("w.id", viewer)
    hidden_requisition, extra_requisition = confidentiality.not_hidden_each(
        "w.requisition_id", viewer
    )
    conditions = ["r.id = w.id", "w.scope = :scope", "r.scope = :scope", "r.voided = :no"]
    conditions += [visible, hidden_requisition]
    params: dict[str, Any] = {
        "scope": scope,
        "no": False,
        "open": ST_OPEN,
        "limit": take,
        "offset": max(0, int(offset)),
        **extra,
        **extra_requisition,
    }
    if state is not None:
        conditions.append("COALESCE(r.status, :open) = :state")
        params["state"] = state
    if assigned_to is not None:
        conditions.append("w.assigned_to = :assigned_to")
        params["assigned_to"] = assigned_to
    statement = text(
        f"SELECT {_WORK_ORDER_COLUMNS} FROM {WORK_ORDER_TABLE} w "
        "CROSS JOIN cur_core_record r "  # SQLite keeps this order
        f"WHERE {' AND '.join(conditions)} ORDER BY r.key, r.id LIMIT :limit OFFSET :offset"
    )
    return [_work_order(row) for row in conn.execute(statement, params)]


def work_order_detail(
    conn: Connection,
    scope: str,
    key: str,
    *,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> WorkOrderDetail | None:
    """The work order of ``scope`` with this key, with the key of its requisition. ``None`` when
    there is no such work order or the viewer may not read it (or its requisition)."""
    visible, extra = confidentiality.not_hidden_each("r.id", viewer)
    hidden_requisition, extra_requisition = confidentiality.not_hidden_each(
        "w.requisition_id", viewer
    )
    statement = text(
        f"SELECT {_WORK_ORDER_COLUMNS}, q.key AS requisition_key FROM {WORK_ORDER_TABLE} w "
        "JOIN cur_core_record r ON r.id = w.id "
        "JOIN cur_core_record q ON q.id = w.requisition_id "
        f"WHERE r.scope = :scope AND r.key = :key AND r.voided = :no AND {visible} "
        f"AND {hidden_requisition} LIMIT 1"
    )
    params: dict[str, Any] = {
        "scope": scope,
        "key": key,
        "no": False,
        "open": ST_OPEN,
        **extra,
        **extra_requisition,
    }
    row = conn.execute(statement, params).first()
    if row is None:
        return None
    return WorkOrderDetail(row=_work_order(row), requisition_key=str(row.requisition_key))


__all__ = [
    "KIND_COLUMNS",
    "MAX_LIMIT",
    "Fulfilment",
    "FulfilmentLine",
    "FulfilmentPick",
    "RequisitionDetail",
    "WorkOrderDetail",
    "fulfilment",
    "quantity_text",
    "requisition_detail",
    "requisition_list",
    "shortage_key",
    "work_order_detail",
    "work_order_list",
]
