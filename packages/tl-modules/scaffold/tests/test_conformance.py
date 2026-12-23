"""Scaffold under the conformance suite of the module kit, and the suite's own rules for children
and reference columns, each shown to fail on a broken scaffold."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest
from tl_adapters.db import DbTarget
from tl_core import confidentiality as cf
from tl_core.kit import reads
from tl_core.modules import ModuleSpec
from tl_mod_scaffold._kit import KIT
from tl_mod_scaffold.module import spec
from tl_schema.kit.ir import ChildIR, ColumnIR
from tl_testkit.kit.conformance import KitCase, check, kit_tests
from tl_testkit.kit.world import WORKER, KitWorld

REQUEST = {
    "kind": "scaffold",
    "subject": "Scaffold at unit 4",
    "purpose": "Access to the valve",
    "elevation": "+12.0",
    "gridline": "C-4",
    "load_class": "Light",
    "duration_days": 14,
}


def approved_request(world: KitWorld) -> str:
    subject = world.record("awp.IWP")
    made = world.call(
        "RaiseRequisition", who=WORKER, requisition=REQUEST, for_record_id=subject
    ).stream_id
    world.call("ApproveRequisition", requisition=made, expected_version=world.version(made))
    return made


def make(world: KitWorld) -> str:
    request = approved_request(world)
    return world.call("RegisterScaffold", request_id=request, title="Scaffold A").stream_id


ERECTED = ("DesignScaffold", "ErectScaffold")
TAGGED = (*ERECTED, "TagScaffoldGreen")
CASE = KitCase(
    spec=spec,
    make=make,
    answers={
        "RegisterScaffold": {"request_id": approved_request, "title": "Scaffold A"},
        "DesignScaffold": {"note": "SD-12"},
        "ErectScaffold": {},
        "InspectScaffold": {"result": "conditional", "note": "One board short"},
        "TagScaffoldGreen": {},
        "ReleaseScaffold": {},
        "ModifyScaffold": {"reason": "A higher lift"},
        "DismantleScaffold": {"reason": "Work done"},
        "RemoveScaffold": {"reason": "Not needed"},
    },
    paths={
        "Requested": (),
        "Designed": ("DesignScaffold",),
        "Erecting": ERECTED,
        "Inspected": TAGGED,
        "In Use": (*TAGGED, "ReleaseScaffold"),
        "Modify": (*TAGGED, "ModifyScaffold"),
        "Dismantle": (*TAGGED, "DismantleScaffold"),
        "Removed": ("RemoveScaffold",),
    },
    unreached={"Scaffold.InspectionDue": "the inspections-due job appends it"},
)

TestConformance = kit_tests(CASE)


def broken_child(**changes: Any) -> KitCase:
    """``CASE`` on a scaffold whose list of inspections is declared as ``changes``."""
    scaffold = KIT.record("Scaffold")
    child: ChildIR = replace(scaffold.children[0], **changes)
    broken = replace(scaffold, children=(child,))
    kit = replace(KIT, records=tuple(broken if r == scaffold else r for r in KIT.records))

    def broken_spec() -> ModuleSpec:
        return replace(spec(), kit=kit)

    return replace(CASE, spec=broken_spec)


def fails(case: KitCase, db: DbTarget, says: str) -> None:
    with pytest.raises(AssertionError) as caught:
        check(case, "hidden_left_out", db)
    message = str(caught.value)
    assert message.startswith("rule hidden_left_out: ") and says in message, message


def test_hidden_left_out_a_child_that_skips_the_viewer_filter(
    new_db: Callable[[], DbTarget],
) -> None:
    child = KIT.record("Scaffold").children[0]
    columns = tuple(c for c in child.columns if c.source != "envelope")
    case = broken_child(record="", columns=columns, order=("inspected_on",))
    fails(case, new_db(), "still shows a hidden row of the child inspections")


def test_hidden_left_out_a_child_no_row_is_made_for(new_db: Callable[[], DbTarget]) -> None:
    fails(broken_child(parent_column="note"), new_db(), "no row of the child inspections")


def test_hidden_left_out_a_reference_column_nothing_fills(
    new_db: Callable[[], DbTarget],
) -> None:
    def bare(world: KitWorld) -> str:
        made = world.call("RaiseRequisition", who=WORKER, requisition=REQUEST).stream_id
        world.call("ApproveRequisition", requisition=made, expected_version=world.version(made))
        return world.call("RegisterScaffold", request_id=made, title="Bare").stream_id

    fails(replace(CASE, make=bare), new_db(), "fill the column for_key of no scaffold")


def test_hidden_left_out_a_reference_column_that_skips_the_viewer_filter(
    new_db: Callable[[], DbTarget], monkeypatch: pytest.MonkeyPatch
) -> None:
    look_up = reads._look_up  # pyright: ignore[reportPrivateUsage]

    def unfiltered(conn: Any, sets: Any, viewer: cf.Viewer, scope: str) -> None:
        with cf.system_view():
            look_up(conn, sets, cf.current_viewer(), scope)

    monkeypatch.setattr(reads, "_look_up", unfiltered)
    fails(CASE, new_db(), "names a record the reader may not read")


def test_hidden_left_out_an_exemption_for_a_column_that_is_filled(
    new_db: Callable[[], DbTarget],
) -> None:
    case = replace(CASE, exempt={"Scaffold.for_key": "it is never filled"})
    fails(case, new_db(), "exempt names Scaffold.for_key, which is filled")


def noted_child() -> KitCase:
    """A list of inspections with a reference column: the record its ``note`` names."""
    child = KIT.record("Scaffold").children[0]
    column = ColumnIR("noted", "Noted", "ref_key", "note")
    return broken_child(columns=(*child.columns, column))


def test_hidden_left_out_a_child_reference_column_nothing_fills(
    new_db: Callable[[], DbTarget],
) -> None:
    fails(noted_child(), new_db(), "fill the column noted of no row of the child inspections")
    blank = replace(noted_child(), exempt={"Scaffold.inspections.noted": " "})
    fails(blank, new_db(), "name Scaffold.inspections.noted in KitCase.exempt with why")


def test_hidden_left_out_a_child_reference_column_that_skips_the_viewer_filter(
    new_db: Callable[[], DbTarget], monkeypatch: pytest.MonkeyPatch
) -> None:
    def subject(world: KitWorld) -> str:
        return world.record("awp.IWP")

    case = noted_child()
    case = replace(case, answers={**case.answers, "TagScaffoldGreen": {"note": subject}})
    check(case, "hidden_left_out", new_db())  # filled, and emptied when its record is withheld
    look_up = reads._look_up  # pyright: ignore[reportPrivateUsage]

    def unfiltered(conn: Any, sets: Any, viewer: cf.Viewer, scope: str) -> None:
        with monkeypatch.context() as patch:
            if any(c.name == "noted" for _, columns in sets for c in columns):
                patch.setattr(cf, "hidden_among", lambda *args, **kwargs: set[str]())
            look_up(conn, sets, viewer, scope)

    monkeypatch.setattr(reads, "_look_up", unfiltered)
    fails(case, new_db(), "column noted of the child inspections names a record")
