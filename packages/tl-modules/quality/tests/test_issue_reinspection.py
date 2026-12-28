"""An issue follows the reinspection of its gate, and a gate passed last closes it
(P2-QUAL G1)."""

from __future__ import annotations

import dataclasses
import shutil
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import Connection
from tl_adapters.db import DbTarget, create_schema, rebuild_projections
from tl_core.constraints.commands import ClearConstraint
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_mod_assign.testing import RtWorld, now
from tl_mod_quality.errors import InspectionStateError, PunchRuleError
from tl_mod_quality.handlers.inspection import MSG_NEWER_NOT_ACCEPTED
from tl_mod_quality.handlers.issue import MSG_BESIDE
from tl_mod_quality.testing import PACKAGE, provider
from tl_mod_route import subjects as subject_registry
from tl_mod_route.errors import (
    MSG_BLOCKED,
    MSG_HELD,
    MSG_ISSUE_TRAVELER,
    MSG_LINKED,
    RouteRuleError,
    RouteStateError,
)
from tl_testkit.quality.insp_world import answers, coded_checklist
from tl_testkit.quality.punch_world import SCOPE


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    """The test routes, with a ``qsr`` route that ends in its gate and a ``deficiency`` route
    that is its gate alone."""
    kept = {"issue-qsr": ("fix", "verify"), "issue-deficiency": ("verify",)}
    with provider(tmp_path) as directory:
        path = directory / f"{PACKAGE}.yaml"
        package = yaml.safe_load(path.read_text("utf-8"))
        for route in package["routes"]:
            if keep := kept.get(route["id"]):
                route["steps"] = [s for s in route["steps"] if s["key"] in keep]
        path.write_text(yaml.safe_dump(package, sort_keys=False), "utf-8")
        with use_provider(DirectorySchemaProvider(directory)):
            yield directory


@pytest.fixture
def world(new_db: Callable[[], DbTarget], schema_dir: Path) -> RtWorld:
    target = new_db()
    create_schema(target)
    made = RtWorld(target)
    made.people()
    made.editions()
    return made


def raise_issue(world: RtWorld, kind: str = "ncr", **more: Any) -> str:
    fields: dict[str, Any] = {"issue_type": kind, "title": "Cracked slab", **more}
    if kind != "deficiency":
        fields.setdefault("severity", "minor")
    return str(world.call("uma", "RaiseIssue", **fields).stream_id)


def row(world: RtWorld, issue: str) -> dict[str, Any]:
    return world.rows("SELECT * FROM cur_quality_issue WHERE id = :i", i=issue)[0]


def traveler_of(world: RtWorld, issue: str) -> str:
    return str(row(world, issue)["traveler_id"])


def gate_of(world: RtWorld, issue: str) -> str:
    (found,) = world.traveler_gates(traveler_of(world, issue)).values()
    return found


def confirm(world: RtWorld, issue: str, key: str) -> None:
    traveler = traveler_of(world, issue)
    world.step("rob", traveler, key, done_at=now())
    world.call(
        "con",
        "ConfirmStep",
        traveler_id=traveler,
        step_key=key,
        attempt=1,
        seen_fact_event_ids=world.fact_ids(traveler, key),
    )


def record(world: RtWorld, inspection: str, q1: str = "yes", q2: str = "yes") -> None:
    checklist = coded_checklist(world, "issue-verify", title="Verify")
    world.call(
        "uma",
        "ScheduleInspection",
        inspection=inspection,
        checklist=checklist,
        scheduled_for="2026-12-01",
        inspector="M. Okafor",
    )
    world.call(
        "rob", "RecordInspectionResult", inspection=inspection, answers=answers(q1=q1, q2=q2)
    )


def verify(world: RtWorld, inspection: str) -> Any:
    return world.call("con", "VerifyInspection", inspection=inspection)


def reinspect(world: RtWorld, inspection: str) -> str:
    return str(world.call("uma", "ReinspectInspection", inspection=inspection).stream_id)


def at(world: RtWorld, issue: str) -> tuple[str, str | None]:
    made = row(world, issue)
    return made["issue_status"], made["stage"]


def traveler_state(world: RtWorld, issue: str) -> str:
    return world.state_of(traveler_of(world, issue), "Open")


def refused_void(world: RtWorld, traveler: str) -> None:
    events = world.count("events")
    with pytest.raises(RouteRuleError) as caught:
        world.call("con", "VoidTraveler", traveler_id=traveler, reason="no")
    assert str(caught.value) == MSG_ISSUE_TRAVELER
    assert world.count("events") == events


