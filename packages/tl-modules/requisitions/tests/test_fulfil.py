"""``FulfilRequisition``: access words, FIFO picks, refusals, concurrency, events and the
lowest-viewer reads (ADR-0060, P2-REQ1 S3)."""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import open_uow, rebuild_projections
from tl_api.tokens import add_token
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_core.services.errors import RecordNotFoundError, ServiceError
from tl_core.services.links import AddLink, handle_add_link
from tl_core.util import new_ulid
from tl_mod_materials import limits
from tl_mod_requisitions import names
from tl_mod_requisitions.errors import (
    RequisitionRuleError,
    RequisitionStateError,
    StaleVersionError,
)
from tl_mod_requisitions.handlers import fulfil as fulfil_module
from tl_mod_requisitions.module import PROPOSABLE
from tl_testkit.api.harness import Harness
from tl_testkit.requisitions.fulfil_world import CLEARED, FLANGE, Yard, grant, restrict
from tl_testkit.requisitions.req_world import CWP, IWP, SCOPE, World

WORDS = "fulfilling a requisition needs requisitions.fulfil and materials.move"


@pytest.fixture
def yard(world: World, tmp_path: Path) -> Yard:
    return Yard(world, tmp_path / "objects")


def refused(yard: Yard, error: type[Exception], call: Callable[[], Any]) -> str:
    """``call`` is refused with ``error`` and nothing is written; the text."""
    before = yard.events()
    with pytest.raises(error) as caught:
        call()
    assert yard.events() == before
    return str(caught.value)


# --- words ---------------------------------------------------------------------------------------


def test_fulfil_without_move_is_refused_also_for_an_unknown_id(yard: Yard) -> None:
    yard.lot("5")
    rid = yard.approved((FLANGE, "2"))
    yard.world.person("vic", ("user",))
    grant(yard.world, "vic", "materials", "viewer")
    text_known = refused(yard, ForbiddenError, lambda: yard.fulfil(rid, who="vic"))
    unknown = refused(
        yard,
        ForbiddenError,
        lambda: yard.fulfil(rid, who="vic", requisition=new_ulid()),
    )
    assert text_known == unknown == WORDS


def test_move_without_fulfil_is_refused(yard: Yard) -> None:
    yard.lot("5")
    rid = yard.approved((FLANGE, "2"))
    yard.world.person("val", ("user",), grant="viewer")
    refused(yard, ForbiddenError, lambda: yard.fulfil(rid, who="val"))


def test_fulfil_has_no_propose_tool() -> None:
    assert not any("FulfilRequisition" == p.model.__name__ for p in PROPOSABLE)


# --- picks ---------------------------------------------------------------------------------------


def test_first_in_first_out_with_the_line_cost_code(yard: Yard) -> None:
    late, early = yard.lot("10", 9), yard.lot("6", 2)
    code = yard.cost_code()
    rid = yard.approved((FLANGE, "8", code))
    done = yard.fulfil(rid)
    assert yard.picks(rid) == [[(early, "6.000"), (late, "2.000")]]
    assert yard.fulfilled(rid) == ["8.000"]
    assert (yard.on_hand(early), yard.on_hand(late)) == (0, 8)
    moved = yard.world.rows(
        "SELECT cost_code_id, kind, requisition_id FROM cur_materials_movement WHERE kind = 'issue'"
    )
    assert [(m["cost_code_id"], m["requisition_id"]) for m in moved] == [(code, None)] * 2
    payload = yard.payloads(rid)[-1]
    assert payload["short_lines"] == 0 and "at" not in payload
    assert payload["feed_policy"] == "none" and "shortage_qty" not in payload
    assert [p["movement_event_id"] for p in payload["lines"][0]["picks"]] == [
        r["event_id"]
        for r in yard.world.rows(
            "SELECT event_id FROM events WHERE event_type = 'StockLot.Moved' AND "
            "payload LIKE '%\"issue\"%' ORDER BY seq"
        )
    ]
    assert done.version == yard.world.version(rid)


def test_partial_and_two_lines_of_one_item_claim_no_stock_twice(yard: Yard) -> None:
    lot = yard.lot("8")
    rid = yard.approved((FLANGE, "5"), (FLANGE, "7"))
    yard.fulfil(rid)
    assert yard.picks(rid) == [[(lot, "5.000")], [(lot, "3.000")]]
    assert yard.payloads(rid)[-1]["lines"][1]["short_qty"] == "4.000"
    later = yard.lot("10", 12)
    yard.fulfil(rid)
    assert yard.picks(rid) == [[(later, "4.000")]]
    assert yard.payloads(rid)[-1]["lines"][0]["line"] == 2
    assert yard.fulfilled(rid) == ["5.000", "7.000"]


