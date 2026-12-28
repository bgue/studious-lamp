"""The readiness check ``requisitions_fulfilled`` (P2-REQ1 S4, ADR-0060 d6): what it answers for one
IWP, that it answers for the lowest viewer whoever runs it, and that the engine raises and clears
the IWP constraint from it."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import event, text
from tl_adapters.db import DbTarget, as_target, make_engine, open_uow
from tl_core import confidentiality as cf
from tl_core import modules as core_modules
from tl_core.constraints.commands import ClearConstraint
from tl_core.constraints.queries import list_constraints
from tl_core.modules import ConfidentialSource
from tl_core.readiness import (
    CheckResult,
    ContractViolation,
    ContractWorld,
    IwpFacts,
    check_readiness_contract,
    load_checks,
)
from tl_mod_awp import readiness as rd
from tl_mod_awp.handlers import signoff
from tl_mod_awp.readiness import engine, hooks, views
from tl_mod_awp.readiness.checks import ConstraintsCleared
from tl_mod_materials.handlers.movements import ReserveStock, handle_reserve_stock
from tl_mod_materials.handlers.po_lines import RecordPoLine, handle_record_po_line
from tl_mod_materials.handlers.receipts import CreateReceipt, handle_create_receipt
from tl_mod_requisitions.names import MATERIAL
from tl_mod_requisitions.readiness import (
    NO_REQUISITION,
    UNKNOWN,
    RequisitionsFulfilled,
    requisitions_fulfilled,
)
from tl_testkit.accept.s4_world import fake_event
from tl_testkit.awp.awp_world import World as AwpWorld
from tl_testkit.materials import acc_s3
from tl_testkit.requisitions.req_world import IWP, SCOPE, World

TODAY = date(2026, 11, 1)
START = date(2026, 11, 20)
TYPES = frozenset({MATERIAL, "materials.Receipt", "materials.POLineRef", "materials.StockLot"})
WAITING = "waiting on approval, stock, a receipt or a PO line"
SHORT = "short with nothing to cover it"
FINISHED = "finished with material not issued"


def met(m: int, t: int) -> str:
    return f"{m}/{t} material requisitions met"


class Rig:
    def __init__(self, world: World, tmp_path: Path) -> None:
        self.world = world
        self.yard = acc_s3.World(world.db, tmp_path / "objects")
        self.yard.project, self.yard.number = SCOPE, "P123"
        self.yard.tree()
        self.code = self.yard.code("FLG")
        self.item = self.yard.item(self.code, category="flange")
        self.engine = make_engine(world.db)
        self.check = requisitions_fulfilled()

    # --- what there is to cover a shortage with ------------------------------------------------

    def lot(self, qty: str) -> str:
        made = self.yard.deliver([{"item_code": self.code, "qty": qty}])
        return self.yard.lot(made.stream_id)

    def reserve(self, lot: str, qty: str, work_package: str) -> None:
        line = self.yard.mto_line(self.item, qty, work_package=work_package)
        movement = acc_s3.mv(self.yard.lot_key(lot), qty, from_location="LA", mto_line_id=line)
        self.yard.run(handle_reserve_stock, ReserveStock, movements=[movement])

    def po(self, number: str, promised: str | None) -> str:
        return self.yard.run(
            handle_record_po_line,
            RecordPoLine,
            po_number=number,
            line_no=1,
            item_code=self.code,
            qty_ordered="100",
            uom="EA",
            promised_date=promised,
        ).stream_id

    def booked(self) -> str:
        return self.yard.run(
            handle_create_receipt,
            CreateReceipt,
            received_on="2026-11-02",
            location_code="LA",
            lines=[{"item_code": self.code, "qty": "1"}],
        ).stream_id

    # --- requisitions ----------------------------------------------------------------------------

    def raise_one(self, iwp: str | None, *qtys: str, approve: bool = True) -> str:
        body = {
            "kind": "material",
            "subject": "Flanges",
            "lines": [{"item_id": self.item, "qty": q, "uom": "EA"} for q in qtys or ("4",)],
        }
        more = {} if iwp is None else {"for_record_id": iwp}
        rid = str(self.world.call("uma", "RaiseRequisition", requisition=body, **more).stream_id)
        if approve:
            self.world.call(
                "sue",
                "ApproveRequisition",
                requisition=rid,
                expected_version=self.world.version(rid),
            )
        return rid

    def sql(self, statement: str, **params: Any) -> None:
        with open_uow(self.world.db) as uow:
            uow.conn().execute(text(statement), params)

    def fulfilled(self, rid: str, *qtys: str) -> None:
        """S3 is not merged: ``fulfilled_qty`` is written into ``lines_json`` by hand."""
        row = self.world.row(MATERIAL, rid)
        held = row["lines_json"]
        lines = json.loads(held) if isinstance(held, str) else held
        for line, qty in zip(lines, qtys, strict=True):
            line["fulfilled_qty"] = qty
        self.sql(
            "UPDATE cur_requisitions_material_requisition SET lines_json = :j WHERE id = :i",
            j=json.dumps(lines),
            i=rid,
        )

    def state(self, rid: str, status: str) -> None:
        self.sql("UPDATE cur_core_record SET status = :s WHERE id = :i", s=status, i=rid)

    # --- the check -----------------------------------------------------------------------------

    def facts(self, iwp: str, start: date | None = START) -> IwpFacts:
        return IwpFacts(
            record_id=iwp, scope=SCOPE, key="IWP-1", status="Issued", planned_start=start
        )

    def answer(self, iwp: str, start: date | None = START) -> CheckResult:
        with self.engine.connect() as conn:
            return self.check.evaluate(conn, self.facts(iwp, start), TODAY)


@pytest.fixture
def rig(world: World, tmp_path: Path) -> Iterator[Rig]:
    r = Rig(world, tmp_path)
    yield r
    r.engine.dispose()


@pytest.fixture
def iwp(world: World) -> str:
    return world.record(IWP, "IWP-1")


def refs(result: CheckResult) -> list[str]:
    return [r.record_id for r in result.resolve_via]


def contract(rig: Rig, iwp: str, expect_n_a: bool) -> None:
    there = ContractWorld(
        rig.engine.connect, rig.facts(iwp), TODAY, TYPES | {"awp.IWP"}, expect_n_a
    )
    try:
        check_readiness_contract(rig.check, there)
    except ContractViolation as exc:  # pragma: no cover - the failure text is the message
        pytest.fail(str(exc))


def test_the_check_is_found_by_name_and_watches_four_types() -> None:
    found = load_checks()["requisitions_fulfilled"]
    assert isinstance(found, RequisitionsFulfilled)
    assert (found.name, found.version) == ("requisitions_fulfilled", "3")
    assert found.watches == TYPES


def test_no_requisition_serves_the_iwp_is_n_a(rig: Rig, iwp: str) -> None:
    contract(rig, iwp, True)
    rig.raise_one(rig.world.record(IWP, "IWP-2"))  # another work package's
    rig.raise_one(None)
    cancelled = rig.raise_one(iwp, approve=False)
    rig.world.call(
        "uma",
        "CancelRequisition",
        requisition=cancelled,
        expected_version=rig.world.version(cancelled),
        reason="Not needed",
    )
    rejected = rig.raise_one(iwp, approve=False)
    rig.world.call(
        "sue",
        "RejectRequisition",
        requisition=rejected,
        expected_version=rig.world.version(rejected),
        reason="No budget",
    )
    voided = rig.raise_one(iwp)
    rig.sql("UPDATE cur_core_record SET voided = :y WHERE id = :i", y=True, i=voided)
    got = rig.answer(iwp)
    assert (got.state, got.detail, got.resolve_via) == ("n_a", NO_REQUISITION, [])
    assert got.count_total is None


def test_ok_by_quantity(rig: Rig, iwp: str) -> None:
    rid = rig.raise_one(iwp, "4", "2.5")
    rig.fulfilled(rid, "4.000", "2.499")
    assert rig.answer(iwp).state == "blocked"  # one line is not met
    rig.fulfilled(rid, "4.000", "2.500")
    contract(rig, iwp, False)
    got = rig.answer(iwp)
    assert (got.state, got.detail, got.resolve_via) == ("ok", met(1, 1), [])
    assert (got.count_ok, got.count_total) == (1, 1)


@pytest.mark.parametrize("status", ["Done", "Closed"])
def test_ok_by_state(rig: Rig, iwp: str, status: str) -> None:
    """A state alone meets nothing: a finished requisition is met by its quantities (D25)."""
    rid = rig.raise_one(iwp, "4", "2")
    rig.state(rid, status)
    rig.fulfilled(rid, "4", "1.999")
    got = rig.answer(iwp)
    assert (got.state, got.detail) == (
        "blocked",
        f"{met(0, 1)}; 1 {FINISHED}; quantity short 0.001",
    )
    assert (refs(got), got.count_ok, got.count_total) == ([rid], 0, 1)
    rig.fulfilled(rid, "4", "2")
    got = rig.answer(iwp)
    assert (got.state, got.detail, got.resolve_via) == ("ok", met(1, 1), [])


@pytest.mark.parametrize("status", ["Done", "Closed"])
def test_a_finished_requisition_is_blocked_whatever_could_cover_it(
    rig: Rig, iwp: str, status: str
) -> None:
    """It cannot be fulfilled any more, so stock, a receipt and a PO line change nothing."""
    rid = rig.raise_one(iwp)
    rig.state(rid, status)
    rig.lot("4")
    rig.booked()
    rig.po("9001", "2026-11-03")
    contract(rig, iwp, False)
    got = rig.answer(iwp)
    assert (got.state, got.detail) == ("blocked", f"{met(0, 1)}; 1 {FINISHED}; quantity short 4")
    assert refs(got) == [rid]  # no PO line: it could not resolve anything


def test_finished_is_counted_beside_the_short_and_the_waiting(rig: Rig, iwp: str) -> None:
    done, waiting = rig.raise_one(iwp), rig.raise_one(iwp, approve=False)
    rig.state(done, "Done")
    got = rig.answer(iwp)
    assert (got.state, got.detail) == (
        "blocked",
        f"{met(0, 2)}; 1 {FINISHED}; 1 {WAITING}; quantity short 8",
    )
    assert refs(got) == [done, waiting]
    short = rig.raise_one(iwp)
    got = rig.answer(iwp)
    assert got.detail == f"{met(0, 3)}; 1 {FINISHED}; 1 {SHORT}; 1 {WAITING}; quantity short 12"
    assert refs(got) == [done, waiting, short]


def test_pending_because_requested(rig: Rig, iwp: str) -> None:
    rid = rig.raise_one(iwp, approve=False)
    contract(rig, iwp, False)
    got = rig.answer(iwp)
    assert got.state == "pending" and got.detail == f"{met(0, 1)}; 1 {WAITING}"
    assert refs(got) == [rid] and got.resolve_via[0].record_type == MATERIAL
    assert got.resolve_via[0].key == rid  # the id, never the record's key


def test_pending_because_stock_covers_the_short_quantity(rig: Rig, iwp: str) -> None:
    rid = rig.raise_one(iwp, "6")
    rig.fulfilled(rid, "2")  # 4 short
    rig.lot("4")
    got = rig.answer(iwp)
    assert got.state == "pending" and got.detail == f"{met(0, 1)}; 1 {WAITING}"
    assert refs(got) == [rid]


def test_the_short_quantity_of_an_item_is_summed_over_the_lines(rig: Rig, iwp: str) -> None:
    rig.raise_one(iwp, "4", "4")
    rig.lot("7.999")
    assert rig.answer(iwp).state == "blocked"  # each line alone would be covered
    rig.lot("0.001")
    assert rig.answer(iwp).state == "pending"


def test_pending_because_of_an_open_receipt(rig: Rig, iwp: str) -> None:
    rig.raise_one(iwp)
    rig.booked()
    assert rig.answer(iwp).state == "pending"


def test_pending_because_of_a_po_line_by_planned_start(rig: Rig, iwp: str) -> None:
    rid = rig.raise_one(iwp)
    line = rig.po("9001", START.isoformat())
    got = rig.answer(iwp)
    assert got.state == "pending" and got.detail == f"{met(0, 1)}; 1 {WAITING}"
    assert [(r.record_id, r.record_type) for r in got.resolve_via] == [
        (rid, MATERIAL),
        (line, "materials.POLineRef"),
    ]


def test_blocked_with_nothing_to_cover_it(rig: Rig, iwp: str) -> None:
    short, waiting = rig.raise_one(iwp), rig.raise_one(iwp, approve=False)
    done = rig.raise_one(iwp)
    rig.state(done, "Done")
    rig.fulfilled(done, "4")
    rig.po("9001", "2026-11-21")  # after the planned start
    contract(rig, iwp, False)
    got = rig.answer(iwp)
    assert (
        got.state == "blocked"
        and got.detail == f"{met(1, 3)}; 1 {SHORT}; 1 {WAITING}; quantity short 8"
    )
    assert (got.count_ok, got.count_total) == (1, 3)
    assert refs(got) == [short, waiting]


def test_without_a_planned_start_po_lines_do_not_count(rig: Rig, iwp: str) -> None:
    rid = rig.raise_one(iwp)
    rig.po("9001", "2026-11-03")
    rig.po("9002", None)
    got = rig.answer(iwp, start=None)
    assert got.state == "blocked" and refs(got) == [rid]


def test_a_reservation_of_the_own_work_package_covers(rig: Rig, iwp: str) -> None:
    rig.raise_one(iwp)
    rig.reserve(rig.lot("4"), "4", iwp)
    assert rig.answer(iwp).state == "pending"


def test_a_reservation_of_another_work_package_does_not_cover(rig: Rig, iwp: str) -> None:
    rig.raise_one(iwp)
    rig.reserve(rig.lot("4"), "4", rig.world.record(IWP, "IWP-2"))
    assert rig.answer(iwp).state == "blocked"


def test_resolve_via_holds_at_most_fifty(
    rig: Rig, iwp: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tl_mod_requisitions.readiness.MAX_RESOLVE_VIA", 2)
    ids = [rig.raise_one(iwp) for _ in range(3)]
    rig.po("9001", "2026-11-03")
    got = rig.answer(iwp)
    assert refs(got) == ids[:2] and got.count_total == 3


def test_the_statements_do_not_grow_with_the_requisitions(rig: Rig, iwp: str) -> None:
    rig.lot("1")
    rig.po("9001", "2026-11-03")

    def statements() -> int:
        seen: list[str] = []

        def watch(_c: Any, _cur: Any, statement: str, *_rest: Any) -> None:
            seen.append(statement)

        with rig.engine.connect() as conn:
            event.listen(conn, "before_cursor_execute", watch)
            try:
                assert rig.check.evaluate(conn, rig.facts(iwp), TODAY).state != "unknown"
            finally:
                event.remove(conn, "before_cursor_execute", watch)
        return len(seen)

    rig.raise_one(iwp)
    one = statements()
    for _ in range(4):
        rig.raise_one(iwp)
    assert statements() == one


def test_a_read_that_fails_is_unknown_with_fixed_text(tmp_path: Path) -> None:
    empty = make_engine(as_target(str(tmp_path / "empty.db")))
    try:
        facts = IwpFacts(record_id="01JX", scope=SCOPE, key="IWP-1", status="Issued")
        with empty.connect() as conn:
            got = requisitions_fulfilled().evaluate(conn, facts, TODAY)
    finally:
        empty.dispose()
    assert (got.state, got.detail, got.resolve_via) == ("unknown", UNKNOWN, [])


# --- what a stored result can tell --------------------------------------------------------------


@contextmanager
def restricted(
    db: DbTarget, monkeypatch: pytest.MonkeyPatch, types: set[str], *hidden: str
) -> Iterator[None]:
    """A test-only class source (as the awp walks do): every record of ``types`` is internal, the
    ``hidden`` ones restricted. The check is then run under the system view, as the job does."""
    names = ", ".join(f"'{t}'" for t in sorted(types))
    with open_uow(db) as uow:
        conn = uow.conn()
        conn.execute(text("CREATE TABLE req_class (id TEXT PRIMARY KEY, cls TEXT)"))
        conn.execute(
            text(
                "INSERT INTO req_class SELECT id, 'internal' FROM cur_core_record "
                f"WHERE type IN ({names})"
            )
        )
        for record_id in hidden:
            conn.execute(
                text("UPDATE req_class SET cls = 'restricted' WHERE id = :i"), {"i": record_id}
            )
    real = core_modules.confidential_sources
    source = ConfidentialSource(
        record_types=frozenset(types), table="req_class", id_column="id", class_column="cls"
    )
    monkeypatch.setattr(cf, "confidential_sources", lambda: [*real(), source])
    with cf.system_view():
        yield


def test_a_restricted_po_line_does_not_cover_and_is_not_named(
    rig: Rig, iwp: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    rid = rig.raise_one(iwp)
    secret = rig.po("9001", "2026-11-03")
    with restricted(rig.world.db, monkeypatch, {"materials.POLineRef"}, secret):
        got = rig.answer(iwp)
        assert got.state == "blocked" and refs(got) == [rid]


def test_a_restricted_lot_does_not_cover(
    rig: Rig, iwp: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig.raise_one(iwp)
    secret = rig.lot("4")
    with restricted(rig.world.db, monkeypatch, {"materials.StockLot"}, secret):
        assert rig.answer(iwp).state == "blocked"


def test_the_requisition_of_a_restricted_iwp_still_holds_it(
    rig: Rig, iwp: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    rid = rig.raise_one(iwp)
    with restricted(rig.world.db, monkeypatch, {IWP}, iwp):
        got = rig.answer(iwp)
        assert (got.state, got.detail) == ("blocked", f"{met(0, 1)}; 1 {SHORT}; quantity short 4")
        assert refs(got) == [rid]


def test_an_own_reservation_covers_on_a_restricted_iwp(
    rig: Rig, iwp: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig.raise_one(iwp)
    rig.reserve(rig.lot("4"), "4", iwp)
    with restricted(rig.world.db, monkeypatch, {IWP}, iwp):
        assert rig.answer(iwp).state == "pending"


def test_a_hidden_requisition_of_a_visible_iwp_changes_nothing(rig: Rig, iwp: str) -> None:
    """With no stored subject row a requisition is hidden from every reader."""
    rig.raise_one(iwp)
    before = rig.answer(iwp)
    hidden = rig.raise_one(iwp)
    rig.sql("DELETE FROM cur_core_subject WHERE id = :i", i=hidden)
    with cf.system_view():
        assert rig.answer(iwp) == before


def test_what_is_stored_for_a_restricted_iwp_is_hidden_from_the_lowest_viewer(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    awp = AwpWorld(rig.world.db)
    iwp = awp.iwp(planned_start=START.isoformat(), planned_finish="2026-11-27")
    rig.raise_one(iwp)
    key = str(rig.world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=iwp))
    checks = {c.name: c for c in (ConstraintsCleared(), rig.check)}
    with restricted(rig.world.db, monkeypatch, {IWP}, iwp):
        with open_uow(rig.world.db) as uow:
            rd.evaluate_now(uow, iwp, TODAY, checks)
    constraint = str(
        rig.world.scalar("SELECT id FROM cur_core_constraint WHERE subject_id = :i", i=iwp)
    )
    with open_uow(rig.world.db, readonly=True) as uow:
        conn = uow.conn()
        assert views.visible_readiness(conn, SCOPE, key, cf.LOWEST) is None
        assert cf.is_hidden(conn, constraint, cf.LOWEST)
        assert list_constraints(conn, SCOPE) == []


# --- the hooks row (on both databases) -----------------------------------------------------------


def test_a_material_requisition_event_queues_its_iwp_and_no_cwp(rig: Rig, iwp: str) -> None:
    served = rig.raise_one(iwp)
    of_a_cwp = rig.raise_one(rig.world.record("awp.CWP", "CWP-1"))
    checks = {rig.check.name: rig.check}

    def on(rid: str) -> int:
        with open_uow(rig.world.db) as uow:
            return hooks.on_event(uow, fake_event(MATERIAL, rid), checks)

    assert on(of_a_cwp) == 0
    assert on(served) == 1
    jobs = rig.world.rows("SELECT job_id FROM job_queue WHERE kind = 'awp.readiness'")
    assert [j["job_id"] for j in jobs] == [f"ready:{iwp}"]


# --- the engine ----------------------------------------------------------------------------------


def test_the_engine_raises_the_constraint_on_blocked_and_clears_it_on_ok(rig: Rig) -> None:
    awp = AwpWorld(rig.world.db)
    iwp = awp.iwp(planned_start=START.isoformat(), planned_finish="2026-11-27")
    rid = rig.raise_one(iwp)
    checks = {c.name: c for c in (ConstraintsCleared(), rig.check)}

    def run() -> Any:
        with open_uow(rig.world.db) as uow:
            return rd.evaluate_now(uow, iwp, TODAY, checks)

    def constraints() -> list[tuple[str, str, str, str]]:
        return [
            (r["category"], r["phase"], r["check_name"], r["status"] or "Open")
            for r in rig.world.rows(
                "SELECT c.category, c.phase, c.check_name, r.status FROM cur_core_constraint c "
                "JOIN cur_core_record r ON r.id = c.id WHERE c.subject_id = :i",
                i=iwp,
            )
        ]

    first = run()
    assert not first.ready
    assert constraints() == [("materials", "ready", "requisitions_fulfilled", "Open")]
    rig.fulfilled(rid, "4")
    run()
    assert constraints() == [("materials", "ready", "requisitions_fulfilled", "Cleared")]


# --- a work order finished without its material (D25), end to end -------------------------------


class Package:
    """An IWP in Constraint check with a material requisition of 4, approved and scheduled."""

    def __init__(self, rig: Rig) -> None:
        self.rig, self.world = rig, rig.world
        self.awp = AwpWorld(self.world.db)
        self.iwp = self.awp.iwp(planned_start=START.isoformat(), planned_finish="2026-11-27")
        rig.sql("UPDATE cur_core_record SET status = 'Constraint check' WHERE id = :i", i=self.iwp)
        self.rid = rig.raise_one(self.iwp)
        self.wid = self.world.work_order_of(self.rid)
        self.run_work(
            "sue", "ScheduleWorkOrder", planned_start=START.isoformat(), planned_finish="2026-11-21"
        )

    def run_work(self, who: str, command: str, **more: Any) -> Any:
        return self.world.call(
            who,
            command,
            work_order=self.wid,
            expected_version=self.world.version(self.wid),
            **more,
        )

    def evaluate(self) -> Any:
        checks = {c.name: c for c in (ConstraintsCleared(), self.rig.check)}
        with open_uow(self.world.db) as uow:
            return rd.evaluate_now(uow, self.iwp, TODAY, checks)

    def holds(self) -> list[tuple[str, str]]:
        return [
            (r["id"], r["status"] or "Open")
            for r in self.world.rows(
                "SELECT c.id, r.status FROM cur_core_constraint c JOIN cur_core_record r "
                "ON r.id = c.id WHERE c.subject_id = :i ORDER BY r.key",
                i=self.iwp,
            )
        ]


def answered(view: Any) -> dict[str, str]:
    return {c.name: c.state for c in view.checks}


@pytest.mark.parametrize("issued", [None, "1"])
def test_a_plain_user_finishing_the_work_does_not_clear_the_hold(
    rig: Rig, issued: str | None
) -> None:
    package = Package(rig)
    package.evaluate()
    ((hold, status),) = package.holds()
    assert status == "Open"
    package.run_work("rob", "StartWorkOrder")
    # issued while the work runs: before the start a shortage would hold the start (ADR-0060 d5)
    if issued is not None:
        rig.lot(issued)
        rig.world.call(
            "uma",
            "FulfilRequisition",
            requisition=package.rid,
            expected_version=rig.world.version(package.rid),
        )
    completed = package.run_work("rob", "CompleteWorkOrder")
    assert rig.world.state(package.rid) == "Done"

    # the requisition's own transition queues the IWP; the work order's events are not watched
    checks = {rig.check.name: rig.check}
    with open_uow(rig.world.db) as uow:
        queued = sum(hooks.on_event(uow, e, checks) for e in completed.events)
    assert queued == 1

    view = package.evaluate()
    assert not view.ready
    assert answered(view)["requisitions_fulfilled"] == "blocked"
    assert (hold, "Open") in package.holds()
    assert rig.world.state(package.iwp) == "Constraint check"


def test_a_waived_hold_is_not_raised_again_for_the_same_facts(rig: Rig) -> None:
    package = Package(rig)
    package.run_work("rob", "StartWorkOrder")
    package.run_work("rob", "CompleteWorkOrder")
    package.evaluate()
    ((hold, _),) = package.holds()
    rig.world.core_call(
        "ada",
        ClearConstraint(
            actor="user:ada",
            source="test",
            scope=SCOPE,
            constraint=hold,
            reason="the material is not needed",
        ),
    )
    package.evaluate()
    view = package.evaluate()  # the same facts again
    assert package.holds() == [(hold, "Cleared")]
    assert answered(view) == {"constraints_cleared": "ok", "requisitions_fulfilled": "blocked"}
    assert view.ready and rig.world.state(package.iwp) == "Ready"
    detail = {c.name: c.detail for c in view.checks}["requisitions_fulfilled"]
    assert detail == f"{met(0, 1)}; 1 {FINISHED}; quantity short 4; waived"


# --- a waiver is for exactly the facts waived (R2) -----------------------------------------------


@pytest.mark.parametrize("change", ["another with the same counts", "one more", "quantity"])
def test_a_waiver_ends_when_the_requisitions_change(rig: Rig, change: str) -> None:
    awp = AwpWorld(rig.world.db)
    iwp = awp.iwp(planned_start=START.isoformat(), planned_finish="2026-11-27")
    rig.sql("UPDATE cur_core_record SET status = 'Constraint check' WHERE id = :i", i=iwp)
    first, second = rig.raise_one(iwp), rig.raise_one(iwp)
    checks = {c.name: c for c in (ConstraintsCleared(), rig.check)}

    def run() -> Any:
        with open_uow(rig.world.db) as uow:
            return rd.evaluate_now(uow, iwp, TODAY, checks)

    def holds() -> list[tuple[str, str]]:
        return [
            (r["id"], r["status"] or "Open")
            for r in rig.world.rows(
                "SELECT c.id, r.status FROM cur_core_constraint c JOIN cur_core_record r "
                "ON r.id = c.id WHERE c.subject_id = :i ORDER BY r.key",
                i=iwp,
            )
        ]

    assert not run().ready
    ((hold, _),) = holds()
    rig.world.core_call(
        "ada",
        ClearConstraint(
            actor="user:ada", source="test", scope=SCOPE, constraint=hold, reason="not needed"
        ),
    )
    assert run().ready and rig.world.state(iwp) == "Ready"

    if change == "quantity":
        rig.sql(
            "UPDATE cur_requisitions_material_requisition SET lines_json = :j WHERE id = :i",
            j=json.dumps([{"item_id": rig.item, "qty": "400", "uom": "EA"}]),
            i=second,
        )
    else:
        if change == "another with the same counts":
            rig.state(first, "Cancelled")
        rig.raise_one(iwp)

    view = run()
    assert not view.ready and rig.world.state(iwp) == "Constraint check"
    assert [status for _, status in holds()] == ["Cleared", "Open"]


def test_a_quantity_moved_between_requisitions_moves_the_facts_alone(rig: Rig, iwp: str) -> None:
    first, second = rig.raise_one(iwp, "4"), rig.raise_one(iwp, "6")
    for rid in (first, second):
        rig.state(rid, "Done")
    contract(rig, iwp, False)
    before = rig.answer(iwp)
    for rid, qty in ((first, "6"), (second, "4")):
        rig.sql(
            "UPDATE cur_requisitions_material_requisition SET lines_json = :j WHERE id = :i",
            j=json.dumps([{"item_id": rig.item, "qty": qty, "uom": "EA"}]),
            i=rid,
        )
    after = rig.answer(iwp)
    assert before.state == "blocked" and before.model_dump() == after.model_dump()
    assert before.facts is not None and before.facts != after.facts


def test_an_earlier_start_moves_the_facts_where_the_verdict_compares_it(rig: Rig, iwp: str) -> None:
    rig.raise_one(iwp)
    before, after = rig.answer(iwp), rig.answer(iwp, date(2026, 11, 10))
    assert before.state == "blocked" and before.model_dump() == after.model_dump()
    assert before.facts != after.facts


def test_a_work_order_finished_short_is_waived_signed_and_issued(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = Package(rig)
    package.run_work("rob", "StartWorkOrder")
    package.run_work("rob", "CompleteWorkOrder")
    package.evaluate()
    ((hold, _),) = package.holds()
    rig.world.core_call(
        "ada",
        ClearConstraint(
            actor="user:ada", source="test", scope=SCOPE, constraint=hold, reason="not needed"
        ),
    )
    assert package.evaluate().ready
    found = {c.name: c for c in (ConstraintsCleared(), rig.check)}
    monkeypatch.setattr(engine, "load_checks", lambda: found)
    package.awp.person("amy", ("admin",))
    with open_uow(rig.world.db, readonly=True) as uow:
        current = signoff.iwp_record_hash(uow.conn(), package.iwp)
    for who in ("ada", "amy"):
        package.awp.call(who, "SignOffIwp", iwp=package.iwp, record_hash=current)
    package.awp.call("ada", "IssueIwp", iwp=package.iwp, record_hash=current, foreman="user:uma")
    assert rig.world.state(package.iwp) == "Issued"
