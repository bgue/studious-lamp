"""The scaffold register as the conformance suite of the module kit takes it (``CASE``), shared
by the module's own suite and the kit's tests of the suite."""

from __future__ import annotations

from tl_mod_scaffold.module import spec

from tl_testkit.kit.conformance import KitCase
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
