"""Stock and requisitions for the fulfilment tests (the module's and ``tests/services``):
``acc_s3.World`` makes the stock (in the requisitions test project), ``req_world.World`` runs the
commands as a person."""

from __future__ import annotations

import json
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import bindparam, text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core import modules as core_modules
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.queries import find_account
from tl_core.modules import ConfidentialSource
from tl_core.services.commands import CommandResult
from tl_mod_materials.handlers.movements import ReserveStock, handle_reserve_stock
from tl_mod_materials.handlers.po_lines import RecordPoLine, handle_record_po_line

from tl_testkit.materials import acc_s3
from tl_testkit.requisitions.req_world import SCOPE, World

CLEARED = cf.Viewer(actor="user:ctl", level=1, account="user:ctl")
FLANGE = "FLG-6-150"


def grant(world: World, name: str, module: str, role: str) -> None:
    with open_uow(world.db) as uow:
        view = find_account(uow.conn(), username=name)
        assert view is not None
        grant_module_role(
            uow,
            GrantModuleRole(
                actor="user:ada",
                source="test",
                account_id=view.account_id,
                project=SCOPE,
                module=module,
                role=role,
                reason="test",
            ),
        )


class Yard:
    """A location tree, stock of the items a test makes, and requisitions against it."""

    def __init__(self, world: World, objects: Path) -> None:
        self.world = world
        self.mat = acc_s3.World(world.db, objects)
        self.mat.project = SCOPE
        self.mat.tree()
        self.items: dict[str, str] = {}

    # --- stock ----------------------------------------------------------------------------

    def item(self, code: str = FLANGE, *, consumable: bool = False, uom: str = "EA") -> str:
        if code not in self.items:
            self.items[code] = self.mat.item(code, consumable=consumable, uom=uom)
        return self.items[code]

    def lot(self, qty: str, day: int = 2, *, code: str = FLANGE, location: str = "LA") -> str:
        self.item(code)
        made = self.mat.deliver(
            [{"item_code": code, "qty": qty}], location=location, received_on=f"2026-11-{day:02d}"
        )
        return self.mat.lot(made.stream_id)

    def on_hand(self, lot: str, location: str = "LA") -> Decimal:
        found = self.mat.balance(lot, location)
        return Decimal(0) if found is None else found[0]

    def mto(self, qty: str, *, wp: str, code: str = FLANGE, n: int = 1) -> str:
        return self.mat.mto_line(self.item(code), qty, work_package=wp, n=n)

    def reserve(self, lot: str, qty: str, line: str, *, location: str = "LA") -> None:
        movement = acc_s3.mv(self.mat.lot_key(lot), qty, from_location=location, mto_line_id=line)
        self.mat.run(handle_reserve_stock, ReserveStock, movements=[movement])

    def po(self, number: str, qty: str, promised: str | None, *, code: str = FLANGE) -> str:
        self.item(code)
        return self.mat.run(
            handle_record_po_line,
            RecordPoLine,
            po_number=number,
            line_no=1,
            item_code=code,
            qty_ordered=qty,
            uom="EA",
            promised_date=promised,
        ).stream_id

    def cost_code(self, key: str = "4210-PIP", *, scope: str = SCOPE) -> str:
        return self.mat.create("cost.CostCode", key, "Piping", scope=scope)

    # --- requisitions ----------------------------------------------------------------------

    def raised(
        self,
        *lines: tuple[str, str] | tuple[str, str, str | None],
        who: str = "uma",
        need_by: str | None = None,
        from_location: str | None = None,
        **more: Any,
    ) -> str:
        """A material requisition of ``(item code, qty[, cost code id])`` lines, Requested."""
        body: dict[str, Any] = {
            "kind": "material",
            "subject": "Flanges",
            "need_by": need_by,
            "from_location_id": from_location,
            "lines": [
                {
                    "item_id": self.item(line[0]),
                    "qty": line[1],
                    "uom": "EA",
                    "cost_code_id": line[2] if len(line) > 2 else None,
                }
                for line in lines
            ],
        }
        return str(
            self.world.call(who, "RaiseRequisition", requisition=body, **more).stream_id,
        )

    def approve(self, rid: str) -> str:
        self.world.call(
            "sue",
            "ApproveRequisition",
            requisition=rid,
            expected_version=self.world.version(rid),
        )
        return rid

    def approved(self, *lines: Any, **more: Any) -> str:
        return self.approve(self.raised(*lines, **more))

    def schedule(self, rid: str) -> str:
        """Schedule the work order; its id."""
        wid = self.world.work_order_of(rid)
        self.world.call(
            "sue",
            "ScheduleWorkOrder",
            work_order=wid,
            expected_version=self.world.version(wid),
            planned_start="2026-11-20",
            planned_finish="2026-11-21",
        )
        return wid

    def start(self, wid: str) -> CommandResult:
        return self.world.call(
            "sue", "StartWorkOrder", work_order=wid, expected_version=self.world.version(wid)
        )

    def fulfil(
        self, rid: str, *lines: tuple[int, str | None], who: str = "uma", **more: Any
    ) -> CommandResult:
        fields: dict[str, Any] = {"requisition": rid, "expected_version": self.world.version(rid)}
        if lines:
            fields["lines"] = [{"line": n, "qty": qty} for n, qty in lines]
        fields.update(more)
        return self.world.call(who, "FulfilRequisition", **fields)

    # --- reads ------------------------------------------------------------------------------

    def lines(self, rid: str) -> list[dict[str, Any]]:
        return json.loads(self.world.requisition(rid)["lines_json"])

    def fulfilled(self, rid: str) -> list[str]:
        return [line["fulfilled_qty"] for line in self.lines(rid)]

    def set_line(self, rid: str, n: int, **values: Any) -> None:
        """A hand edit of a stored line, for a state no command makes."""
        lines = self.lines(rid)
        lines[n - 1].update(values)
        with open_uow(self.world.db) as uow:
            uow.conn().execute(
                text(
                    "UPDATE cur_requisitions_material_requisition SET lines_json = :l WHERE id = :i"
                ),
                {"l": json.dumps(lines), "i": rid},
            )

    def events(self) -> int:
        return self.mat.events()

    def payloads(self, rid: str) -> list[dict[str, Any]]:
        """The ``Requisition.Fulfilled`` payloads of the requisition, oldest first."""
        return [
            json.loads(r["payload"]) if isinstance(r["payload"], str) else r["payload"]
            for r in self.world.rows(
                "SELECT payload FROM events WHERE stream_id = :i AND event_type = "
                "'Requisition.Fulfilled' ORDER BY seq",
                i=rid,
            )
        ]

    def picks(self, rid: str) -> list[list[tuple[str, str]]]:
        """Of the last fulfilment, per line touched: ``(lot id, quantity)``."""
        return [
            [(p["lot_id"], p["qty"]) for p in e["picks"]] for e in self.payloads(rid)[-1]["lines"]
        ]

    def constraints(self, rid: str) -> list[dict[str, Any]]:
        """Every constraint on the requisition with its state, oldest first."""
        return self.world.rows(
            "SELECT r.id, r.key, COALESCE(r.status, 'Open') AS state, c.description_text, "
            "c.target_id, c.target_ref_type, c.target_ref_text, c.clear_reason, c.due_at, "
            "c.phase, c.severity, c.category, c.source, c.check_name, c.cleared_by "
            "FROM cur_core_constraint c JOIN cur_core_record r ON r.id = c.id "
            "WHERE c.subject_id = :i ORDER BY r.key",
            i=rid,
        )

    def open_constraints(self, rid: str) -> list[dict[str, Any]]:
        return [c for c in self.constraints(rid) if c["state"] in ("Open", "Assigned")]


def restrict(
    world: World, monkeypatch: pytest.MonkeyPatch, types: Sequence[str], *hidden: str
) -> None:
    """A test-only class source: every record of ``types`` is ``internal``, the ``hidden`` ones
    ``restricted`` (no command classes these records today)."""
    with open_uow(world.db) as uow:
        conn = uow.conn()
        conn.execute(text("CREATE TABLE x_req_class (id TEXT PRIMARY KEY, cls TEXT)"))
        conn.execute(
            text(
                "INSERT INTO x_req_class SELECT id, 'internal' FROM cur_core_record "
                "WHERE type IN :t"
            ).bindparams(bindparam("t", expanding=True)),
            {"t": list(types)},
        )
        for record_id in hidden:
            conn.execute(
                text("UPDATE x_req_class SET cls = 'restricted' WHERE id = :i"), {"i": record_id}
            )
    real = core_modules.confidential_sources
    source = ConfidentialSource(
        record_types=frozenset(types), table="x_req_class", id_column="id", class_column="cls"
    )
    monkeypatch.setattr(cf, "confidential_sources", lambda: [*real(), source])
