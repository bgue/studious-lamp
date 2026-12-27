"""The requisitions module spec: record types, projectors, commands (P2-I4A S1, S2; P2-REQ1 S3)."""

from __future__ import annotations

from tl_mod_requisitions.module import REQUISITIONS_COMMANDS, projectors, spec
from tl_mod_requisitions.names import RECORD_TYPES, TABLES


def test_spec_registers_five_record_types_and_two_projectors() -> None:
    found = spec()
    assert found.name == "requisitions"
    assert found.record_types == RECORD_TYPES and len(RECORD_TYPES) == 5
    assert [p.name for p in projectors()] == ["requisitions_requisition", "requisitions_work_order"]


def test_the_commands_and_one_table_per_type() -> None:
    assert [c.model.__name__ for c in REQUISITIONS_COMMANDS] == [
        "RaiseRequisition",
        "EditRequisition",
        "ApproveRequisition",
        "RejectRequisition",
        "CancelRequisition",
        "ScheduleWorkOrder",
        "AssignWorkOrder",
        "StartWorkOrder",
        "CompleteWorkOrder",
        "CloseWorkOrder",
        "FulfilRequisition",
    ]
    assert set(TABLES) == RECORD_TYPES
    assert all(t.startswith("cur_requisitions_") for t in TABLES.values())
