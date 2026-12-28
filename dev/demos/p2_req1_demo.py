"""Driver for dev/demos/P2-REQ1.sh: the ten clauses of docs/tickets/P2-REQ1/README.md "Demo".

One mode per clause, each on a new ledger (the database in ``TL_DB``). A clause that is built is a
function in ``CLAUSES``: it prints ``ok <what>`` lines and returns the text of its ``RESULT`` line.
A clause with no function there is not built: it prints ``FAIL`` with its number and exits 1. The
unit that builds a clause adds its function.

Commands run as a person would run them (``tl_testkit.requisitions``: access word, intent,
handler); stock is made by the materials commands (``tl_testkit.materials.acc_s3``).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import text
from tl_adapters.db import as_target, create_schema, open_uow, rebuild_projections
from tl_api.routes.requisitions import RequisitionDetailBody
from tl_api.tokens import add_token
from tl_cli.main import app
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.queries import find_account
from tl_core.constraints.commands import ClearConstraint
from tl_core.modules import ConfidentialSource
from tl_core.services.errors import ServiceError
from tl_core.webhooks.dispatch import Dispatcher
from tl_core.webhooks.rows import OutboxRow
from tl_mod_awp.readiness.checks import ConstraintsCleared
from tl_mod_awp.readiness.engine import evaluate_now
from tl_mod_cost.handlers.snapshots import ImportCostSnapshot, handle_import_cost_snapshot
from tl_mod_cost.imports.model import CostRow
from tl_mod_materials.handlers.locations import DefineLocation, handle_define_location
from tl_mod_materials.handlers.movements import ReserveStock, handle_reserve_stock
from tl_mod_materials.handlers.po_lines import RecordPoLine, handle_record_po_line
from tl_mod_materials.reports import build_report, to_csv
from tl_mod_requisitions.module import PROPOSABLE
from tl_mod_requisitions.readiness import requisitions_fulfilled
from tl_testkit.api.harness import Harness
from tl_testkit.awp.awp_world import World as AwpWorld
from tl_testkit.materials import acc_s3
from tl_testkit.requisitions.req_world import IWP, PASSWORD, SCOPE, World
from tl_tui.layout import plain_lines
from tl_tui.requisition_text import req_page
from tl_tui.text import unit_label
from typer.testing import CliRunner

FLANGE = "FLG-6-150"
PROJECT = SCOPE.removeprefix("project:")


def check(condition: object, what: str) -> None:
    if not condition:
        raise SystemExit(f"FAIL {what}")
    print(f"ok {what}")


def refused(call: Callable[[], Any], error: type[Exception] = ServiceError) -> str:
    try:
        call()
    except error as caught:
        return str(caught)
    raise SystemExit(f"FAIL expected {error.__name__}, nothing was refused")


class Yard:
    """A new ledger with the people, a laydown ``L2``, stock and requisitions."""

    def __init__(self) -> None:
        self.db = as_target(os.environ["TL_DB"])
        create_schema(self.db)
        self.world = World(self.db)
        self.world.people()
        self.world.editions()
        self.objects = tempfile.TemporaryDirectory()
        self.mat = acc_s3.World(self.db, Path(self.objects.name))
        self.mat.project = SCOPE
        self.mat.tree()
        self.mat.run(
            handle_define_location,
            DefineLocation,
            code="L2",
            title="Laydown 2",
            kind="laydown",
            parent_code="WH",
        )
        self.items: dict[str, str] = {}

    def item(self, code: str = FLANGE, *, consumable: bool = False) -> str:
        if code not in self.items:
            self.items[code] = self.mat.item(code, consumable=consumable)
        return self.items[code]

    def lot(self, qty: str, day: int, code: str = FLANGE, **more: Any) -> str:
        self.item(code)
        made = self.mat.deliver(
            [{"item_code": code, "qty": qty}],
            location="L2",
            received_on=f"2026-11-{day:02d}",
            **more,
        )
        return self.mat.lot(made.stream_id)

    def on_hand(self, lot: str) -> Decimal:
        found = self.mat.balance(lot, "L2")
        return Decimal(0) if found is None else found[0]

    def cost_code(self, code: str = "4210-PIP") -> str:
        self.mat.run(
            handle_import_cost_snapshot,
            ImportCostSnapshot,
            period="2026-10",
            as_of="2026-10-31",
            rows=[CostRow(code=code, description="Piping", figures={})],
        )
        return self.mat.id_of(code)

    def approved(
        self,
        *lines: tuple[str, str],
        cost_code: str | None = None,
        schedule: bool = True,
        **more: Any,
    ) -> tuple[str, str]:
        """A material requisition raised, approved and (``schedule``) scheduled:
        ``(id, work order id)``."""
        body = {
            "kind": "material",
            "subject": "Flanges",
            "need_by": "2026-11-20",
            "lines": [
                {"item_id": self.item(c), "qty": q, "uom": "EA", "cost_code_id": cost_code}
                for c, q in lines
            ],
        }
        rid = str(self.world.call("uma", "RaiseRequisition", requisition=body, **more).stream_id)
        self.act("sue", "ApproveRequisition", rid)
        wid = self.world.work_order_of(rid)
        if schedule:
            self.act(
                "sue",
                "ScheduleWorkOrder",
                wid,
                planned_start="2026-11-20",
                planned_finish="2026-11-21",
            )
        return rid, wid

    def act(self, who: str, name: str, record: str, **fields: Any) -> Any:
        field = "work_order" if "WorkOrder" in name else "requisition"
        return self.world.call(
            who, name, expected_version=self.world.version(record), **{field: record}, **fields
        )

    def fulfil(self, rid: str, who: str = "uma") -> Any:
        return self.act(who, "FulfilRequisition", rid)

    def event(self, rid: str) -> list[dict[str, Any]]:
        """The lines of the last ``Requisition.Fulfilled`` as the requisition's history has it."""
        found = self.world.rows(
            "SELECT payload FROM events WHERE stream_id = :i AND "
            "event_type = 'Requisition.Fulfilled' ORDER BY seq DESC",
            i=rid,
        )[0]["payload"]
        return (json.loads(found) if isinstance(found, str) else found)["lines"]

    def picks(self, rid: str) -> list[list[tuple[str, str]]]:
        return [[(p["lot_id"], p["qty"]) for p in line["picks"]] for line in self.event(rid)]

    def shortages(self, rid: str) -> list[dict[str, Any]]:
        return self.world.rows(
            "SELECT r.id, r.key, COALESCE(r.status, 'Open') AS state, c.description_text, "
            "c.target_id, c.target_ref_text, c.clear_reason, c.phase, c.category "
            "FROM cur_core_constraint c JOIN cur_core_record r ON r.id = c.id "
            "WHERE c.subject_id = :i ORDER BY r.key",
            i=rid,
        )

    def open_shortage(self, rid: str) -> dict[str, Any]:
        found = [c for c in self.shortages(rid) if c["state"] == "Open"]
        if len(found) != 1:
            raise SystemExit(f"FAIL one open shortage expected: {found}")
        return found[0]


