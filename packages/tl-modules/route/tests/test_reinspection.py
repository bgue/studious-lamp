"""A gate step follows the newest reinspection (P2-QUAL G1; PLANCHECK-r2 F1).

The pour traveler of ``RtWorld``: ``client-hold`` is its gate and ``pour`` waits for it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core.auth.errors import ForbiddenError
from tl_core.modules import ConfidentialSource
from tl_core.services.errors import RecordNotFoundError
from tl_mod_assign.testing import RtWorld
from tl_mod_assign.walk_world import MISSING_ID, WalkWorld
from tl_mod_quality.errors import InspectionStateError
from tl_mod_quality.handlers.inspection import MSG_NEWER_NOT_ACCEPTED, MSG_SELF_VERIFY
from tl_mod_route import subject_reads, views
from tl_mod_route.readiness import InspectionLink, current_inspection
from tl_testkit.quality.insp_world import QUESTIONS, answers
from tl_testkit.quality.punch_world import SCOPE

GATE = "client-hold"


def link(found: str, state: str = "Planned", result: str | None = None) -> InspectionLink:
    return InspectionLink(found, state, result)


@pytest.mark.parametrize(
    ("chain", "current"),
    [
        ([], None),
        ([link("1")], "1"),  # none reinspects it
        ([link("1", "Done", "reject"), link("2")], "2"),
        ([link("1", "Done", "reject"), link("2", "Verified", "accept")], "2"),
        ([link("1", "Done", "reject"), link("3"), link("2", "Done", "accept")], "3"),
        ([link("1", "Done", "reject"), link("2"), link("3", "Cancelled")], "2"),
        ([link("1", "Cancelled"), link("2", "Cancelled")], "1"),
        ([link("1", "Verified", "reject"), link("2", "Verified", "accept"), link("3")], "2"),
        (
            [link("1", "Done", "reject"), link("3", "Verified", "accept")]
            + [link("2", "Verified", "accept")],
            "2",
        ),
    ],
)
def test_the_current_inspection(chain: list[InspectionLink], current: str | None) -> None:
    found = current_inspection("1", chain)
    assert (None if found is None else found.id) == current


# --- the acts -----------------------------------------------------------------------------------


def checklist(world: RtWorld) -> str:
    made = world.call("uma", "CreateChecklist", title="Pre-pour hold", questions=QUESTIONS)
    world.call("con", "PublishChecklist", checklist=str(made.stream_id))
    return str(made.stream_id)


def record(
    world: RtWorld, inspection: str, q1: str = "yes", q2: str = "yes", who: str = "rob"
) -> None:
    world.call(
        "uma",
        "ScheduleInspection",
        inspection=inspection,
        checklist=checklist(world),
        scheduled_for="2026-12-01",
        inspector="M. Okafor",
    )
    world.call(who, "RecordInspectionResult", inspection=inspection, answers=answers(q1=q1, q2=q2))


def verify(world: RtWorld, inspection: str, who: str = "con") -> None:
    world.call(who, "VerifyInspection", inspection=inspection)


def reinspect(world: RtWorld, inspection: str) -> str:
    return str(world.call("uma", "ReinspectInspection", inspection=inspection).stream_id)


def key_of(world: RtWorld, record_id: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record_id))


def read(world: RtWorld, fn: Callable[..., Any], *args: Any) -> Any:
    with open_uow(world.db, readonly=True) as uow:
        return fn(uow.conn(), *args)


def shown(world: RtWorld, traveler: str) -> list[tuple[str | None, str | None]]:
    """The gate's state and inspection key, from the list's read and from the detail."""
    row = world.traveler_row(traveler)
    pinned = views.Pinned(
        id=traveler,
        route_package=row["route_package"],
        route_id=row["route_id"],
        route_version=row["route_version"],
        route_hash=row["route_hash"],
        steps=[*read_json(row["steps_json"])],
        gate_inspections=world.traveler_gates(traveler),
        subject_id=row["subject_id"],
        subject_type=row["subject_type"],
    )
    listed = read(world, views.steps_of, [pinned])[traveler]
    detail = read(world, views.traveler_detail, SCOPE, key_of(world, traveler))
    return [
        (s.state, s.inspection_key)
        for steps in (listed, detail.steps)
        for s in steps
        if s.step_key == GATE
    ]


def read_json(value: Any) -> Any:
    import json

    return json.loads(value) if isinstance(value, str) else value


def worked(world: RtWorld, traveler: str) -> bool:
    subject = world.traveler_row(traveler)["subject_id"]
    found = read(world, subject_reads.work_ever_confirmed, subject)
    assert found.complete
    return bool(found.confirmed)


def live_gate(world: RtWorld, traveler: str) -> str:
    subject = world.traveler_row(traveler)["subject_id"]
    found = read(world, subject_reads.live_step_states, [subject])[subject]
    assert found.complete
    return next(s.state for s in found.steps if s.key == GATE)


def rejected_pour(world: RtWorld, q1: str = "no", q2: str = "yes") -> tuple[str, str]:
    traveler = world.traveler()
    first = world.gate_inspection(traveler)
    record(world, first, q1, q2)
    assert world.step_state(traveler, GATE) == "failed"
    return traveler, first


@pytest.mark.parametrize(("q1", "q2"), [("no", "yes"), ("yes", "no")])  # reject, conditional
def test_an_accepted_reinspection_passes_the_gate(world: RtWorld, q1: str, q2: str) -> None:
    traveler, first = rejected_pour(world, q1, q2)
    again = reinspect(world, first)
    record(world, again, who="con")
    assert world.step_state(traveler, GATE) == "done"
    assert shown(world, traveler) == [("done", key_of(world, again))] * 2
    assert live_gate(world, traveler) == "done"
    with pytest.raises(ForbiddenError) as caught:
        verify(world, again, "con")
    assert str(caught.value) == MSG_SELF_VERIFY
    assert world.step_state(traveler, GATE) == "done"
    assert not worked(world, traveler)
    verify(world, again, "con2")
    assert world.step_state(traveler, GATE) == "confirmed"
    assert world.step_state(traveler, "pour") == "ready"
    assert shown(world, traveler) == [("confirmed", key_of(world, again))] * 2
    assert live_gate(world, traveler) == "confirmed"
    assert worked(world, traveler)


def test_a_reinspection_of_a_reinspection_is_followed(world: RtWorld) -> None:
    traveler, first = rejected_pour(world)
    second = reinspect(world, first)
    record(world, second, "no")
    third = reinspect(world, second)
    record(world, third)
    verify(world, third)
    assert shown(world, traveler) == [("confirmed", key_of(world, third))] * 2
    assert worked(world, traveler)


def test_a_later_reinspection_does_not_reopen_a_passed_gate(world: RtWorld) -> None:
    traveler, first = rejected_pour(world)
    again = reinspect(world, first)
    record(world, again)
    verify(world, again)
    late = reinspect(world, first)
    assert world.step_state(traveler, GATE) == "confirmed"
    record(world, late, "no")
    verify(world, late)
    assert world.step_state(traveler, GATE) == "confirmed"
    assert shown(world, traveler) == [("confirmed", key_of(world, again))] * 2


def test_a_planned_reinspection_recovers_the_traveler_and_a_rebuild_agrees(
    world: RtWorld,
) -> None:
    traveler, first = rejected_pour(world)
    again = reinspect(world, first)
    assert world.step_state(traveler, GATE) == "ready"  # no rebuild, no new traveler event
    assert shown(world, traveler) == [("ready", key_of(world, again))] * 2
    record(world, again)
    verify(world, again)
    before = (world.views(traveler), world.step_rows(traveler), world.traveler_gates(traveler))
    rebuild_projections(world.db)
    after = (world.views(traveler), world.step_rows(traveler), world.traveler_gates(traveler))
    assert after == before
    assert before[2][GATE] == first  # the traveler keeps the stored id


def test_the_lowest_reader_of_a_restricted_item_gets_the_missing_answer(
    db: DbTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    walk = WalkWorld(db)
    walk.people()
    walk.editions()
    walk.build()
    first = walk.gate_inspection(walk.secret_traveler)
    record(walk, first, "no")
    again = reinspect(walk, first)
    walk.classify(monkeypatch)
    for name in ("ReinspectInspection", "VerifyInspection"):
        answered = []
        for target in (first, again, MISSING_ID):
            with pytest.raises(RecordNotFoundError) as caught:
                walk.call("con", name, inspection=target)
            answered.append(str(caught.value))
        assert len(set(answered)) == 1
    key = walk.key(walk.secret_traveler)
    assert walk.read("user", views.traveler_detail, key) is None
    with open_uow(walk.db, readonly=True) as uow, cf.use_viewer(cf.LOWEST):
        assert subject_reads.live_step_states(uow.conn(), [walk.secret_item]) == {}
    seen = walk.read("controller", views.traveler_detail, key)
    gate = next(s for s in seen.steps if s.step_key == GATE)
    assert gate.inspection_key == walk.key(again)


@pytest.mark.parametrize("gate", [True, False])
def test_an_accept_is_not_verified_past_a_newer_reject(world: RtWorld, gate: bool) -> None:
    """On the pour's gate and on an inspection that is no step's gate."""
    traveler = world.traveler()
    first = world.gate_inspection(traveler)
    if not gate:
        subject = world.scope_item()
        made = world.call("uma", "PlanInspection", title="Check", subject_id=subject, point="hold")
        first = str(made.stream_id)
    record(world, first, "no")
    old = reinspect(world, first)
    record(world, old)
    newer = reinspect(world, first)
    record(world, newer, "no")
    verify(world, newer)
    events = world.count("events")
    with pytest.raises(InspectionStateError) as caught:
        verify(world, old)
    assert str(caught.value) == MSG_NEWER_NOT_ACCEPTED
    assert world.count("events") == events
    if gate:
        assert world.step_state(traveler, GATE) == "failed"
        assert world.step_state(traveler, "pour") == "not_ready"
    last = reinspect(world, newer)
    record(world, last)
    verify(world, last)
    if gate:
        assert world.step_state(traveler, "pour") == "ready"


def test_a_chain_member_the_viewer_may_not_read_gives_no_state_and_no_key(
    world: RtWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A reinspection has its stored inspection's subject, so no command hides one alone: the
    stored subject of the reinspection is moved to a restricted item (a stand-in source)."""
    traveler, first = rejected_pour(world)
    again = reinspect(world, first)
    record(world, again)
    verify(world, again)
    secret = world.record("awp.IWP", "I-1")
    with open_uow(world.db) as uow:
        conn = uow.conn()
        conn.execute(text("CREATE TABLE tmp_class (id TEXT PRIMARY KEY, class TEXT)"))
        conn.execute(
            text("INSERT INTO tmp_class (id, class) VALUES (:id, 'restricted')"), {"id": secret}
        )
        for table in ("cur_core_subject", "cur_quality_inspection"):
            moved = conn.execute(
                text(f"UPDATE {table} SET subject_id = :to WHERE id = :id"),
                {"to": secret, "id": again},
            )
            assert moved.rowcount == 1
    source = ConfidentialSource(frozenset({"awp.IWP"}), "tmp_class", "id", "class")
    real = cf.confidential_sources  # pyright: ignore[reportPrivateImportUsage]
    monkeypatch.setattr(cf, "confidential_sources", lambda: (*real(), source))
    old_key = key_of(world, first)
    assert shown(world, traveler) == [("failed", old_key)] * 2  # the lowest reader
    subject = world.traveler_row(traveler)["subject_id"]
    with open_uow(world.db, readonly=True) as uow, cf.use_viewer(cf.LOWEST):
        live = subject_reads.live_step_states(uow.conn(), [subject])[subject]
        assert next(s.state for s in live.steps if s.key == GATE) == "failed"
        assert not subject_reads.work_ever_confirmed(uow.conn(), subject).confirmed
