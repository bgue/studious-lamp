"""The shortage of a material requisition as one core constraint on it (ADR-0060 decision 5).

The constraint is a ``check`` constraint of phase ``start`` named ``requisition_shortage``; its
facts hash covers the short ``(line, item)`` pairs and no quantity, so a partial fulfil of the same
lines keeps the constraint and a person's waiver holds. ``po_cover`` is read as the lowest viewer,
so a target never names a record a reader of the requisition cannot read.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from tl_core import confidentiality
from tl_core.constraints import clear_constraint, raise_constraint
from tl_core.uow import UnitOfWork
from tl_mod_materials.api import ItemFacts, po_cover

from tl_mod_requisitions import MODULE
from tl_mod_requisitions.names import SHORTAGE_CHECK, ST_APPROVED, ST_SCHEDULED

MAX_REF_TEXT = 60  # ``cur_core_constraint.target_ref_text``
_OPEN_SQL = text(
    "SELECT c.id, c.suppress_hash FROM cur_core_constraint c "
    "JOIN cur_core_record r ON r.id = c.id "
    "WHERE c.subject_id = :subject AND c.check_name = :check_name AND c.source = 'check' "
    "AND r.voided = :no AND COALESCE(r.status, 'Open') NOT IN ('Cleared', 'Withdrawn') "
    "ORDER BY r.key, r.id"
)


@dataclass(frozen=True)
class Short:
    """One line with less fulfilled than asked."""

    line: int
    item_id: str
    uom: str
    qty: Decimal


def short_lines(lines: list[dict[str, Any]]) -> list[Short]:
    """The lines of ``lines`` (as stored) that are not fully fulfilled, in line order."""
    return [
        Short(n, str(line["item_id"]), str(line["uom"]), left)
        for n, line in enumerate(lines, start=1)
        if (left := Decimal(line["qty"]) - Decimal(line["fulfilled_qty"])) > 0
    ]


def issued_anything(row: Mapping[str, Any]) -> bool:
    """Whether stock was issued against the requisition (a material row only has lines)."""
    held = row.get("lines_json")
    if held is None:
        return False
    return any(Decimal(line["fulfilled_qty"]) > 0 for line in json.loads(held))


def facts_hash(short: list[Short]) -> str:
    pairs = sorted([s.line, s.item_id] for s in short)
    return hashlib.sha256(json.dumps(pairs, separators=(",", ":")).encode()).hexdigest()


def _open(uow: UnitOfWork, requisition_id: str) -> list[Any]:
    found = uow.conn().execute(
        _OPEN_SQL, {"subject": requisition_id, "check_name": SHORTAGE_CHECK, "no": False}
    )
    return list(found)


def clear_shortage(uow: UnitOfWork, requisition_id: str, reason: str) -> None:
    """Clear the open shortage of the requisition, if there is one."""
    for held in _open(uow, requisition_id):
        clear_constraint(uow, constraint_id=str(held.id), reason=reason, by_module=MODULE)


def _plain(qty: Decimal) -> str:
    """``qty`` without trailing zeros."""
    return f"{qty.normalize():f}"


def _target(
    uow: UnitOfWork,
    scope: str,
    first: Short,
    need_by: str | None,
    facts: Mapping[str, ItemFacts],
) -> dict[str, str]:
    """The target of the first short line: a PO line that covers it by ``need_by``, else what to
    buy. An item that is not there names no target."""
    item = facts.get(first.item_id)
    if item is None:
        return {}
    with confidentiality.use_viewer(confidentiality.LOWEST):
        covers = po_cover(
            uow.conn(), scope, project_item_id=first.item_id, uom=first.uom, by_date=need_by
        )
    for cover in covers:
        if cover.open_qty >= first.qty:
            return {"target_id": cover.po_line_id}
    rest = f" {_plain(first.qty)} {first.uom}"
    code = item.code[: MAX_REF_TEXT - len("buy ") - len(rest)]
    return {"target_ref_type": "purchase_order", "target_ref_text": f"buy {code}{rest}"}


def update_shortage(
    uow: UnitOfWork,
    scope: str,
    requisition_id: str,
    *,
    state: str,
    need_by: str | None,
    lines: list[dict[str, Any]],
    facts: Mapping[str, ItemFacts],
) -> None:
    """Keep the requisition's shortage constraint in step with its lines after a fulfilment.

    Nothing short: clear it. Else, in Approved or Scheduled only (no guard is left to gate
    afterwards): the same short lines keep it, different ones replace it, none raises it."""
    short = short_lines(lines)
    if not short:
        clear_shortage(uow, requisition_id, "fulfilled")
        return
    if state not in (ST_APPROVED, ST_SCHEDULED):
        return
    digest = facts_hash(short)
    held = _open(uow, requisition_id)
    if any(h.suppress_hash == digest for h in held):
        return
    if held:
        clear_shortage(uow, requisition_id, "short lines changed")
    raise_constraint(
        uow,
        subject_id=requisition_id,
        phase="start",
        severity="blocking",
        category="materials",
        source="check",
        check_name=SHORTAGE_CHECK,
        facts_hash=digest,
        by_module=MODULE,
        due_at=need_by,
        description=f"requisition is short on {len(short)} lines",
        **_target(uow, scope, short[0], need_by, facts),
    )


__all__ = [
    "Short",
    "clear_shortage",
    "facts_hash",
    "issued_anything",
    "short_lines",
    "update_shortage",
]