def test_named_lines_and_quantities(yard: Yard) -> None:
    lot = yard.lot("20")
    rid = yard.approved((FLANGE, "5"), (FLANGE, "7"))
    yard.fulfil(rid, (2, "1.5"), (1, None))
    assert yard.picks(rid) == [[(lot, "5.000")], [(lot, "1.500")]]
    yard.fulfil(rid, (1, None), (2, "2"))  # line 1 has nothing left and no quantity: skipped
    assert [e["line"] for e in yard.payloads(rid)[-1]["lines"]] == [2]
    assert yard.fulfilled(rid) == ["5.000", "3.500"]


def test_own_reservation_first_and_another_work_packages_never(yard: Yard) -> None:
    mine = yard.world.record(IWP, "IWP-1")
    other = yard.world.record(IWP, "IWP-2")
    early, late = yard.lot("4", 2), yard.lot("4", 9)
    own_line, their_line = yard.mto("4", wp=mine), yard.mto("4", wp=other, n=2)
    yard.reserve(late, "3", own_line)
    yard.reserve(early, "4", their_line)
    rid = yard.approved((FLANGE, "8"), for_record_id=mine)
    yard.fulfil(rid)
    picks = yard.payloads(rid)[-1]["lines"][0]["picks"]
    assert [(p["lot_id"], p["qty"], p.get("mto_line_id")) for p in picks] == [
        (late, "3.000", own_line),
        (late, "1.000", None),
    ]
    assert yard.on_hand(early) == 4


def test_the_requisitions_location_limits_the_pick(yard: Yard) -> None:
    yard.lot("4", 2, location="LA")
    b = yard.lot("4", 9, location="LB")
    rid = yard.approved((FLANGE, "6"), from_location=yard.mat.id_of("LB"))
    yard.fulfil(rid)
    assert yard.picks(rid) == [[(b, "4.000")]]


def test_a_call_that_issues_nothing_still_writes_and_moves_the_version(yard: Yard) -> None:
    rid = yard.approved((FLANGE, "3"))
    version = yard.world.version(rid)
    yard.fulfil(rid)
    assert yard.world.version(rid) == version + 1
    entry = yard.payloads(rid)[-1]["lines"][0]
    assert (entry["issued_qty"], entry["short_qty"], entry["picks"]) == ("0.000", "3.000", [])
    assert yard.world.scalar("SELECT COUNT(*) FROM cur_materials_movement") == 0
    with pytest.raises(StaleVersionError):
        yard.fulfil(rid, expected_version=version)


# --- refusals -------------------------------------------------------------------------------------


def test_refusals_of_the_requisition(yard: Yard) -> None:
    yard.lot("20")
    labour = yard.world.raise_labor()
    assert refused(yard, RequisitionRuleError, lambda: yard.fulfil(labour)) == (
        "only a material requisition takes fulfilment"
    )
    requested = yard.raised((FLANGE, "2"))
    assert refused(yard, RequisitionStateError, lambda: yard.fulfil(requested)) == (
        "a requisition that is Requested takes no fulfilment"
    )
    rid = yard.approve(requested)
    refused(
        yard,
        StaleVersionError,
        lambda: yard.fulfil(rid, expected_version=yard.world.version(rid) - 1),
    )
    soon = datetime.now(UTC) + timedelta(hours=1)
    assert refused(yard, RequisitionRuleError, lambda: yard.fulfil(rid, at=soon)) == (
        "the time is in the future"
    )
    yard.fulfil(rid, at=datetime(2026, 11, 2, 8, tzinfo=UTC))
    assert yard.payloads(rid)[-1]["at"].startswith("2026-11-02T08:00:00")
    assert refused(yard, RequisitionRuleError, lambda: yard.fulfil(rid)) == (
        "nothing is left to fulfil"
    )
    assert refused(yard, RequisitionRuleError, lambda: yard.fulfil(rid, (1, None))) == (
        "nothing is left to fulfil"
    )


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        ([(3, None)], "line 3: there is no such line"),
        ([(1, None), (1, "1")], "line 1: the line is named twice"),
        ([(1, "0")], "line 1: the quantity must be above zero, with at most 3 decimals"),
        ([(1, "1.0001")], "line 1: the quantity must be above zero, with at most 3 decimals"),
        ([(1, "2.001")], "line 1: the quantity is more than is left on the line"),
    ],
)
def test_refusals_of_a_line(yard: Yard, lines: list[tuple[int, str | None]], message: str) -> None:
    yard.lot("20")
    rid = yard.approved((FLANGE, "2"), (FLANGE, "2"))
    assert refused(yard, RequisitionRuleError, lambda: yard.fulfil(rid, *lines)) == message


