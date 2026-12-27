"""``FulfilRequisition``: issue stock against a material requisition, first in first out (ADR-0060).

The order matters. The second access word comes before anything of the requisition is read; every
refusal comes before any write. Materials (items, lots, locations, take-off lines, PO lines) are
read as the **lowest** viewer, so nothing the event or the shortage constraint names is hidden from
any reader of the requisition: restricted stock is stock that is not there. The cost code and the
issue itself are the actor's.
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import text
from tl_core import confidentiality
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, holds_word, normalise_word
from tl_core.ledger import NewEvent, iso_utc
from tl_core.services.commands import CommandResult
from tl_core.services.errors import RecordNotFoundError
from tl_core.uow import UnitOfWork
from tl_core.util import utcnow
from tl_mod_materials.api import (
    ItemFacts,
    Pick,
    PostedMovement,
    Taken,
    item_facts,
    pick_fifo,
    post_movements,
)

from tl_mod_requisitions.actions import states_for
from tl_mod_requisitions.errors import RequisitionRuleError, RequisitionStateError
from tl_mod_requisitions.handlers.common import (
    append,
    correlated,
    load_record_of,
    require_project,
    require_version,
    silent,
)
from tl_mod_requisitions.handlers.requisitions import Requisition, load_requisition
from tl_mod_requisitions.handlers.shortage import short_lines, update_shortage
from tl_mod_requisitions.handlers.work_orders import MSG_FUTURE
from tl_mod_requisitions.names import (
    COST_CODE_TYPE,
    MATERIAL,
    MAX_ISSUES,
    MOVE_STOCK,
    REFERENCES_RELATION,
    REQUISITION_FULFILLED,
)

if TYPE_CHECKING:
    from tl_mod_requisitions.commands import FulfilRequisition

MSG_WORDS = "fulfilling a requisition needs requisitions.fulfil and materials.move"
MSG_KIND = "only a material requisition takes fulfilment"
MSG_STATE = "a requisition that is {state} takes no fulfilment"
MSG_NOTHING_LEFT = "nothing is left to fulfil"
MSG_TOO_MANY = "more than 200 issues are needed; name fewer lines or a smaller quantity"
MSG_NO_LINE = "line {n}: there is no such line"
MSG_TWICE = "line {n}: the line is named twice"
MSG_BAD_QTY = "line {n}: the quantity must be above zero, with at most 3 decimals"
MSG_OVER = "line {n}: the quantity is more than is left on the line"
MSG_NOT_ITEM = "line {n}: the item is not one of this project's"
MSG_CONSUMABLE = "line {n}: a consumable is issued against a cost code"
MSG_NOT_COST_CODE = "line {n}: the cost code is not a cost code of this project"

_LINKED_CODES = text(
    "SELECT l.to_id FROM cur_links l JOIN cur_core_record r ON r.id = l.to_id "
    "WHERE l.from_id = :id AND l.relation = :relation AND l.status = 'active' AND r.type = :type "
    "ORDER BY l.created_at, l.link_id"
)


def _text(qty: Decimal) -> str:
    """A quantity as the event and the movements carry it: 3 decimals."""
    return f"{qty:.3f}"


def _left(line: dict[str, Any]) -> Decimal:
    return Decimal(line["qty"]) - Decimal(line["fulfilled_qty"])


def _select(cmd: FulfilRequisition, lines: list[dict[str, Any]]) -> list[tuple[int, Decimal]]:
    """``(line number, quantity wanted)`` of the lines the command names, in line order; without
    ``lines`` every line with something left. A named line with nothing left and no quantity is
    skipped."""
    wanted: dict[int, Decimal] = {}
    if cmd.lines is None:
        wanted = {n: _left(line) for n, line in enumerate(lines, start=1) if _left(line) > 0}
    else:
        seen: set[int] = set()
        for named in cmd.lines:
            n = named.line
            if n > len(lines):
                raise RequisitionRuleError(MSG_NO_LINE.format(n=n))
            if n in seen:
                raise RequisitionRuleError(MSG_TWICE.format(n=n))
            seen.add(n)
            left = _left(lines[n - 1])
            if named.qty is None:
                if left > 0:
                    wanted[n] = left
                continue
            qty = Decimal(named.qty)  # the model's pattern: plain decimal text
            if qty <= 0 or len(named.qty.partition(".")[2]) > 3:
                raise RequisitionRuleError(MSG_BAD_QTY.format(n=n))
            if qty > left:
                raise RequisitionRuleError(MSG_OVER.format(n=n))
            wanted[n] = qty
    if not wanted:
        raise RequisitionRuleError(MSG_NOTHING_LEFT)
    return sorted(wanted.items())


def _linked_cost_code(uow: UnitOfWork, requisition_id: str) -> str | None:
    """The oldest cost code the requisition references that the viewer may read."""
    conn = uow.conn()
    found = [
        str(row.to_id)
        for row in conn.execute(
            _LINKED_CODES,
            {"id": requisition_id, "relation": REFERENCES_RELATION, "type": COST_CODE_TYPE},
        )
    ]
    hidden = confidentiality.hidden_among(conn, found) if found else set[str]()
    return next((code for code in found if code not in hidden), None)


def _cost_codes(
    uow: UnitOfWork,
    scope: str,
    requisition: Requisition,
    lines: list[dict[str, Any]],
    wanted: list[tuple[int, Decimal]],
    facts: dict[str, ItemFacts],
) -> dict[int, str | None]:
    """The cost code of each selected line, after every refusal of the line's item and code."""
    linked = _linked_cost_code(uow, requisition.id)
    codes: dict[int, str | None] = {}
    for n, _ in wanted:
        line = lines[n - 1]
        item = facts.get(str(line["item_id"]))
        if item is None:
            raise RequisitionRuleError(MSG_NOT_ITEM.format(n=n))
        code = line.get("cost_code_id") or linked
        if code is None:
            if item.consumable:
                raise RequisitionRuleError(MSG_CONSUMABLE.format(n=n))
        else:
            try:
                load_record_of(uow, scope, code, (COST_CODE_TYPE,))
            except RecordNotFoundError:
                raise RequisitionRuleError(MSG_NOT_COST_CODE.format(n=n)) from None
        codes[n] = code
    return codes


