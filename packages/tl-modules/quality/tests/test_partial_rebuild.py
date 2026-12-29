"""A rebuild of some projectors leaves the envelope as it was (P2-QUAL SR2b, F4)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import inspect, text
from test_calibration_block import calibrate, fail, instrument, record, scheduled
from test_issue_commands import schema_dir
from test_issue_hold import make_world
from tl_adapters.db import DbTarget, make_engine, open_uow, rebuild_projections
from tl_cli.main import app
from tl_core.ledger import NewEvent
from tl_core.util import new_ulid
from tl_mod_assign.testing import RtWorld
from typer.testing import CliRunner
from typer.testing import Result as RunResult

__all__ = ["schema_dir"]

AUTO_SIGN_IN = False  # operator commands: no account is involved
ENVELOPE = "SELECT * FROM cur_core_record ORDER BY id"
NAMES = ["quality_issue", "quality_inspection", "quality_punch_item"]


@pytest.fixture
def world(new_db: Callable[[], DbTarget], schema_dir: Path) -> RtWorld:
    return make_world(new_db())


def run(target: DbTarget, *args: str) -> RunResult:
    return CliRunner().invoke(app, list(args), env={"TL_DB": str(target), "TL_ENV": "dev"})


def populated(world: RtWorld) -> dict[str, str]:
    """A record of each kind, every one with more events than a partial rebuild replays."""
    item = instrument(world)
    calibrate(world, item, -30)
    fail(world, item, -5)
    inspection = scheduled(world)
    record(world, inspection, [item], ok=False)
    iwp = world.record("awp.IWP", "W")
    punch = world.call(
        "uma", "RaisePunchItem", subject="Guard missing", from_record_id=iwp
    ).stream_id
    world.call("rob", "ClearPunchItem", punch_item=str(punch), note="Fitted")
    (issue,) = [r["id"] for r in world.rows("SELECT id FROM cur_quality_issue")]
    return {"instrument": item, "inspection": inspection, "punch": str(punch), "issue": issue}


@pytest.mark.parametrize("name", NAMES)
def test_commands_still_run_after_a_partial_rebuild(world: RtWorld, name: str) -> None:
    made = populated(world)
    live = world.rows(ENVELOPE)
    result = run(world.db, "projections", "rebuild", "--only", name)
    assert result.exit_code == 0, result.output
    assert "subject check: 0 records differ" in result.stderr
    assert "version check" not in result.stderr
    assert world.rows(ENVELOPE) == live
    calibrate(world, made["instrument"], 0)
    world.call("con", "VerifyInspection", inspection=made["inspection"])
    world.call("con", "VoidPunchItem", punch_item=made["punch"], reason="x")
    world.call("con", "VoidIssue", issue=made["issue"], reason="x")


def test_a_table_the_ledger_lacks_is_still_created(world: RtWorld) -> None:
    populated(world)
    with open_uow(world.db) as uow:
        uow.conn().execute(text("DROP TABLE cur_quality_inspection_instrument"))
    live = world.rows(ENVELOPE)
    rebuild_projections(world.db, types=["quality_inspection"])
    engine = make_engine(world.db)
    try:
        assert inspect(engine).has_table("cur_quality_inspection_instrument")
    finally:
        engine.dispose()
    assert world.rows(ENVELOPE) == live


def test_a_damaged_ledger_is_reported_and_a_full_rebuild_repairs_it(world: RtWorld) -> None:
    made = populated(world)
    live = world.rows(ENVELOPE)
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET version = version - 1 WHERE id = :i"),
            {"i": made["instrument"]},
        )
    damaged = world.rows(ENVELOPE)
    for args in (["ledger", "verify"], ["projections", "rebuild", "--only", "quality_issue"]):
        result = run(world.db, *args)
        assert result.exit_code == 1, result.output
        assert "version check: 1 records differ from the ledger" in result.stderr
        assert f"version drift: {made['instrument']} quality.Instrument" in result.stderr
        assert world.rows(ENVELOPE) == damaged  # a partial rebuild does not repair it either
    result = run(world.db, "projections", "rebuild")
    assert result.exit_code == 0, result.output
    assert world.rows(ENVELOPE) == live


def append_body_stored(world: RtWorld, stream: str) -> None:
    """``Record.BodyStored`` as ``tl_core.extypes.body`` appends it: the envelope does not count
    it."""
    (found,) = world.rows("SELECT version, type FROM cur_core_record WHERE id = :i", i=stream)
    pointer: dict[str, Any] = {"uri": "k", "hash": "0" * 64, "size": 2, "schema_hash": "0" * 64}
    with open_uow(world.db) as uow:
        uow.append(
            stream_id=stream,
            stream_type=found["type"],
            scope="project:P123",
            expected_version=int(found["version"]),
            events=[
                NewEvent(
                    event_type="Record.BodyStored",
                    payload={"stream_id": stream, "pointer": pointer, "previous_hash": None},
                )
            ],
            actor="user:ada",
            source="test",
            correlation_id=new_ulid(),
        )


def test_a_stored_body_is_not_a_difference(world: RtWorld) -> None:
    made = populated(world)
    append_body_stored(world, made["instrument"])
    result = run(world.db, "ledger", "verify")
    assert result.exit_code == 0, result.output
    assert "version check" not in result.stderr


def test_the_dev_tool_selection_of_only_the_owner_still_replays_it(world: RtWorld) -> None:
    populated(world)
    with open_uow(world.db) as uow:
        uow.conn().execute(text("UPDATE cur_core_record SET title = 'changed'"))
    rebuild_projections(world.db, types=["core_record"])
    assert not world.rows("SELECT id FROM cur_core_record WHERE title = 'changed'")
