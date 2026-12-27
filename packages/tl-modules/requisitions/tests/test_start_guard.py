"""The start of a material requisition's work is held by a blocking constraint on the requisition
itself (ADR-0060 decision 5, P2-REQ1 S2); the other requisition kinds stay ungated."""

from __future__ import annotations

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core import modules as core_modules
from tl_core.constraints.commands import ClearConstraint
from tl_core.constraints.errors import PhaseNotGatedError
from tl_core.constraints.queries import count_constraints, list_constraints
from tl_core.modules import ConfidentialSource
from tl_core.services.errors import ServiceError
from tl_core.util import new_ulid
from tl_testkit.requisitions.req_world import IWP, SCOPE, World

CLEARED = cf.Viewer(actor="user:ctl", level=1, account="user:ctl")


def material(world: World, **more: str) -> str:
    """A material requisition raised by ``uma``."""
    body = {
        "kind": "material",
        "subject": "Flanges",
        "from_location_id": world.record("materials.InventoryLocation", "LOC-1"),
        "lines": [
            {"item_id": world.record("materials.ProjectItem", "ITEM-1"), "qty": "4", "uom": "EA"}
        ],
    }
    return str(world.call("uma", "RaiseRequisition", requisition=body, **more).stream_id)


def scheduled_material(world: World, **more: str) -> tuple[str, str]:
    rid = material(world, **more)
    world.call("sue", "ApproveRequisition", requisition=rid, expected_version=world.version(rid))
    wid = world.work_order_of(rid)
    world.call(
        "sue",
        "ScheduleWorkOrder",
        work_order=wid,
        expected_version=world.version(wid),
        planned_start="2026-11-02",
        planned_finish="2026-11-13",
    )
    return rid, wid


def key_of(world: World, record: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


def events(world: World) -> int:
    return int(world.scalar("SELECT COUNT(*) FROM events"))


def test_a_start_constraint_on_the_requisition_refuses_the_start_until_cleared(
    world: World,
) -> None:
    rid, wid = scheduled_material(world)
    constraint = world.block(rid)
    before = (events(world), world.version(rid), world.version(wid))

    with pytest.raises(ServiceError) as caught:
        world.call("sue", "StartWorkOrder", work_order=wid, expected_version=world.version(wid))

    # the work order takes its own move first; the requisition's move refuses, and the unit of work
    # rolls both back
    assert str(caught.value) == (
        f"cannot start {key_of(world, rid)}: no_open_blocking_constraints: "
        f"open blocking constraints for phase start: {key_of(world, constraint)}"
    )
    assert (events(world), world.version(rid), world.version(wid)) == before
    assert (world.state(rid), world.state(wid)) == ("Scheduled", "Scheduled")
    world.core_call(
        "sue",
        ClearConstraint(
            actor="user:sue", source="test", scope=SCOPE, constraint=constraint, reason="Delivered"
        ),
    )
    world.call("sue", "StartWorkOrder", work_order=wid, expected_version=world.version(wid))
    assert (world.state(rid), world.state(wid)) == ("In progress", "In progress")


def test_the_same_raise_on_a_labour_requisition_is_refused_as_not_gated(world: World) -> None:
    rid, _ = world.scheduled()
    before = events(world)
    with pytest.raises(PhaseNotGatedError):
        world.block(rid)
    assert events(world) == before


def test_the_constraint_of_a_restricted_iwp_requisition_is_absent_for_the_lowest_viewer(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    iwp = world.record(IWP, "IWP-1")
    rid, _ = scheduled_material(world, for_record_id=iwp)
    constraint = world.block(rid)
    # No command classes an IWP today: a test-only source does (as the awp walks do).
    with open_uow(world.db) as uow:
        conn = uow.conn()
        conn.execute(text("CREATE TABLE req_iwp_class (id TEXT PRIMARY KEY, cls TEXT)"))
        conn.execute(text("INSERT INTO req_iwp_class VALUES (:i, 'restricted')"), {"i": iwp})
    real = core_modules.confidential_sources
    source = ConfidentialSource(
        record_types=frozenset({IWP}), table="req_iwp_class", id_column="id", class_column="cls"
    )
    monkeypatch.setattr(cf, "confidential_sources", lambda: [*real(), source])

    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        for subject in (None, rid, new_ulid()):
            assert list_constraints(conn, SCOPE, subject_id=subject) == []
            assert count_constraints(conn, SCOPE, subject_id=subject) == 0
        shown = list_constraints(conn, SCOPE, subject_id=rid, viewer=CLEARED)
        assert [c.id for c in shown] == [constraint]
        assert count_constraints(conn, SCOPE, viewer=CLEARED) == 1