def fifo() -> str:
    y = Yard()
    a, b = y.lot("6", 2), y.lot("10", 9)
    code = y.cost_code()
    rid, _ = y.approved((FLANGE, "8"), cost_code=code)
    y.fulfil(rid)
    check(y.picks(rid) == [[(a, "6.000"), (b, "2.000")]], "8 EA come 6 from lot A, 2 from lot B")
    issues = y.world.rows(
        "SELECT cost_code_id, qty FROM cur_materials_movement "
        "WHERE kind = 'issue' ORDER BY qty DESC"
    )
    check(
        [(i["cost_code_id"], Decimal(str(i["qty"]))) for i in issues] == [(code, 6), (code, 2)],
        "the movement log shows two issues under the line's cost code",
    )
    return "FIFO across two lots, both picks on the requisition"


def partial() -> str:
    y = Yard()
    b = y.lot("8", 9)
    rid, _ = y.approved((FLANGE, "5"), (FLANGE, "7"))
    y.fulfil(rid)
    check(y.picks(rid) == [[(b, "5.000")], [(b, "3.000")]], "line 1 gets 5, line 2 gets 3 of 8")
    check(y.event(rid)[1]["short_qty"] == "4.000", "line 2 is short 4: no stock claimed twice")
    c = y.lot("10", 12)
    y.fulfil(rid)
    check(y.picks(rid) == [[(c, "4.000")]], "lot C gives line 2 its 4")
    return "partial fulfil and two lines of one item"


