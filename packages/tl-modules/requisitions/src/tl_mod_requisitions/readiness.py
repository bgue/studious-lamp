"""The readiness check ``requisitions_fulfilled`` (P2-REQ1 S4, ADR-0060 decision 6): are the
material requisitions of one IWP (``for_record_id``) met, or is there something to meet them with.

Met is by quantity only: every line fulfilled in full. A requisition Done or Closed with a line
short is ``blocked`` whatever could cover it, because ``FulfilRequisition`` no longer takes it.

Found through the entry point ``throughline.readiness_checks``. It reads the requisitions from the
module's own table and materials only through ``tl_mod_materials.api.coverage``.

The answer is stored and then shown to every reader of the IWP, so it is worked out as the
**lowest** viewer whoever runs it (the readiness job runs under the system view, a release command
under its caller's): a requisition, lot, receipt or PO line that the lowest viewer may not read is
not there. One exception: when the IWP itself is hidden from the lowest viewer, its requisitions
are hidden only through it, and they are counted, or the gate would pass for want of them; only a
reader of that IWP gets its result. Materials are read as the lowest viewer in every case. The
detail is fixed text and counts; ``resolve_via`` holds record ids. It never raises: a failed read
is ``unknown``.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from typing import Any, Final

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.readiness import (
    MAX_RESOLVE_VIA,
    CheckResult,
    IwpFacts,
    ReadinessCheck,
    RecordRef,
    facts_fingerprint,
)
from tl_core.readiness.types import CheckState
from tl_mod_materials.api import Coverage, coverage
from tl_mod_materials.names import PO_LINE, RECEIPT, STOCK_LOT

from tl_mod_requisitions.names import (
    MATERIAL,
    MATERIAL_TABLE,
    ST_CANCELLED,
    ST_CLOSED,
    ST_DONE,
    ST_REJECTED,
    ST_REQUESTED,
)

NAME: Final = "requisitions_fulfilled"
VERSION: Final = "3"
NO_REQUISITION: Final = "no material requisition serves this work package"
MET: Final = "{m}/{t} material requisitions met"
WAITING: Final = "; {k} waiting on approval, stock, a receipt or a PO line"
SHORT: Final = "; {k} short with nothing to cover it"
FINISHED: Final = "; {k} finished with material not issued"
#: A blocked answer says how much is short, so a waiver of it ends when that grows.
QUANTITY: Final = "; quantity short {q}"
UNKNOWN: Final = "the material requisitions of this work package could not be read"
_ZERO: Final = Decimal(0)

_REQUISITIONS = text(
    "SELECT t.id, t.lines_json, COALESCE(r.status, :requested) AS state "
    f"FROM {MATERIAL_TABLE} t JOIN cur_core_record r ON r.id = t.id "
    "WHERE t.scope = :scope AND t.for_record_id = :wp AND r.voided = :no "
    "AND COALESCE(r.status, :requested) NOT IN (:rejected, :cancelled) ORDER BY r.key"
)


def _result(
    state: CheckState,
    detail: str,
    resolve: list[RecordRef] | None = None,
    ok: int | None = None,
    total: int | None = None,
    facts: str | None = None,
) -> CheckResult:
    return CheckResult(
        name=NAME,
        version=VERSION,
        state=state,
        detail=detail,
        resolve_via=resolve or [],
        count_ok=ok,
        count_total=total,
        facts=facts,
    )


def _ref(record_id: str, record_type: str) -> RecordRef:
    return RecordRef(record_id=record_id, record_type=record_type, key=record_id)


def _short(lines_json: Any) -> dict[str, Decimal]:
    """Item id to what is still to fulfil of it, summed over the lines of one requisition."""
    lines = json.loads(lines_json) if isinstance(lines_json, str) else lines_json
    found: dict[str, Decimal] = {}
    for line in lines or []:
        short = Decimal(str(line["qty"])) - Decimal(str(line.get("fulfilled_qty") or 0))
        if short > _ZERO:
            item = str(line["item_id"])
            found[item] = found.get(item, _ZERO) + short
    return found


def _covers(found: Coverage | None, short: Decimal, planned: date | None) -> bool:
    if found is None:
        return False
    if found.available >= short or found.open_receipt:
        return True
    # with no planned start there is no date a PO line could be in time for
    return planned is not None and bool(found.po_lines)


def _answer(conn: Connection, iwp: IwpFacts) -> CheckResult:
    rows = conn.execute(
        _REQUISITIONS,
        {
            "scope": iwp.scope,
            "wp": iwp.record_id,
            "no": False,
            "requested": ST_REQUESTED,
            "rejected": ST_REJECTED,
            "cancelled": ST_CANCELLED,
        },
    ).all()
    hidden = confidentiality.hidden_among(conn, [str(r.id) for r in rows])
    if hidden and confidentiality.is_hidden(conn, iwp.record_id):
        hidden = set()
    rows = [r for r in rows if str(r.id) not in hidden]
    if not rows:
        return _result("n_a", NO_REQUISITION)
    unmet: list[tuple[str, str, dict[str, Decimal]]] = []
    for row in rows:
        short = _short(row.lines_json)
        if short:
            unmet.append((str(row.id), str(row.state), short))
    total = len(rows)
    done = total - len(unmet)
    detail = MET.format(m=done, t=total)
    if not unmet:
        return _result("ok", detail, ok=done, total=total)

    # nothing can cover what a finished requisition is short of: it takes no more issues
    live = [entry for entry in unmet if entry[1] not in (ST_DONE, ST_CLOSED)]
    finished = len(unmet) - len(live)
    items = sorted({item for _, _, short in live for item in short})
    planned = iwp.planned_start
    covering = coverage(
        conn,
        iwp.scope,
        items=items,
        by_date=None if planned is None else planned.isoformat(),
        work_package_id=iwp.record_id,
    )
    lacking = {
        rid
        for rid, state, short in live
        if state != ST_REQUESTED
        and not all(_covers(covering.get(item), qty, planned) for item, qty in short.items())
    }
    uncovered = len(lacking)
    resolve = [_ref(rid, MATERIAL) for rid, _, _ in unmet]
    if planned is not None:
        po_lines = [
            line.po_line_id
            for item in items
            if item in covering
            for line in covering[item].po_lines
        ]
        resolve += [_ref(line, PO_LINE) for line in po_lines]
    resolve = resolve[:MAX_RESOLVE_VIA]
    if finished:
        detail += FINISHED.format(k=finished)
    if uncovered:
        detail += SHORT.format(k=uncovered)
    if finished or uncovered:
        if waiting := len(unmet) - finished - uncovered:
            detail += WAITING.format(k=waiting)
        quantity = sum((q for _, _, short in unmet for q in short.values()), _ZERO)
        detail += QUANTITY.format(q=f"{quantity.normalize():f}")
        # per unmet requisition and item; the planned start only where the verdict compared it
        facts = facts_fingerprint(
            ("planned", planned if live else None),
            *(
                (rid, state, item, qty, rid in lacking)
                for rid, state, short in unmet
                for item, qty in short.items()
            ),
        )
        return _result("blocked", detail, resolve, done, total, facts)
    return _result("pending", detail + WAITING.format(k=len(unmet)), resolve, done, total)


class RequisitionsFulfilled:
    """The material requisitions of an IWP are met, or what is short has something to cover it."""

    name: str = NAME
    version: str = VERSION
    watches: frozenset[str] = frozenset({MATERIAL, RECEIPT, PO_LINE, STOCK_LOT})

    def evaluate(self, conn: Connection, iwp: IwpFacts, today: date) -> CheckResult:
        """Answer for one IWP. ``today`` is not used: the check compares ``planned_start``."""
        del today
        try:
            with confidentiality.use_viewer(confidentiality.LOWEST):
                return _answer(conn, iwp)
        except Exception:  # noqa: BLE001  (a bad record answers unknown; the check never raises)
            return _result("unknown", UNKNOWN)


def requisitions_fulfilled() -> ReadinessCheck:
    """The entry point of ``throughline.readiness_checks``: a zero-argument callable."""
    return RequisitionsFulfilled()