def test_a_consumable_needs_a_cost_code_and_the_link_supplies_one(yard: Yard) -> None:
    yard.item("GLV", consumable=True)
    lot = yard.lot("10", code="GLV")
    bare = yard.approved((FLANGE, "1"), ("GLV", "2"))
    assert refused(yard, RequisitionRuleError, lambda: yard.fulfil(bare)) == (
        "line 2: a consumable is issued against a cost code"
    )
    assert yard.on_hand(lot) == 10
    code = yard.cost_code()
    linked = yard.approved(("GLV", "2"), cost_code_id=code)
    yard.fulfil(linked)
    found = yard.world.rows("SELECT cost_code_id FROM cur_materials_movement WHERE kind='issue'")
    assert [f["cost_code_id"] for f in found] == [code]


def test_a_company_hidden_or_unknown_cost_code_answers_alike(
    yard: Yard, monkeypatch: pytest.MonkeyPatch
) -> None:
    yard.lot("10")
    company = yard.cost_code("9000", scope="company")
    secret = yard.cost_code("4211")
    ids = [yard.approved((FLANGE, "1", c)) for c in (company, secret)]
    unknown = yard.approved((FLANGE, "1"))
    yard.set_line(unknown, 1, cost_code_id=new_ulid())
    restrict(yard.world, monkeypatch, ["cost.CostCode"], secret)
    texts = {
        refused(yard, RequisitionRuleError, lambda rid=rid: yard.fulfil(rid))
        for rid in (*ids, unknown)
    }
    assert texts == {"line 1: the cost code is not a cost code of this project"}


def test_a_hidden_cost_code_link_is_no_link(yard: Yard, monkeypatch: pytest.MonkeyPatch) -> None:
    yard.item("GLV", consumable=True)
    yard.lot("10", code="GLV")
    code = yard.cost_code()
    rid = yard.approved(("GLV", "2"), cost_code_id=code)
    restrict(yard.world, monkeypatch, ["cost.CostCode"], code)
    assert refused(yard, RequisitionRuleError, lambda: yard.fulfil(rid)) == (
        "line 1: a consumable is issued against a cost code"
    )


def test_the_oldest_cost_code_link_is_the_one_issued_against(yard: Yard) -> None:
    yard.item("GLV", consumable=True)
    yard.lot("10", code="GLV")
    first, second = yard.cost_code("4210"), yard.cost_code("4220")
    rid = yard.raised(("GLV", "2"), cost_code_id=first)
    with open_uow(yard.world.db) as uow:
        handle_add_link(
            uow,
            AddLink(
                actor="user:uma",
                source="test",
                scope=SCOPE,
                from_id=rid,
                to_id=second,
                relation="references",
            ),
        )
    yard.fulfil(yard.approve(rid))
    found = yard.world.rows("SELECT cost_code_id FROM cur_materials_movement WHERE kind='issue'")
    assert [f["cost_code_id"] for f in found] == [first]


def test_short_lines_counts_every_line_not_only_the_calls(yard: Yard) -> None:
    yard.lot("10")
    rid = yard.approved((FLANGE, "2"), (FLANGE, "3"))
    yard.fulfil(rid, (1, None))
    payload = yard.payloads(rid)[-1]
    assert [e["line"] for e in payload["lines"]] == [1]
    assert payload["short_lines"] == 1