def rebuilt_as_live(world: RtWorld) -> None:
    def snapshot() -> list[dict[str, Any]]:
        return world.rows("SELECT * FROM cur_quality_issue ORDER BY id")

    live = snapshot()
    rebuild_projections(world.db, types=["quality_issue"])
    assert snapshot() == live
    rebuild_projections(world.db)
    assert snapshot() == live


@pytest.mark.parametrize("about", [True, False])
def test_the_stage_passes_the_gate_on_an_accepted_reinspection(world: RtWorld, about: bool) -> None:
    more = {"about_id": world.scope_item()} if about else {}
    issue = raise_issue(world, **more)
    confirm(world, issue, "fix")
    first = gate_of(world, issue)
    record(world, first, "no")
    verify(world, first)
    assert at(world, issue) == ("Open", "verify")
    second = reinspect(world, first)
    record(world, second, "no")
    third = reinspect(world, second)  # a reinspection of a reinspection
    record(world, third)
    assert at(world, issue) == ("Open", "verify")
    verify(world, third)
    assert at(world, issue) == ("Open", "close")
    late = reinspect(world, first)
    record(world, late, "no")
    verify(world, late)
    assert at(world, issue) == ("Open", "close")  # a passed gate is not taken back
    confirm(world, issue, "close")
    assert at(world, issue) == ("Closed", None)
    rebuilt_as_live(world)


@pytest.mark.parametrize("kind", ["qsr", "deficiency"])
def test_a_gate_verified_last_closes_the_issue(world: RtWorld, kind: str) -> None:
    issue = raise_issue(world, kind)
    if kind == "qsr":
        confirm(world, issue, "fix")
    first = gate_of(world, issue)
    record(world, first, "no")
    verify(world, first)
    assert at(world, issue) == ("Open", "verify")
    again = reinspect(world, first)
    record(world, again)
    assert at(world, issue) == ("Open", "verify")
    done = verify(world, again)
    assert traveler_state(world, issue) == "Complete"
    assert at(world, issue) == ("Closed", None)
    assert traveler_of(world, issue) in {e.stream_id for e in done.events}
    assert "IWP.ProgressRecorded" not in {e.event_type for e in done.events}  # no scope item
    refused_void(world, traveler_of(world, issue))
    rebuilt_as_live(world)


def test_a_gate_verified_before_the_last_step_does_not_complete(world: RtWorld) -> None:
    issue = raise_issue(world)
    record(world, gate_of(world, issue))
    verify(world, gate_of(world, issue))
    assert at(world, issue) == ("Open", "fix")
    assert traveler_state(world, issue) == "Open"


def refused(world: RtWorld, inspection: str, error: type[Exception], message: str) -> None:
    """The verify says ``message`` and nothing is written."""
    events = world.count("events")
    with pytest.raises(error) as caught:
        verify(world, inspection)
    assert str(caught.value) == message
    assert world.count("events") == events


@pytest.mark.parametrize("newer_verified", [True, False])
@pytest.mark.parametrize(("q1", "q2"), [("no", "yes"), ("yes", "no")])  # reject, conditional
def test_an_accept_is_not_verified_past_a_newer_result_that_is_not_one(
    world: RtWorld, newer_verified: bool, q1: str, q2: str
) -> None:
    issue = raise_issue(world, "deficiency")
    first = gate_of(world, issue)
    record(world, first, "no")
    old = reinspect(world, first)
    record(world, old)
    newer = reinspect(world, first)
    record(world, newer, q1, q2)
    if newer_verified:
        verify(world, newer)
    refused(world, old, InspectionStateError, MSG_NEWER_NOT_ACCEPTED)
    assert at(world, issue) == ("Open", "verify")
    last = reinspect(world, newer)
    record(world, last)
    verify(world, last)
    assert at(world, issue) == ("Closed", None)


@pytest.mark.parametrize("scheduled", [False, True])
def test_a_newer_reinspection_with_no_result_does_not_hold_the_verify(
    world: RtWorld, scheduled: bool
) -> None:
    issue = raise_issue(world, "deficiency")
    first = gate_of(world, issue)
    record(world, first, "no")
    old = reinspect(world, first)
    record(world, old)
    newer = reinspect(world, first)
    if scheduled:
        checklist = coded_checklist(world, "issue-verify", title="Again")
        world.call(
            "uma",
            "ScheduleInspection",
            inspection=newer,
            checklist=checklist,
            scheduled_for="2026-12-02",
            inspector="M. Okafor",
        )
    verify(world, old)
    assert at(world, issue) == ("Closed", None)


