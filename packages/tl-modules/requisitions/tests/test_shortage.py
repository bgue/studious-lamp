"""The shortage of a material requisition as a constraint on it (ADR-0060 d5, P2-REQ1 S3)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.constraints.commands import ClearConstraint
from tl_core.constraints.queries import count_constraints, list_constraints
from tl_core.services.errors import ServiceError
from tl_testkit.requisitions.fulfil_world import CLEARED, FLANGE, Yard, restrict
from tl_testkit.requisitions.req_world import IWP, SCOPE, World


@pytest.fixture
def yard(world: World, tmp_path: Path) -> Yard:
    return Yard(world, tmp_path / "objects")


def only(yard: Yard, rid: str) -> dict[str, Any]:
    found = yard.open_constraints(rid)
    assert len(found) == 1, found
    return found[0]


def test_a_short_line_holds_the_start_and_names_what_to_buy(yard: Yard) -> None:
    yard.lot("4")
    rid = yard.approved((FLANGE, "8"), need_by="2026-11-20")
    wid = yard.schedule(rid)
    yard.fulfil(rid)
    held = only(yard, rid)
    assert (held["phase"], held["severity"], held["category"], held["source"]) == (
        "start",
        "blocking",
        "materials",
        "check",
    )
    assert held["check_name"] == "requisition_shortage" and held["due_at"] == "2026-11-20"
    assert held["description_text"] == "requisition is short on 1 lines"
    assert (held["target_id"], held["target_ref_type"], held["target_ref_text"]) == (
        None,
        "purchase_order",
        "buy FLG-6-150 4 EA",
    )
    with pytest.raises(ServiceError) as caught:
        yard.start(wid)
    assert held["key"] in str(caught.value)


def test_the_same_lines_keep_it_and_another_set_replaces_it(yard: Yard) -> None:
    rid = yard.approved((FLANGE, "3"), (FLANGE, "4"))
    yard.fulfil(rid)
    first = only(yard, rid)
    yard.lot("1", 2)
    yard.fulfil(rid)  # both still short: quantities do not count
    assert only(yard, rid)["key"] == first["key"]
    assert first["description_text"] == "requisition is short on 2 lines"
    yard.lot("2", 3)
    yard.fulfil(rid)  # line 1 is met
    second = only(yard, rid)
    assert second["key"] != first["key"]
    assert second["description_text"] == "requisition is short on 1 lines"
    assert [c["clear_reason"] for c in yard.constraints(rid) if c["state"] == "Cleared"] == [
        "short lines changed"
    ]


def test_a_po_line_that_covers_by_need_by_is_the_target(yard: Yard) -> None:
    yard.po("1001", "2", "2026-11-10")  # too few
    yard.po("1002", "9", "2026-11-25")  # too late
    enough = yard.po("1003", "4", "2026-11-18")
    rid = yard.approved((FLANGE, "4"), need_by="2026-11-20")
    yard.fulfil(rid)
    held = only(yard, rid)
    assert (held["target_id"], held["target_ref_text"]) == (enough, None)


def test_a_hidden_po_line_is_no_target(yard: Yard, monkeypatch: pytest.MonkeyPatch) -> None:
    line = yard.po("1001", "9", None)
    rid = yard.approved((FLANGE, "4"))
    restrict(yard.world, monkeypatch, ["materials.POLineRef"], line)
    with cf.use_viewer(CLEARED):
        yard.fulfil(rid)
    held = only(yard, rid)
    assert (held["target_id"], held["target_ref_text"]) == (None, "buy FLG-6-150 4 EA")


def test_a_long_item_code_is_cut_and_the_numbers_stay(yard: Yard) -> None:
    code = "A" * 40
    rid = yard.approved((code, "999999999.125"))
    yard.fulfil(rid)
    bought = only(yard, rid)["target_ref_text"]
    assert bought == f"buy {'A' * 39} 999999999.125 EA" and len(bought) == 60


def test_a_full_fulfil_clears_it_and_the_work_starts(yard: Yard) -> None:
    rid = yard.approved((FLANGE, "4"))
    wid = yard.schedule(rid)
    yard.fulfil(rid)
    yard.lot("4")
    yard.fulfil(rid)
    assert yard.open_constraints(rid) == []
    assert [c["clear_reason"] for c in yard.constraints(rid)] == ["fulfilled"]
    yard.start(wid)
    assert yard.open_constraints(rid) == []


def test_a_waiver_holds_for_the_same_lines_and_nothing_is_raised_after_the_start(
    yard: Yard,
) -> None:
    rid = yard.approved((FLANGE, "4"))
    wid = yard.schedule(rid)
    yard.fulfil(rid)
    held = only(yard, rid)
    yard.world.core_call(
        "ada",
        ClearConstraint(
            actor="user:ada", source="test", scope=SCOPE, constraint=held["id"], reason="Waived"
        ),
    )
    yard.lot("1")
    yard.fulfil(rid)  # still short on the same line
    assert yard.open_constraints(rid) == []
    yard.start(wid)
    yard.fulfil(rid)  # In progress: short, and nothing is raised
    assert yard.open_constraints(rid) == []
    assert len(yard.constraints(rid)) == 1


def test_a_short_requisition_completes_and_closes_and_stays_short(yard: Yard) -> None:
    yard.lot("1")
    rid = yard.approved((FLANGE, "4"))
    wid = yard.schedule(rid)
    yard.fulfil(rid)
    yard.world.core_call(
        "ada",
        ClearConstraint(
            actor="user:ada",
            source="test",
            scope=SCOPE,
            constraint=only(yard, rid)["id"],
            reason="Waived",
        ),
    )
    yard.start(wid)
    for name in ("CompleteWorkOrder", "CloseWorkOrder"):
        yard.world.call("sue", name, work_order=wid, expected_version=yard.world.version(wid))
    assert (yard.world.state(rid), yard.world.state(wid)) == ("Closed", "Closed")
    assert yard.fulfilled(rid) == ["1.000"] and yard.open_constraints(rid) == []
    assert [c["clear_reason"] for c in yard.constraints(rid)] == ["Waived"]
    with pytest.raises(ServiceError) as caught:
        yard.fulfil(rid)
    assert str(caught.value) == "a requisition that is Closed takes no fulfilment"


def test_in_progress_raises_nothing(yard: Yard) -> None:
    yard.lot("1")
    rid = yard.approved((FLANGE, "4"))
    yard.start(yard.schedule(rid))
    yard.fulfil(rid)
    assert yard.constraints(rid) == [] and yard.fulfilled(rid) == ["1.000"]


def test_cancel_clears_it(yard: Yard) -> None:
    rid = yard.approved((FLANGE, "4"))
    yard.fulfil(rid)
    yard.world.call(
        "uma",
        "CancelRequisition",
        requisition=rid,
        expected_version=yard.world.version(rid),
        reason="No",
    )
    assert yard.open_constraints(rid) == []
    assert [c["clear_reason"] for c in yard.constraints(rid)] == ["requisition cancelled"]


def test_a_restricted_iwps_shortage_is_absent_for_the_lowest_viewer(
    yard: Yard, monkeypatch: pytest.MonkeyPatch
) -> None:
    iwp = yard.world.record(IWP, "IWP-1")
    rid = yard.approved((FLANGE, "4"), for_record_id=iwp)
    restrict(yard.world, monkeypatch, [IWP], iwp)
    with cf.use_viewer(CLEARED):
        yard.fulfil(rid)
    with open_uow(yard.world.db, readonly=True) as uow:
        conn = uow.conn()
        assert list_constraints(conn, SCOPE) == []
        assert count_constraints(conn, SCOPE) == 0
        assert len(list_constraints(conn, SCOPE, viewer=CLEARED)) == 1