def test_a_cost_code_hidden_from_the_actor_is_refused_when_they_act(
    yard: Yard, monkeypatch: pytest.MonkeyPatch
) -> None:
    yard.lot("10")
    secret = yard.cost_code("4211")
    rid = yard.approved((FLANGE, "1", secret))
    restrict(yard.world, monkeypatch, ["cost.CostCode"], secret)
    said = refused(yard, RequisitionRuleError, lambda: yard.raised((FLANGE, "1", secret)))
    assert said == refused(
        yard, RequisitionRuleError, lambda: yard.raised((FLANGE, "1", new_ulid()))
    )
    assert refused(yard, RequisitionRuleError, lambda: yard.fulfil(rid)) == (
        "line 1: the cost code is not a cost code of this project"
    )
    with cf.use_viewer(CLEARED):  # the refusal was the viewer's: a cleared actor issues
        yard.fulfil(rid)
    assert yard.fulfilled(rid) == ["1.000"]


def test_a_hidden_item_and_an_unknown_one_answer_alike(
    yard: Yard, monkeypatch: pytest.MonkeyPatch
) -> None:
    yard.lot("10")
    hidden = yard.approved((FLANGE, "1"))
    unknown = yard.approved((FLANGE, "1"))
    yard.set_line(unknown, 1, item_id=new_ulid())
    restrict(yard.world, monkeypatch, ["materials.ProjectItem"], yard.item())
    with cf.use_viewer(CLEARED):
        texts = {
            refused(yard, RequisitionRuleError, lambda rid=rid: yard.fulfil(rid))
            for rid in (hidden, unknown)
        }
    assert texts == {"line 1: the item is not one of this project's"}


def test_more_issues_than_one_batch_takes(yard: Yard, monkeypatch: pytest.MonkeyPatch) -> None:
    assert names.MAX_ISSUES == limits.MAX_MOVEMENTS == 200
    for day in (2, 3, 4):
        yard.lot("1", day)
    rid = yard.approved((FLANGE, "3"))
    monkeypatch.setattr(fulfil_module, "MAX_ISSUES", 2)
    assert refused(yard, RequisitionRuleError, lambda: yard.fulfil(rid)) == (
        "more than 200 issues are needed; name fewer lines or a smaller quantity"
    )
    yard.fulfil(rid, (1, "2"))  # exactly the bound
    assert yard.fulfilled(rid) == ["2.000"]


def test_cancel_after_an_issue_is_refused(yard: Yard) -> None:
    yard.lot("1")
    rid = yard.approved((FLANGE, "3"))
    yard.fulfil(rid)

    def cancel() -> Any:
        return yard.world.call(
            "uma",
            "CancelRequisition",
            requisition=rid,
            expected_version=yard.world.version(rid),
            reason="No",
        )

    assert refused(yard, RequisitionStateError, cancel) == (
        "a requisition with issued stock cannot be cancelled; complete it"
    )


# --- hidden subject -------------------------------------------------------------------------------


@pytest.mark.parametrize("subject_type", [IWP, CWP])
def test_a_requisition_of_a_restricted_work_package_is_as_unknown(
    yard: Yard, monkeypatch: pytest.MonkeyPatch, subject_type: str
) -> None:
    yard.lot("10")
    subject = yard.world.record(subject_type, "WP-1")
    rid = yard.approved((FLANGE, "1"), for_record_id=subject)
    wid = yard.schedule(rid)
    restrict(yard.world, monkeypatch, [subject_type], subject)
    for record, unknown, call in (
        (rid, new_ulid(), lambda i: yard.fulfil(rid, requisition=i)),
        (
            wid,
            new_ulid(),
            lambda i: yard.world.call("sue", "StartWorkOrder", work_order=i, expected_version=1),
        ),
    ):
        mine = refused(yard, RecordNotFoundError, lambda c=call, r=record: c(r))
        other = refused(yard, RecordNotFoundError, lambda c=call, u=unknown: c(u))
        assert mine.replace(record, "X") == other.replace(unknown, "X") == "no record 'X'"


# --- materials are read as the lowest viewer -----------------------------------------------------


@pytest.mark.parametrize("what", ["lot", "location", "line"])
def test_stock_a_reader_could_not_see_is_not_there(
    yard: Yard, monkeypatch: pytest.MonkeyPatch, what: str
) -> None:
    wp = yard.world.record(IWP, "IWP-1")
    a = yard.lot("5", 2, location="LA")
    b = yard.lot("5", 9, location="LB")
    line = yard.mto("5", wp=wp)
    yard.reserve(b, "5", line, location="LB")
    rid = yard.approved((FLANGE, "10"), for_record_id=wp)
    types, hidden, expected = {
        "lot": (["materials.StockLot"], a, [(b, "5.000")]),
        "location": (["materials.InventoryLocation"], yard.mat.id_of("LA"), [(b, "5.000")]),
        "line": (["materials.MTOLine"], line, [(a, "5.000")]),
    }[what]
    restrict(yard.world, monkeypatch, types, hidden)
    with cf.use_viewer(CLEARED):
        yard.fulfil(rid)
    assert yard.picks(rid) == [expected]