def test_a_blocked_traveler_is_not_finished_until_the_constraint_is_cleared(
    world: RtWorld,
) -> None:
    issue = raise_issue(world, "deficiency")
    inspection = gate_of(world, issue)
    record(world, inspection)
    constraint = world.block(traveler_of(world, issue))
    refused(world, inspection, RouteStateError, MSG_BLOCKED)
    clear = ClearConstraint(
        actor="user:con", source="test", scope=SCOPE, constraint=constraint, reason="done"
    )
    world.core_call("con", clear)
    verify(world, inspection)
    assert at(world, issue) == ("Closed", None)


@pytest.mark.parametrize("kind", ["qsr", "deficiency"])
def test_a_linked_record_that_holds_a_step_holds_the_completion(
    world: RtWorld, kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    held = {"verify"}
    real = subject_registry.subjects

    def blockers(conn: Connection, ids: Sequence[str]) -> Mapping[str, Collection[str]]:
        return {i: held for i in ids}

    def patched() -> dict[str, Any]:
        found = real()
        found["quality.Issue"] = dataclasses.replace(found["quality.Issue"], blockers=blockers)
        return found

    monkeypatch.setattr(subject_registry, "subjects", patched)
    issue = raise_issue(world, kind)
    if kind == "qsr":
        confirm(world, issue, "fix")
    inspection = gate_of(world, issue)
    record(world, inspection)
    refused(world, inspection, RouteStateError, MSG_LINKED)
    held.clear()
    verify(world, inspection)
    assert at(world, issue) == ("Closed", None)


def test_a_route_that_no_longer_loads_does_not_stop_the_verify(
    world: RtWorld, tmp_path: Path
) -> None:
    issue = raise_issue(world, "qsr")
    confirm(world, issue, "fix")
    inspection = gate_of(world, issue)
    record(world, inspection)
    bare = tmp_path / "bare"
    shutil.copytree(tmp_path / "schema", bare)
    (bare / f"{PACKAGE}.yaml").unlink()
    with use_provider(DirectorySchemaProvider(bare)):
        verify(world, inspection)
    assert traveler_state(world, issue) == "In progress"


@pytest.mark.parametrize("kind", ["ncr", "deficiency"])
def test_an_issue_is_not_raised_against_a_gate_of_an_issue(world: RtWorld, kind: str) -> None:
    issue = raise_issue(world, kind)
    if kind == "ncr":
        confirm(world, issue, "fix")
    first = gate_of(world, issue)
    record(world, first, "no")
    verify(world, first)
    second = reinspect(world, first)
    events = world.count("events")
    for about in (first, second):
        with pytest.raises(PunchRuleError) as caught:
            raise_issue(world, "car", about_id=about)
        assert str(caught.value) == MSG_BESIDE
    assert world.count("events") == events


@pytest.mark.parametrize("kind", ["qsr", "deficiency", "reinspection"])
def test_a_held_gate_is_not_passed_until_the_hold_is_lifted(world: RtWorld, kind: str) -> None:
    issue = raise_issue(world, "qsr" if kind == "reinspection" else kind)
    if kind != "deficiency":
        confirm(world, issue, "fix")
    traveler = traveler_of(world, issue)
    gate = gate_of(world, issue)
    if kind == "reinspection":
        record(world, gate, "no")
        verify(world, gate)  # a rejecting verify is free
        gate = reinspect(world, gate)
    record(world, gate)
    world.call("con", "HoldStep", traveler_id=traveler, step_key="verify", reason="wait")
    events = world.count("events")
    with pytest.raises(RouteStateError) as caught:
        verify(world, gate)
    assert str(caught.value) == MSG_HELD
    assert world.count("events") == events
    world.call("con2", "LiftHold", traveler_id=traveler, step_key="verify", reason="ok")
    verify(world, gate)
    assert traveler_state(world, issue) == "Complete"
    assert at(world, issue)[0] == "Closed"


def test_a_rejecting_result_on_a_held_gate_is_free(world: RtWorld) -> None:
    issue = raise_issue(world, "deficiency")
    gate = gate_of(world, issue)
    traveler = traveler_of(world, issue)
    world.call("con", "HoldStep", traveler_id=traveler, step_key="verify", reason="wait")
    record(world, gate, "no")
    verify(world, gate)