def reservations() -> str:
    y = Yard()
    mine, other = y.world.record(IWP, "IWP-1"), y.world.record(IWP, "IWP-2")
    a, b = y.lot("4", 2), y.lot("4", 9)
    y.item()
    own = y.mat.mto_line(y.item(), "4", work_package=mine)
    theirs = y.mat.mto_line(y.item(), "4", work_package=other, n=2)
    for lot, qty, line in ((b, "3", own), (a, "4", theirs)):
        movement = acc_s3.mv(y.mat.lot_key(lot), qty, from_location="L2", mto_line_id=line)
        y.mat.run(handle_reserve_stock, ReserveStock, movements=[movement])
    rid, _ = y.approved((FLANGE, "8"), for_record_id=mine)
    y.fulfil(rid)
    picks = y.event(rid)[0]["picks"]
    check(
        [(p["lot_id"], p["qty"], p.get("mto_line_id")) for p in picks]
        == [(b, "3.000", own), (b, "1.000", None)],
        "the IWP's reservation is issued first",
    )
    held = y.world.rows("SELECT mto_line_id FROM cur_materials_reservation WHERE qty <> '0'")
    check(own not in [h["mto_line_id"] for h in held], "and that reservation falls")
    check(y.on_hand(a) == 4, "another IWP's reserved stock is never taken, with nothing else left")
    return "own-package reservations first, another IWP's never"


