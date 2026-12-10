"""``Certification.Made`` into the table: the row, the replay, the unique number."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy.exc import IntegrityError
from tl_adapters.db import open_uow, rebuild_projections
from tl_core.ledger import NewEvent
from tl_core.services.commands import Command, CommandResult
from tl_core.services.records import create_module_record
from tl_core.util import new_ulid
from tl_mod_schedule.names import CERTIFICATION, CERTIFICATION_MADE, CERTIFICATION_TABLE
from tl_mod_schedule.testing import BASE, PROJECT, ScheduleWorld

_SELECT = (
    f"SELECT t.*, r.key, r.type, r.version FROM {CERTIFICATION_TABLE} t "
    "JOIN cur_core_record r ON r.id = t.id ORDER BY t.schedule_id, t.number"
)


def certify(
    world: ScheduleWorld,
    code: str = "MAIN",
    number: int = 1,
    kind: str = "baseline",
    *,
    scope: str = PROJECT,
    schedule_id: str | None = None,
    key: str | None = None,
    **more: Any,
) -> CommandResult:
    """Append ``Record.Created`` and ``Certification.Made`` for ``(schedule, number)``."""
    sid = schedule_id or world.schedule(code).id
    payload: dict[str, Any] = {
        "schedule_id": sid,
        "snapshot_id": new_ulid(),
        "snapshot_number": number,
        "number": number,
        "kind": kind,
        "note": None,
        "data_date": "2026-10-12T08:00",
        "source_sha256": "a" * 64,
        "typed_sha256": "b" * 64,
        "feed_policy": "none",
    }
    payload.update(more)
    with open_uow(world.db) as uow:
        cmd = Command(**{**BASE, "scope": scope})
        return create_module_record(
            uow,
            cmd,
            record_type=CERTIFICATION,
            title=f"{code} certification {number}",
            key=key or f"{code}#C{number}",
            composed_key=True,
            extra_events=[
                NewEvent(
                    event_type=CERTIFICATION_MADE,
                    payload=payload,
                )
            ],
        )


def test_made_gives_the_expected_row(world: ScheduleWorld) -> None:
    world.define()
    schedule = world.schedule()
    made = certify(world, number=1, kind="baseline", note="first")
    [row] = world.rows(_SELECT)
    assert row["id"] == made.stream_id
    assert (row["key"], row["type"], row["version"]) == ("MAIN#C1", "schedule.Certification", 2)
    assert (row["scope"], row["schedule_id"], row["schedule_code"]) == (
        "project:P123",
        schedule.id,
        "MAIN",
    )
    assert (row["number"], row["snapshot_number"], row["kind"], row["note"]) == (
        1,
        1,
        "baseline",
        "first",
    )
    assert row["certified_by"] == "user:u"
    assert row["certified_at"] == made.events[-1].recorded_at.isoformat()
    assert row["data_date"] == "2026-10-12T08:00"
    assert (row["source_sha256"], row["typed_sha256"]) == ("a" * 64, "b" * 64)
    assert row["last_seq"] == made.events[-1].seq


def test_null_note_and_hashes_are_kept_null(world: ScheduleWorld) -> None:
    world.define()
    certify(world, note=None, data_date=None, source_sha256=None, typed_sha256=None)
    [row] = world.rows(_SELECT)
    assert row["note"] is None and row["data_date"] is None
    assert row["source_sha256"] is None and row["typed_sha256"] is None


def test_replaying_the_events_gives_the_same_rows(world: ScheduleWorld) -> None:
    world.define()
    world.define("OTHER")
    certify(world, "MAIN", 1, "baseline")
    certify(world, "MAIN", 2, "update", note="week 2")
    certify(world, "OTHER", 1, "recovery")
    before = world.rows(_SELECT)
    assert len(before) == 3
    rebuild_projections(world.db)
    assert world.rows(_SELECT) == before


def test_a_second_made_for_the_same_number_is_refused_not_overwritten(
    world: ScheduleWorld,
) -> None:
    world.define()
    certify(world, number=1, kind="baseline", note="first")
    with pytest.raises(IntegrityError):
        certify(world, number=1, kind="update", note="second", key="MAIN#C1-again")
    [row] = world.rows(_SELECT)
    assert (row["kind"], row["note"]) == ("baseline", "first")
    assert world.scalar("SELECT COUNT(*) FROM cur_core_record WHERE key = 'MAIN#C1-again'") == 0


def test_the_same_number_in_another_schedule_is_allowed(world: ScheduleWorld) -> None:
    world.define()
    world.define("OTHER")
    certify(world, "MAIN", 1)
    certify(world, "OTHER", 1)
    assert world.scalar(f"SELECT COUNT(*) FROM {CERTIFICATION_TABLE}") == 2


def test_certified_at_is_the_effective_time_and_replay_keeps_it(world: ScheduleWorld) -> None:
    from datetime import UTC, datetime

    from tl_core.util import effective_time

    world.define()
    when = datetime(2026, 3, 1, 9, 30, tzinfo=UTC)
    with effective_time(when):
        made = certify(world, number=1)
    [row] = world.rows(_SELECT)
    assert row["certified_at"] == "2026-03-01T09:30:00.000000+00:00"
    assert row["certified_at"] != made.events[-1].recorded_at.isoformat()
    rebuild_projections(world.db)
    assert world.rows(_SELECT) == [row]
