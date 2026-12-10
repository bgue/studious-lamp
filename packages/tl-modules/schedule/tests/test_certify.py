"""``CertifyScheduleSnapshot``: who, which snapshots and kinds, the numbers, the cap, the time."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_core.auth import accounts
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.queries import find_account
from tl_core.settings import set_setting
from tl_mod_schedule import limits
from tl_mod_schedule.errors import (
    InvalidScheduleError,
    SnapshotNotFoundError,
    SnapshotStateError,
)
from tl_mod_schedule.handlers.certify import (
    CertifyScheduleSnapshot,
    handle_certify_schedule_snapshot,
)
from tl_mod_schedule.names import (
    CERTIFICATION_TABLE,
    SCHEDULE_TABLE,
    SNAPSHOT_TABLE,
    TYPED_TABLES,
)
from tl_mod_schedule.testing import BASE, ScheduleWorld
from xer_files import bad_xer, first_xer

KINDS = "schedule.certification_kinds"
_SELECT = f"SELECT * FROM {CERTIFICATION_TABLE} ORDER BY number"


def published(world: ScheduleWorld) -> str:
    """A schedule ``MAIN`` with its first snapshot Published; the snapshot id."""
    world.define()
    snapshot_id = world.upload(first_xer())
    world.publish(snapshot_id)
    return snapshot_id


def two_published(world: ScheduleWorld) -> tuple[str, str]:
    world.define()
    one, two = world.two_weeks()
    world.publish(one)
    world.publish(two)
    return one, two


def set_kinds(world: ScheduleWorld, layer: str, words: list[str]) -> None:
    """Set the kinds setting at ``layer`` as an admin."""
    with open_uow(world.db) as uow:
        if find_account(uow.conn(), username="boss") is None:
            accounts.create_account(
                uow, username="boss", display_name="Boss", kind="person", roles=["admin"],
                password=None, by="system:test",
            )  # fmt: skip
    with open_uow(world.db) as uow:
        set_setting(uow, key=KINDS, layer=layer, value=words, actor="user:boss", source="test")


def events(world: ScheduleWorld, stream_id: str) -> list[tuple[str, dict[str, Any]]]:
    found = world.rows(
        "SELECT event_type, payload FROM events WHERE stream_id = :i ORDER BY seq", i=stream_id
    )
    return [(str(e["event_type"]), json.loads(str(e["payload"]))) for e in found]


# --- who ---------------------------------------------------------------------------------------


def test_a_person_without_the_word_is_refused_and_the_controller_is_not(
    world: ScheduleWorld,
) -> None:
    snapshot_id = published(world)
    with pytest.raises(ForbiddenError, match="schedule.certify|controller"):
        world.certify(snapshot_id, who="user:u")
    assert world.rows(_SELECT) == []
    made = world.certify(snapshot_id)
    assert made.key == "MAIN#C1"


def test_the_command_is_a_row_of_the_module_with_the_fine_word_and_never_delegated() -> None:
    from tl_api.auth import AGENT_DIRECT_COMMANDS
    from tl_core.auth.module_roles import normalise_word
    from tl_mod_schedule.commands import API_COMMANDS
    from tl_mod_schedule.module import spec

    [row] = [c for c in API_COMMANDS if c.model is CertifyScheduleSnapshot]
    assert row.access == "schedule.certify" and normalise_word(row.access) == "controller"
    assert row.meta == {}  # an in-tree module's rows carry no mark; a missing mark means excluded
    assert "CertifyScheduleSnapshot" not in AGENT_DIRECT_COMMANDS  # the runner refuses an agent
    assert spec().command_words["CertifyScheduleSnapshot"] == "schedule.certify"
    assert all(p.model is not CertifyScheduleSnapshot for p in spec().proposable)


def test_the_command_takes_no_unknown_field_and_no_certifier() -> None:
    with pytest.raises(ValueError, match="certified_by"):
        CertifyScheduleSnapshot(**BASE, snapshot_id="x", kind="update", certified_by="user:z")  # type: ignore[call-arg]


# --- which snapshot ----------------------------------------------------------------------------


def test_a_valid_uploaded_invalid_or_void_snapshot_is_refused(world: ScheduleWorld) -> None:
    world.define()
    valid = world.upload(first_xer())
    with pytest.raises(SnapshotStateError, match="publish it first"):
        world.certify(valid)
    uploaded = world.open_snapshot().stream_id
    with pytest.raises(SnapshotStateError, match="Uploaded"):
        world.certify(uploaded)
    invalid = world.upload(bad_xer("TASK"))
    with pytest.raises(SnapshotStateError, match="Invalid"):
        world.certify(invalid)
    world.void(valid)
    with pytest.raises(SnapshotStateError, match="Void"):
        world.certify(valid)
    assert world.rows(_SELECT) == []


def test_a_published_and_a_superseded_snapshot_are_accepted(world: ScheduleWorld) -> None:
    one, two = two_published(world)
    assert world.snapshot(one).state == "Superseded"
    assert world.certify(one, "baseline").key == "MAIN#C1"
    assert world.certify(two, "update").key == "MAIN#C2"


def test_a_snapshot_of_another_project_is_the_not_found_of_an_unknown_id(
    world: ScheduleWorld,
) -> None:
    snapshot_id = published(world)
    other = {**BASE, "scope": "project:OTHER", "actor": world.ensure_controller()}

    def refusal(identifier: str) -> str:
        with open_uow(world.db) as uow, pytest.raises(SnapshotNotFoundError) as caught:
            handle_certify_schedule_snapshot(
                uow, CertifyScheduleSnapshot(**other, snapshot_id=identifier, kind="update")
            )
        return str(caught.value).replace(identifier, "<id>")

    assert refusal(snapshot_id) == refusal("01J9Z6Q4W3X2Y1V0T9S8R7Q6P6")
    assert world.rows(_SELECT) == []


# --- the kind and the note ---------------------------------------------------------------------


def test_a_kind_outside_the_list_is_refused_with_the_allowed_words(world: ScheduleWorld) -> None:
    snapshot_id = published(world)
    for bad in ("final", "", "a" * 33, "up\ndate"):
        with pytest.raises(InvalidScheduleError, match="baseline, update, recovery"):
            world.certify(snapshot_id, bad)
    assert world.rows(_SELECT) == []


def test_a_kind_in_the_wrong_case_is_accepted_lower_cased(world: ScheduleWorld) -> None:
    snapshot_id = published(world)
    world.certify(snapshot_id, "BaseLine")
    [row] = world.rows(_SELECT)
    assert row["kind"] == "baseline"


def test_a_project_override_of_the_kinds_changes_what_is_accepted(world: ScheduleWorld) -> None:
    snapshot_id = published(world)
    set_kinds(world, "project:P123", ["as-built", "update"])
    world.certify(snapshot_id, "as-built")
    with pytest.raises(InvalidScheduleError, match="as-built, update"):
        world.certify(snapshot_id, "baseline")


def test_of_a_list_of_fourteen_words_only_the_first_twelve_are_accepted(
    world: ScheduleWorld,
) -> None:
    snapshot_id = published(world)
    words = [f"w{n:02d}" for n in range(1, 15)]
    set_kinds(world, "project:P123", words)
    world.certify(snapshot_id, "w12")
    for extra in ("w13", "w14"):
        with pytest.raises(InvalidScheduleError):
            world.certify(snapshot_id, extra)
    [row] = world.rows(_SELECT)
    assert row["kind"] == "w12"


def test_a_note_is_kept_trimmed_and_an_empty_one_is_null(world: ScheduleWorld) -> None:
    one, two = two_published(world)
    world.certify(one, "baseline", "  agreed with the owner  ")
    world.certify(two, "update", "   ")
    world.certify(two, "recovery")
    assert [r["note"] for r in world.rows(_SELECT)] == ["agreed with the owner", None, None]


def test_a_note_with_control_characters_or_too_long_is_refused(world: ScheduleWorld) -> None:
    snapshot_id = published(world)
    for bad in ("one\ntwo", "a\x1fb", "mark\u202e"):
        with pytest.raises(InvalidScheduleError, match="control") as caught:
            world.certify(snapshot_id, "update", bad)
        assert "two" not in str(caught.value)  # the text is not echoed
    with pytest.raises(InvalidScheduleError, match="500"):
        world.certify(snapshot_id, "update", "n" * 501)
    world.certify(snapshot_id, "update", "n" * 500)
    assert world.rows(f"SELECT note FROM {CERTIFICATION_TABLE}")[0]["note"] == "n" * 500


# --- the same snapshot twice, the numbers, the actor -------------------------------------------


def test_the_same_snapshot_and_kind_twice_is_refused_and_another_kind_is_not(
    world: ScheduleWorld,
) -> None:
    snapshot_id = published(world)
    world.certify(snapshot_id, "update")
    with pytest.raises(SnapshotStateError, match="already the current update certification"):
        world.certify(snapshot_id, "update")
    world.certify(snapshot_id, "baseline")
    assert [r["kind"] for r in world.rows(_SELECT)] == ["update", "baseline"]


def test_a_snapshot_certified_again_after_a_newer_one_took_the_kind_is_accepted(
    world: ScheduleWorld,
) -> None:
    one, two = two_published(world)
    world.certify(one, "update")
    world.certify(two, "update")
    world.certify(one, "update")  # the current update certification is now for ``two``
    assert [r["snapshot_id"] for r in world.rows(_SELECT)] == [one, two, one]


def test_numbers_run_one_two_three_with_keys_and_the_actor_is_the_certifier(
    world: ScheduleWorld,
) -> None:
    one, two = two_published(world)
    made = [world.certify(one, "baseline"), world.certify(two), world.certify(two, "recovery")]
    assert [m.key for m in made] == ["MAIN#C1", "MAIN#C2", "MAIN#C3"]
    rows = world.rows(
        f"SELECT t.*, r.key FROM {CERTIFICATION_TABLE} t JOIN cur_core_record r ON r.id = t.id "
        "ORDER BY t.number"
    )
    assert [(r["number"], r["key"]) for r in rows] == [
        (1, "MAIN#C1"),
        (2, "MAIN#C2"),
        (3, "MAIN#C3"),
    ]
    assert {r["certified_by"] for r in rows} == {world.ensure_controller()}
    first = world.snapshot(one)
    assert (rows[0]["snapshot_number"], rows[0]["data_date"]) == (1, first.data_date)
    assert (rows[0]["source_sha256"], rows[0]["typed_sha256"]) == (
        first.source_sha256,
        first.typed_sha256,
    )
    assert first.source_sha256 and first.typed_sha256 and len(first.typed_sha256) == 64


def test_the_event_is_one_made_event_with_no_time_and_no_certifier_in_it(
    world: ScheduleWorld,
) -> None:
    snapshot_id = published(world)
    made = world.certify(snapshot_id, "update", "ok")
    found = events(world, made.stream_id)
    assert [t for t, _ in found] == ["Record.Created", "Certification.Made"]
    payload = found[1][1]
    assert set(payload) == {
        "record_id", "schedule_id", "snapshot_id", "snapshot_number", "number", "kind", "note",
        "data_date", "source_sha256", "typed_sha256", "feed_policy",
    }  # fmt: skip
    assert payload["feed_policy"] == "none"


def test_the_made_event_carries_the_record_id_of_its_own_stream_and_nothing_else_is_added(
    world: ScheduleWorld,
) -> None:
    snapshot_id = published(world)
    made = world.certify(snapshot_id, "update")
    found = events(world, made.stream_id)
    assert found[1][1]["record_id"] == made.stream_id  # the catalog requires it (ruling D26)
    assert [e.event_type for e in made.events] == ["Record.Created", "Certification.Made"]
    assert {e.stream_id for e in made.events} == {made.stream_id}
    [row] = world.rows(f"SELECT id FROM {CERTIFICATION_TABLE}")
    assert row["id"] == made.stream_id  # the projector still keys the row on the stream id


def test_certifying_changes_nothing_of_the_snapshot_or_the_schedule(world: ScheduleWorld) -> None:
    snapshot_id = published(world)
    schedule_id = world.schedule().id

    def state() -> dict[str, Any]:
        typed = {
            t: world.rows(f"SELECT * FROM {t} ORDER BY 1, 2, 3") for t in TYPED_TABLES.values()
        }
        return {
            "typed": typed,
            "snapshot": world.rows(f"SELECT * FROM {SNAPSHOT_TABLE} ORDER BY id"),
            "schedule": world.rows(f"SELECT * FROM {SCHEDULE_TABLE} ORDER BY id"),
            "snapshot_events": events(world, snapshot_id),
            "schedule_events": events(world, schedule_id),
            "record": world.rows(
                "SELECT * FROM cur_core_record WHERE id IN (:a, :b) ORDER BY id",
                a=snapshot_id,
                b=schedule_id,
            ),  # fmt: skip
        }

    before = state()
    assert before["typed"]["sched_activity"]  # the test sees real typed rows
    world.certify(snapshot_id, "baseline")
    world.certify(snapshot_id, "update")
    assert state() == before


# --- the time ----------------------------------------------------------------------------------


def test_certified_at_follows_the_effective_time(world: ScheduleWorld) -> None:
    one, two = two_published(world)
    days = [datetime(2026, 3, d, 9, 30, tzinfo=UTC) for d in (1, 5, 9)]
    world.certify(one, "baseline", at=days[0])
    world.certify(two, "update", at=days[1])
    world.certify(two, "recovery", at=days[2])
    stamps = [r["certified_at"] for r in world.rows(_SELECT)]
    assert [s[:16] for s in stamps] == ["2026-03-01T09:30", "2026-03-05T09:30", "2026-03-09T09:30"]
    assert all(re.search(r"\+00:00$", s) for s in stamps)


# --- the cap -----------------------------------------------------------------------------------


def test_the_cap_is_five_hundred_a_schedule() -> None:
    assert limits.MAX_CERTIFICATIONS_PER_SCHEDULE == 500


def test_the_cap_refuses_one_more_and_counts_a_schedule_alone(
    world: ScheduleWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot_id = published(world)
    monkeypatch.setattr(limits, "MAX_CERTIFICATIONS_PER_SCHEDULE", 2)
    world.certify(snapshot_id, "baseline")
    world.certify(snapshot_id, "update")
    with pytest.raises(InvalidScheduleError, match="2 certifications"):
        world.certify(snapshot_id, "recovery")
    assert len(world.rows(_SELECT)) == 2
    world.define("OTHER")
    other = world.upload(first_xer(), "OTHER", name="other.xer")
    world.publish(other)
    world.certify(other, "baseline")  # another schedule has its own count
