"""An issue follows the reinspection of its gate, and a gate passed last closes it
(P2-QUAL G1)."""

from __future__ import annotations

import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from tl_adapters.db import DbTarget, create_schema, rebuild_projections
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_mod_assign.testing import RtWorld, now
from tl_mod_quality.testing import PACKAGE, provider
from tl_testkit.quality.insp_world import QUESTIONS, answers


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


def record(world: RtWorld, inspection: str, q1: str = "yes") -> None:
    made = world.call("uma", "CreateChecklist", title="Verify", questions=QUESTIONS)
    world.call("con", "PublishChecklist", checklist=str(made.stream_id))
    world.call(
        "uma",
        "ScheduleInspection",
        inspection=inspection,
        checklist=str(made.stream_id),
        scheduled_for="2026-12-01",
        inspector="M. Okafor",
    )
    world.call("rob", "RecordInspectionResult", inspection=inspection, answers=answers(q1=q1))


def verify(world: RtWorld, inspection: str) -> Any:
    return world.call("con", "VerifyInspection", inspection=inspection)


def reinspect(world: RtWorld, inspection: str) -> str:
    return str(world.call("uma", "ReinspectInspection", inspection=inspection).stream_id)


def at(world: RtWorld, issue: str) -> tuple[str, str | None]:
    made = row(world, issue)
    return made["issue_status"], made["stage"]


def traveler_state(world: RtWorld, issue: str) -> str:
    return world.state_of(traveler_of(world, issue), "Open")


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
    rebuilt_as_live(world)


def test_a_gate_verified_before_the_last_step_does_not_complete(world: RtWorld) -> None:
    issue = raise_issue(world)
    record(world, gate_of(world, issue))
    verify(world, gate_of(world, issue))
    assert at(world, issue) == ("Open", "fix")
    assert traveler_state(world, issue) == "Open"


def test_a_blocked_traveler_is_not_started_by_the_verify(world: RtWorld) -> None:
    issue = raise_issue(world, "deficiency")
    record(world, gate_of(world, issue))
    world.block(traveler_of(world, issue))
    verify(world, gate_of(world, issue))
    assert traveler_state(world, issue) == "Open"
    assert at(world, issue) == ("Open", None)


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