# --- concurrency, replay, rebuild ----------------------------------------------------------------


def _both(calls: list[Callable[[], Any]]) -> list[Any]:
    gate = threading.Barrier(len(calls))
    out: list[Any] = [None] * len(calls)

    def run(i: int) -> None:
        gate.wait()
        try:
            out[i] = calls[i]()
        except ServiceError as error:
            out[i] = error

    threads = [threading.Thread(target=run, args=(i,)) for i in range(len(calls))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return out


def test_two_requisitions_on_one_lot_never_issue_more_than_there_is(yard: Yard) -> None:
    lot = yard.lot("5")
    ids = [yard.approved((FLANGE, "4")) for _ in range(2)]
    versions = [yard.world.version(r) for r in ids]
    done = _both(
        [
            lambda r=r, v=v: yard.fulfil(r, expected_version=v)
            for r, v in zip(ids, versions, strict=True)
        ]
    )
    assert not [d for d in done if isinstance(d, Exception)], done
    assert sorted(yard.fulfilled(r)[0] for r in ids) == ["1.000", "4.000"]
    assert yard.on_hand(lot) == 0


def test_one_requisition_twice_at_one_version(yard: Yard) -> None:
    lot = yard.lot("20")
    rid = yard.approved((FLANGE, "8"))
    version = yard.world.version(rid)
    call = lambda: yard.fulfil(rid, (1, "4"), expected_version=version)  # noqa: E731
    done = _both([call, call])
    assert [isinstance(d, StaleVersionError) for d in done].count(True) == 1, done
    assert yard.fulfilled(rid) == ["4.000"] and yard.on_hand(lot) == 16


def test_the_api_replays_a_fulfilment_once(yard: Yard, tmp_path: Path) -> None:
    lot = yard.lot("20")
    rid = yard.approved((FLANGE, "3"))
    body = {"scope": SCOPE, "requisition": rid, "expected_version": yard.world.version(rid)}
    harness = Harness.build(tmp_path / "api", target=yard.world.db)
    try:
        harness.tokens["user:uma"] = add_token(harness.settings.tokens_path, "user:uma")
        client = harness.client_for("user:uma")
        first, second = [
            client.post(
                "/commands/FulfilRequisition", json=body, headers={"Idempotency-Key": "k-1"}
            )
            for _ in range(2)
        ]
    finally:
        harness.close()
    assert first.status_code == 200, first.text
    assert second.json() == first.json()
    assert yard.on_hand(lot) == 17 and yard.fulfilled(rid) == ["3.000"]


def test_no_feed_card_no_money_and_a_rebuild_agrees(yard: Yard) -> None:
    yard.lot("2")
    rid = yard.approved((FLANGE, "5"))
    yard.fulfil(rid)
    own = yard.world.rows(
        "SELECT event_id, seq FROM events WHERE event_type = 'Requisition.Fulfilled'"
    )[0]
    assert (
        yard.world.rows(
            "SELECT item_id FROM cur_feed_items WHERE item_id = :c OR seq = :s",
            c=f"card:{own['event_id']}",
            s=own["seq"],
        )
        == []
    )

    def keys(value: Any) -> set[str]:
        if isinstance(value, dict):
            return set(value) | {k for v in value.values() for k in keys(v)}
        if isinstance(value, list):
            return {k for v in value for k in keys(v)}
        return set()

    found = keys(yard.payloads(rid))
    assert not [k for k in found if any(w in k for w in ("price", "value", "currency", "cost"))]
    assert "requisition_id" not in found
    assert (
        yard.world.rows("SELECT 1 FROM cur_materials_movement WHERE requisition_id IS NOT NULL")
        == []
    )

    def state() -> list[Any]:
        return [
            yard.world.requisition(rid),
            yard.world.rows("SELECT * FROM cur_materials_stock ORDER BY lot_id, location_id"),
            yard.constraints(rid),
        ]

    before = state()
    rebuild_projections(yard.world.db)
    assert state() == before