def units() -> str:
    y = Yard()
    y.item()
    y.item("GLV", consumable=True)
    y.lot("10", 2, code="GLV")
    y.lot("2", 2)
    bad = {
        "kind": "material",
        "subject": "Flanges",
        "lines": [{"item_id": y.item(), "qty": "1", "uom": "kg"}],
    }
    said = refused(lambda: y.world.call("uma", "RaiseRequisition", requisition=bad))
    check(said == "line 1: the unit is not the item's unit", f"a wrong unit is refused: {said}")
    rid, _ = y.approved((FLANGE, "1"), ("GLV", "2"))
    said = refused(lambda: y.fulfil(rid))
    check(said == "line 2: a consumable is issued against a cost code", f"refused: {said}")
    code = y.cost_code()
    rid, _ = y.approved(("GLV", "2"), cost_code=code)
    y.fulfil(rid)
    report = subprocess.run(
        ["tl", "mat", "report", "consumables_by_cost_code", "--project", PROJECT],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    check("4210-PIP  GLV  EA  2" in report, "tl mat report shows the issue under the cost code")
    words = ("price", "value", "currency")
    found = y.world.rows(
        "SELECT payload FROM events WHERE event_type IN ('Requisition.Fulfilled', "
        "'Requisition.Raised', 'StockLot.Moved')"
    )
    text_ = " ".join(str(f["payload"]) for f in found)
    check(not [w for w in words if f'"{w}' in text_], "no price or value field anywhere")
    return "unit and cost code refusals; consumables by cost code; no price"


def purchase() -> str:
    y = Yard()
    y.lot("4", 2)
    rid, wid = y.approved((FLANGE, "8"), (FLANGE, "1"))
    y.fulfil(rid)
    first = y.open_shortage(rid)
    check(
        (first["phase"], first["category"], first["target_ref_text"])
        == ("start", "materials", "buy FLG-6-150 4 EA"),
        "one blocking constraint, phase start, buy FLG-6-150 4 EA",
    )
    said = refused(lambda: y.act("sue", "StartWorkOrder", wid))
    check(first["key"] in said, f"the start is refused naming {first['key']}")
    y.lot("1", 3)
    y.fulfil(rid)
    check(y.open_shortage(rid)["key"] == first["key"], "the same lines short keep the key")
    y.lot("3", 4)
    y.fulfil(rid)
    second = y.open_shortage(rid)
    check(second["key"] != first["key"], "a different set of lines short raises a new key")
    check(second["description_text"] == "requisition is short on 1 lines", "with the new count")
    return "shortage to a purchase need, and its refresh"


def poline() -> str:
    y = Yard()
    y.item()
    line = y.mat.run(
        handle_record_po_line,
        RecordPoLine,
        po_number="4471",
        line_no=3,
        item_code=FLANGE,
        qty_ordered="8",
        uom="EA",
        promised_date="2026-11-18",
    ).stream_id
    rid, wid = y.approved((FLANGE, "8"))
    y.fulfil(rid)
    check(y.open_shortage(rid)["target_id"] == line, "the constraint targets PO line 4471-3")
    y.lot("8", 18, po_line="4471-3")
    y.fulfil(rid)
    check(
        [(c["state"], c["clear_reason"]) for c in y.shortages(rid)] == [("Cleared", "fulfilled")],
        "after the receipt and a full fulfil it is Cleared (fulfilled)",
    )
    y.act("sue", "StartWorkOrder", wid)
    check(y.world.state(wid) == "In progress", "and the work order starts")

    rid, wid = y.approved((FLANGE, "3"))
    y.fulfil(rid)
    held = y.open_shortage(rid)
    y.world.core_call(
        "ada",
        ClearConstraint(
            actor="user:ada", source="demo", scope=SCOPE, constraint=held["id"], reason="Waived"
        ),
    )
    y.lot("1", 19)
    y.fulfil(rid)
    check([c["state"] for c in y.shortages(rid)] == ["Cleared"], "a waived shortage stays waived")
    y.act("sue", "StartWorkOrder", wid)
    y.act("sue", "CompleteWorkOrder", wid)
    check(
        y.world.state(rid) == "Done" and not [c for c in y.shortages(rid) if c["state"] == "Open"],
        "the work starts short and completion leaves no open shortage",
    )
    return "shortage to a PO line, the waive and the clear"


def access() -> str:
    y = Yard()
    y.lot("1", 2)
    rid, _ = y.approved((FLANGE, "3"), schedule=False)

    def grant(name: str, module: str, role: str) -> None:
        with open_uow(y.db) as uow:
            view = find_account(uow.conn(), username=name)
            assert view is not None
            grant_module_role(
                uow,
                GrantModuleRole(
                    actor="user:ada",
                    source="demo",
                    account_id=view.account_id,
                    project=SCOPE,
                    module=module,
                    role=role,
                    reason="demo",
                ),
            )

    y.world.person("val", ("user",), grant="viewer")
    y.world.person("vic", ("user",))
    grant("vic", "materials", "viewer")
    before = y.mat.events()
    refused(lambda: y.fulfil(rid, "val"), ForbiddenError)
    check(True, "a person without requisitions.fulfil is refused")
    refused(lambda: y.fulfil(rid, "vic"), ForbiddenError)
    check(True, "a person without materials.move is refused")
    with tempfile.TemporaryDirectory() as root:
        harness = Harness.build(Path(root), target=y.db)
        try:
            client = harness.client_for(None)
            token = add_token(harness.settings.tokens_path, "agent:triage")
            response = client.post(
                "/commands/FulfilRequisition",
                json={"scope": SCOPE, "requisition": rid, "expected_version": 1},
                headers={"Authorization": f"Bearer {token}"},
            )
        finally:
            harness.close()
    check(response.status_code == 403 and y.mat.events() == before, "an agent token is refused")
    check(
        "FulfilRequisition" not in [p.model.__name__ for p in PROPOSABLE],
        "there is no propose tool for it",
    )
    y.fulfil(rid)
    said = refused(lambda: y.act("uma", "CancelRequisition", rid, reason="No"))
    check(said == "a requisition with issued stock cannot be cancelled; complete it", said)
    return "both access words, no agent, and no cancel after an issue"


def readiness() -> str:
    y = Yard()
    y.item()
    iwp = AwpWorld(y.db).iwp("Rack A", planned_start="2026-11-20", planned_finish="2026-11-27")
    rid, _ = y.approved((FLANGE, "8"), for_record_id=iwp)
    checks = {c.name: c for c in (ConstraintsCleared(), requisitions_fulfilled())}

    def evaluate() -> tuple[bool, str]:
        with open_uow(y.db) as uow:
            found = evaluate_now(uow, iwp, date(2026, 11, 1), checks)
        states = {c.name: c.state for c in found.checks}
        return found.ready, states["requisitions_fulfilled"]

    def holds() -> list[tuple[str, str, str]]:
        found = y.world.rows(
            "SELECT c.phase, c.check_name, COALESCE(r.status, 'Open') AS state "
            "FROM cur_core_constraint c JOIN cur_core_record r ON r.id = c.id "
            "WHERE c.subject_id = :i",
            i=iwp,
        )
        return [(c["phase"], c["check_name"], c["state"]) for c in found]

    held = [("ready", "requisitions_fulfilled", "Open")]
    check(
        evaluate() == (False, "blocked") and holds() == held,
        "blocked, and the IWP carries one readiness constraint of phase ready",
    )
    y.mat.run(
        handle_record_po_line,
        RecordPoLine,
        po_number="4471",
        line_no=3,
        item_code=FLANGE,
        qty_ordered="8",
        uom="EA",
        promised_date="2026-11-18",
    )
    check(
        evaluate() == (False, "pending") and holds() == held,
        "with a PO line promised before the planned start: pending, still not ready",
    )
    y.lot("8", 18, po_line="4471-3")
    y.fulfil(rid)
    check(
        evaluate() == (True, "ok") and holds() == [("ready", "requisitions_fulfilled", "Cleared")],
        "after the receipt and a full fulfil: ok, and the IWP constraint is Cleared",
    )
    return "the IWP is not ready until its requisition is met"


@contextmanager
def restricted_iwp(y: Yard, iwp: str) -> Iterator[None]:
    """A test-only class source, as no command classes a record: every IWP is ``internal``, ``iwp``
    is ``restricted``. It holds in this process, until the block ends."""
    with open_uow(y.db) as uow:
        conn = uow.conn()
        conn.execute(text("CREATE TABLE x_req_class (id TEXT PRIMARY KEY, cls TEXT)"))
        conn.execute(
            text(
                "INSERT INTO x_req_class SELECT id, 'internal' FROM cur_core_record "
                "WHERE type = 'awp.IWP'"
            )
        )
        conn.execute(text("UPDATE x_req_class SET cls = 'restricted' WHERE id = :i"), {"i": iwp})
    real = cf.confidential_sources
    source = ConfidentialSource(
        record_types=frozenset({"awp.IWP"}),
        table="x_req_class",
        id_column="id",
        class_column="cls",
    )
    cf.confidential_sources = lambda: [*real(), source]
    try:
        yield
    finally:
        cf.confidential_sources = real


def hidden() -> str:
    y = Yard()
    awp = AwpWorld(y.db)
    iwp = awp.iwp("Rack A")
    lot = y.lot("2", 2)
    rid, _ = y.approved((FLANGE, "4"), for_record_id=iwp)
    y.fulfil(rid)

    def key_of(record: str) -> str:
        return str(
            y.world.rows("SELECT key FROM cur_core_record WHERE id = :i", i=record)[0]["key"]
        )

    key, iwp_key, shortage = key_of(rid), key_of(iwp), y.open_shortage(rid)["key"]
    with open_uow(y.db) as uow:
        evaluate_now(uow, iwp, date(2026, 11, 1))
    with open_uow(y.db, readonly=True) as uow:
        issues = [e for e in uow.ledger.read_stream(lot) if e.payload.get("kind") == "issue"]
    lot_key = key_of(lot)
    unknown = "P123-REQ-MAT-9999"

    with restricted_iwp(y, iwp), tempfile.TemporaryDirectory() as root:
        env = {"TL_ENV": "dev", "TL_SESSION_FILE": str(Path(root) / "session.json")}

        def tl(*argv: str, stdin: str | None = None) -> tuple[int, str]:
            done = CliRunner().invoke(app, ["--db", str(y.db), *argv], input=stdin, env=env)
            return done.exit_code, done.output

        check(tl("login", "rob", "--password-stdin", stdin=PASSWORD + "\n")[0] == 0, "rob is in")
        before = y.mat.events()
        said = [tl("req", "fulfil", k, "--project", PROJECT) for k in (key, unknown)]
        check(
            said[0][0] != 0
            and (said[0][0], said[0][1].replace(key, unknown)) == said[1]
            and y.mat.events() == before,
            f"fulfil of the restricted key and of an unknown one: {said[1][1].strip()}",
        )

        harness = Harness.build(Path(root), target=y.db)
        try:
            harness.tokens["user:rob"] = add_token(harness.settings.tokens_path, "user:rob")
            client = harness.client_for("user:rob")
            listed = client.get(f"/projects/{PROJECT}/constraints").json()
            history = client.get("/events", params={"scope": SCOPE, "record_id": lot}).text
            answers = [
                client.get(f"/projects/{PROJECT}/awp/iwps/{number}/readiness")
                for number in (iwp_key, "P123-IWP-PIP-9999")
            ]
        finally:
            harness.close()
        check(listed == {"rows": [], "total": 0}, "no constraint is listed or counted")

        def clean(found: str) -> bool:
            return rid not in found and key not in found and shortage not in found

        check(
            "StockLot.Moved" in history and clean(history),
            "the lot's history has the movement and no requisition",
        )
        bodies = [webhook_body(y, event) for event in issues]
        check(
            bodies and all(clean(body) for body in bodies),
            "the webhook body of the issue names no requisition",
        )
        with open_uow(y.db, readonly=True) as uow, cf.use_viewer(cf.LOWEST):
            sheet = to_csv(build_report(uow.conn(), SCOPE, "movement_log"))
        check(lot_key in sheet and clean(sheet), "the movement log CSV names no requisition")
        check(
            [a.status_code for a in answers] == [404, 404]
            and answers[0].text.replace(iwp_key, "P123-IWP-PIP-9999") == answers[1].text,
            "the IWP's readiness answers as missing",
        )
    return "a requisition for a restricted IWP answers as missing on every surface"


def webhook_body(y: Yard, event: Any) -> str:
    """The signed body of ``event`` for a subscription owner who reads at the lowest class."""
    row = OutboxRow(
        seq=event.seq,
        event_id=event.event_id,
        scope=event.scope,
        event_type=event.event_type,
        stream_id=event.stream_id,
        stream_type=event.stream_type,
        stream_version=event.stream_version,
        subject_id=event.stream_id,
        actor=event.actor,
        recorded_at=event.recorded_at.isoformat(),
        correlation_id=event.correlation_id,
        data={
            "origin": {"id": event.stream_id},
            "changes": {},
            "links": [],
            "detail": event.payload,
        },
    )
    with open_uow(y.db) as uow, cf.use_viewer(cf.LOWEST):
        dispatcher = Dispatcher(lambda readonly=False: uow)  # type: ignore[arg-type,misc,return-value]
        return dispatcher.render_body(uow, row, "full")


def rebuild() -> str:
    y = Yard()
    y.lot("6", 2)
    y.lot("1", 3)
    rid, _ = y.approved((FLANGE, "8"), ("GSK", "2"))
    y.fulfil(rid)
    key = y.world.rows("SELECT key FROM cur_core_record WHERE id = :i", i=rid)[0]["key"]

    def stored() -> list[Any]:
        return [
            y.world.requisition(rid)["lines_json"],
            y.world.rows("SELECT * FROM cur_materials_stock ORDER BY lot_id, location_id"),
            y.shortages(rid),
        ]

    def surfaces() -> list[Any]:
        with tempfile.TemporaryDirectory() as root:
            harness = Harness.build(Path(root), target=y.db)
            try:
                harness.tokens["user:uma"] = add_token(harness.settings.tokens_path, "user:uma")
                response = harness.client_for("user:uma").get(
                    f"/projects/{PROJECT}/requisitions/{key}"
                )
            finally:
                harness.close()
        body = RequisitionDetailBody.model_validate(response.json())
        with tempfile.TemporaryDirectory() as home:  # a session of this clause alone
            env = {**os.environ, "TL_SESSION_FILE": str(Path(home) / "session.json")}

            def tl(*argv: str, stdin: str = "") -> str:
                return subprocess.run(
                    ["tl", *argv], input=stdin, env=env, check=True, capture_output=True, text=True
                ).stdout

            tl("login", "uma", "--password-stdin", stdin=PASSWORD + "\n")
            shown = tl("req", "show", key, "--project", PROJECT).splitlines()
        page = plain_lines(req_page(body, panel=True), width=170)
        return [body, shown, [line.split() for line in page]]

    before, seen = stored(), surfaces()
    rebuild_projections(y.db)
    check(stored() == before, "a rebuild gives the same fulfilled quantities, stock, constraints")
    again = surfaces()
    check(again == seen, "and API, CLI and TUI say the same as before it")
    body, shown, rows = again
    done = body.fulfilment
    check(
        done is not None
        and [(x.issued, x.short) for x in done.lines] == [("7", "1"), ("0", "2")]
        and len(done.picks) == 2
        and done.shortage == y.open_shortage(rid)["key"],
        "the API shows 7 of 8 and 0 of 2, two picks and the open shortage",
    )
    assert done is not None
    printed = [
        f"line {x.line}  {x.item}  qty {x.asked} {x.uom}  fulfilled {x.issued}  short {x.short}"
        for x in done.lines
    ]
    printed += [f"pick {p.line}  {p.lot}  {p.location}  {p.qty}" for p in done.picks]
    printed.append(f"shortage {done.shortage}")
    check(
        [line for line in shown if line.startswith(("line ", "pick ", "shortage "))] == printed,
        "tl req show prints the same lines, picks and shortage key",
    )
    table = [
        [str(x.line), x.item, x.asked, x.issued, x.short, unit_label(x.uom)] for x in done.lines
    ]
    table += [[str(p.line), p.lot, p.location, p.qty] for p in done.picks]
    table.append(["Shortage", str(done.shortage)])
    check(all(row in rows for row in table), "the terminal panel shows the same")
    return "a rebuild agrees; API, CLI and TUI show the same fulfilment"


#: mode -> (clause number, what the clause shows), in the plan's order
MODES: dict[str, tuple[int, str]] = {
    "fifo": (1, "stock is issued first in, first out, and the requisition shows both picks"),
    "partial": (2, "a partial fulfil and two lines of one item claim no stock twice"),
    "reservations": (3, "own-package reservations are issued first, another IWP's never"),
    "units": (4, "a wrong unit and a missing cost code are refused; no price anywhere"),
    "purchase": (5, "a shortage is a start constraint naming a purchase need, and it refreshes"),
    "poline": (6, "a shortage targets a PO line; the waive and the clear let the work start"),
    "readiness": (7, "the IWP is not ready until its requisition is met"),
    "hidden": (8, "a requisition for a restricted IWP answers as missing on every surface"),
    "access": (9, "both access words, no agent, and no cancel after an issue"),
    "rebuild": (10, "a rebuild agrees, and API, CLI and TUI show the same fulfilment lines"),
}
CLAUSES: dict[str, Callable[[], str]] = {
    "fifo": fifo,
    "partial": partial,
    "reservations": reservations,
    "units": units,
    "purchase": purchase,
    "poline": poline,
    "readiness": readiness,
    "hidden": hidden,
    "access": access,
    "rebuild": rebuild,
}


def main(argv: list[str]) -> int:
    mode = argv[0] if len(argv) == 1 else ""
    if mode not in MODES:
        print(f"usage: p2_req1_demo.py {{{'|'.join(MODES)}}}", file=sys.stderr)
        return 2
    number, title = MODES[mode]
    built = CLAUSES.get(mode)
    if built is None:
        print(f"FAIL clause {number}: not built: {title}")
        return 1
    print(f"RESULT {built()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