def handle_fulfil_requisition(uow: UnitOfWork, cmd: FulfilRequisition) -> CommandResult:
    """Issue what is in stock for the selected lines as one batch of issues, append
    ``Requisition.Fulfilled`` (also when nothing was issued) and keep the shortage constraint."""
    require_project(cmd)
    cmd = correlated(cmd)
    conn = uow.conn()
    if not holds_word(
        conn,
        holder_for_actor(conn, cmd.actor),
        scope=cmd.scope,
        module="materials",
        word=normalise_word(MOVE_STOCK),
    ):
        raise ForbiddenError(MSG_WORDS)
    requisition = load_requisition(uow, cmd.scope, cmd.requisition)
    if requisition.record_type != MATERIAL:
        raise RequisitionRuleError(MSG_KIND)
    if requisition.state not in states_for("FulfilRequisition", MATERIAL):
        raise RequisitionStateError(MSG_STATE.format(state=requisition.state))
    require_version(uow, requisition.id, cmd.expected_version)
    if cmd.at is not None and cmd.at > utcnow():
        raise RequisitionRuleError(MSG_FUTURE)
    lines: list[dict[str, Any]] = json.loads(requisition.row["lines_json"])
    wanted = _select(cmd, lines)
    items = sorted({str(line["item_id"]) for line in lines})
    with confidentiality.use_viewer(confidentiality.LOWEST):
        facts = item_facts(conn, cmd.scope, items)
    codes = _cost_codes(uow, cmd.scope, requisition, lines, wanted, facts)

    taken: Taken = {}  # one for the call: two lines of one item never claim the same stock
    picked: dict[int, list[Pick]] = {}
    with confidentiality.use_viewer(confidentiality.LOWEST):
        for n, qty in wanted:
            line = lines[n - 1]
            picked[n] = pick_fifo(
                conn,
                cmd.scope,
                project_item_id=str(line["item_id"]),
                uom=str(line["uom"]),
                qty=qty,
                location_id=requisition.row.get("from_location_id"),
                work_package_id=requisition.row.get("for_record_id"),
                taken=taken,
            )
    movements = [
        PostedMovement(
            kind="issue",
            scope=cmd.scope,
            lot_key=pick.lot_key,
            qty=_text(pick.qty),
            uom=str(lines[n - 1]["uom"]),
            from_location=pick.location_code,
            cost_code_id=codes[n],
            mto_line_id=pick.mto_line_id,
        )
        for n, _ in wanted
        for pick in picked[n]
    ]
    if len(movements) > MAX_ISSUES:
        raise RequisitionRuleError(MSG_TOO_MANY)
    moved = iter(
        post_movements(
            uow,
            movements,
            actor=cmd.actor,
            source=cmd.source,
            correlation_id=cmd.correlation_id,
            causation_id=cmd.causation_id,
        )
        if movements
        else []
    )

    entries: list[dict[str, Any]] = []
    for n, _ in wanted:
        line = lines[n - 1]
        picks: list[dict[str, Any]] = []
        for pick in picked[n]:
            row = {
                "lot_id": pick.lot_id,
                "location_id": pick.location_id,
                "qty": _text(pick.qty),
                "movement_event_id": next(moved),
            }
            if pick.mto_line_id is not None:
                row["mto_line_id"] = pick.mto_line_id
            picks.append(row)
        issued = sum((p.qty for p in picked[n]), Decimal(0))
        line["fulfilled_qty"] = _text(Decimal(line["fulfilled_qty"]) + issued)
        entries.append(
            {
                "line": n,
                "item_id": line["item_id"],
                "uom": line["uom"],
                "issued_qty": _text(issued),
                "fulfilled_qty": line["fulfilled_qty"],
                "short_qty": _text(_left(line)),
                "picks": picks,
            }
        )
    payload: dict[str, Any] = {"lines": entries, "short_lines": len(short_lines(lines))}
    if cmd.at is not None:
        payload["at"] = iso_utc(cmd.at)
    done = append(
        uow,
        cmd,
        requisition.id,
        MATERIAL,
        [NewEvent(event_type=REQUISITION_FULFILLED, payload=silent(payload))],
    )
    update_shortage(
        uow,
        cmd.scope,
        requisition.id,
        state=requisition.state,
        need_by=requisition.row.get("need_by"),
        lines=lines,
        facts=facts,
    )
    return CommandResult(
        stream_id=requisition.id, key=requisition.key, version=done.new_version, events=done.events
    )


__all__ = ["handle_fulfil_requisition"]
