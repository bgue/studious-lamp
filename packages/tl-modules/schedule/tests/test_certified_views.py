"""The certified schedule read API: list, header, activities, relationships (P2-SCH2)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_mod_schedule import certified, certified_csv, registry, views
from tl_mod_schedule.certified import NOT_FOUND
from tl_mod_schedule.errors import ScheduleNotFoundError, TypedRowsMissingError
from tl_mod_schedule.names import ACTIVITY_TABLE, RELATIONSHIP_TABLE
from tl_mod_schedule.testing import BASE, ScheduleWorld
from tl_xer.synth import make_xer, next_week, series

SCOPE = BASE["scope"]
OTHER_SCOPE = "project:OTHER"


def published_pair(world: ScheduleWorld) -> tuple[str, str]:
    world.define()
    one, two = world.two_weeks()
    world.publish(one)
    world.publish(two)
    return one, two


def three_published(world: ScheduleWorld) -> tuple[str, str, str]:
    one, two = published_pair(world)
    three = world.upload(make_xer(next_week(series(3, 2)[1], 3, 1)), name="three.xer")
    world.publish(three)
    return one, two, three


def read(world: ScheduleWorld, function, *args, **kwargs):  # noqa: ANN001, ANN201
    return read_in(world, SCOPE, function, *args, **kwargs)


def read_in(world: ScheduleWorld, scope: str, function, *args, **kwargs):  # noqa: ANN001, ANN201
    with open_uow(world.db, readonly=True) as uow:
        return function(uow.conn(), scope, *args, **kwargs)


def typed(world: ScheduleWorld, function, snapshot_id: str):  # noqa: ANN001, ANN201
    with open_uow(world.db, readonly=True) as uow:
        return function(uow.conn(), snapshot_id)


def execute(world: ScheduleWorld, sql: str, **params: str) -> None:
    with open_uow(world.db) as uow:
        uow.conn().execute(text(sql), params)


def numbers(page: certified.CertifiedList) -> list[tuple[str, int]]:
    return [(r.kind, r.number) for r in page.rows]


# --- the list ---------------------------------------------------------------------------------


def test_the_list_filters_by_status_schedule_and_kind_and_counts_before_the_page(
    world: ScheduleWorld,
) -> None:
    one, two, three = three_published(world)
    world.certify(one, kind="baseline")
    world.certify(two, kind="update")
    world.certify(three, kind="update")

    current = read(world, certified.certified_list)
    assert numbers(current) == [("baseline", 1), ("update", 3)]
    assert current.total == 2 and current.next_offset is None

    everything = read(world, certified.certified_list, status="all")
    assert numbers(everything) == [("baseline", 1), ("update", 3), ("update", 2)]
    assert everything.total == 3
    by_number = {r.number: r for r in everything.rows}
    assert (by_number[2].status, by_number[2].superseded_by_number) == ("past", 3)
    assert (by_number[3].status, by_number[3].superseded_by_number) == ("current", None)

    past = read(world, certified.certified_list, status="past")
    assert numbers(past) == [("update", 2)]

    update = read(world, certified.certified_list, kind="update", schedule="MAIN")
    assert numbers(update) == [("update", 3)]

    paged = read(world, certified.certified_list, status="all", limit=1)
    assert (paged.total, len(paged.rows), paged.next_offset) == (3, 1, 1)
    last = read(world, certified.certified_list, status="all", limit=1, offset=2)
    assert (len(last.rows), last.next_offset) == (1, None)

    with pytest.raises(ValueError):
        read(world, certified.certified_list, limit=certified.MAX_ROWS + 1)
    with pytest.raises(ValueError):
        read(world, certified.certified_list, offset=-1)


# --- as of a day -----------------------------------------------------------------------------


def test_as_of_gives_what_was_in_force_on_the_day(world: ScheduleWorld) -> None:
    one, two, three = three_published(world)
    world.certify(one, kind="baseline", at=datetime(2026, 10, 10, 9, tzinfo=UTC))
    world.certify(two, kind="update", at=datetime(2026, 10, 12, 9, tzinfo=UTC))
    world.certify(three, kind="update", at=datetime(2026, 10, 15, 23, 59, 59, tzinfo=UTC))

    def in_force(day: str) -> list[tuple[str, int]]:
        return numbers(read(world, certified.certified_list, as_of=day))

    assert in_force("2026-10-12") == [("baseline", 1), ("update", 2)]  # the day of C2
    assert in_force("2026-10-14") == [("baseline", 1), ("update", 2)]  # the day before C3
    assert in_force("2026-10-15") == [("baseline", 1), ("update", 3)]  # the end of C3's day
    assert in_force("2026-10-09") == []  # a day before C1: empty, not an error
    with pytest.raises(ValueError):
        read(world, certified.certified_list, as_of="2026-02-30")


# --- the header ------------------------------------------------------------------------------


def test_the_header_carries_the_snapshot_facts_and_the_paths(world: ScheduleWorld) -> None:
    _, two = published_pair(world)
    world.certify(two, note="for tender")
    header = read(world, certified.certified_header, "MAIN", 1)
    snapshot = world.snapshot(two)
    assert header.data_date == snapshot.data_date
    assert header.source_sha256 == snapshot.source_sha256
    assert header.typed_sha256 == snapshot.typed_sha256
    assert header.source_name == snapshot.source_name
    assert (header.activity_count, header.relationship_count) == (
        snapshot.activity_count,
        snapshot.relationship_count,
    )
    assert (header.p6_version, header.p6_project) == (snapshot.p6_version, snapshot.p6_project)
    assert header.note == "for tender" and header.snapshot_number == snapshot.number
    assert header.activities_path == "/projects/P123/certified-schedules/MAIN/1/activities"
    assert header.relationships_path == "/projects/P123/certified-schedules/MAIN/1/relationships"


# --- activities --------------------------------------------------------------------------------


def test_every_activity_column_comes_from_the_typed_rows(world: ScheduleWorld) -> None:
    _, two = published_pair(world)
    world.certify(two)
    table = read(world, certified.certified_activities, "MAIN", 1, limit=1000)
    activities = {a.activity_id: a for a in typed(world, registry.activities, two)}
    day_hours = typed(world, registry.day_hours, two)
    assert table.total == len(activities) == len(table.rows)
    assert table.header.schedule == "MAIN" and table.next_offset is None
    assert any(a.remaining_duration_hr is not None for a in activities.values())
    for out in table.rows:
        a = activities[out.activity_id]
        assert (out.name, out.wbs_id, out.wbs_path, out.calendar_id, out.status) == (
            a.name,
            a.wbs_id,
            a.wbs_path,
            a.calendar_id,
            a.status,
        )
        assert (out.target_start, out.target_finish, out.early_start) == (
            a.target_start,
            a.target_finish,
            a.early_start,
        )
        assert (out.early_finish, out.actual_start, out.actual_finish, out.critical) == (
            a.early_finish,
            a.actual_start,
            a.actual_finish,
            a.critical,
        )
        assert out.percent_complete == a.percent_complete
        # The days rule: the calendar's hours per day, 8 when the calendar is unknown.
        day_hr = day_hours.get(a.calendar_id) or 8.0
        expected_remaining = (
            None if a.remaining_duration_hr is None else round(a.remaining_duration_hr / day_hr, 2)
        )
        assert out.remaining_duration_days == expected_remaining
    assert any(out.remaining_duration_days is not None for out in table.rows)
    assert any(out.calendar_name is not None for out in table.rows)


def test_days_are_the_float_trend_days(world: ScheduleWorld) -> None:
    _, two = published_pair(world)
    world.certify(two)
    table = read(world, certified.certified_activities, "MAIN", 1, limit=1000)
    row = next(r for r in table.rows if r.activity_id == "A1230")
    trend = read(world, views.float_trend, "MAIN", "A1230")
    assert row.total_float_days == trend[-1].total_float_days == 4.0
    for out in table.rows[:10]:
        points = read(world, views.float_trend, "MAIN", out.activity_id)
        assert out.total_float_days == points[-1].total_float_days


def test_an_activity_without_a_known_calendar_uses_eight_hours(world: ScheduleWorld) -> None:
    _, two = published_pair(world)
    world.certify(two)
    execute(
        world,
        f"UPDATE {ACTIVITY_TABLE} SET calendar_id = 'NO-SUCH-CAL' "
        "WHERE snapshot_id = :id AND activity_id = 'A1230'",
        id=two,
    )
    table = read(world, certified.certified_activities, "MAIN", 1, limit=1000)
    row = next(r for r in table.rows if r.activity_id == "A1230")
    hours = typed(world, registry.activities, two)
    total = next(a.total_float_hr for a in hours if a.activity_id == "A1230")
    assert total is not None
    assert row.calendar_name is None
    assert row.total_float_days == round(total / 8.0, 2)
    trend = read(world, views.float_trend, "MAIN", "A1230")
    assert row.total_float_days == trend[-1].total_float_days


def test_paging_by_next_offset_visits_every_activity_once(world: ScheduleWorld) -> None:
    _, two = published_pair(world)
    world.certify(two)
    expected = [a.activity_id for a in typed(world, registry.activities, two)]
    seen: list[str] = []
    offset: int | None = 0
    last = None
    while offset is not None:
        last = read(world, certified.certified_activities, "MAIN", 1, limit=5, offset=offset)
        seen.extend(r.activity_id for r in last.rows)
        offset = last.next_offset
    assert seen == expected
    assert last is not None and last.next_offset is None
    with pytest.raises(ValueError):
        read(world, certified.certified_activities, "MAIN", 1, limit=certified.MAX_ROWS + 1)
    with pytest.raises(ValueError):
        read(world, certified.certified_activities, "MAIN", 1, offset=-1)


# --- relationships ----------------------------------------------------------------------------


def test_relationships_keep_their_file_order_and_lag_in_hours(world: ScheduleWorld) -> None:
    _, two = published_pair(world)
    world.certify(two)
    table = read(world, certified.certified_relationships, "MAIN", 1, limit=1000)
    expected = typed(world, registry.relationships, two)
    assert table.total == len(expected) == len(table.rows)
    for out, row in zip(table.rows, expected, strict=True):
        assert (out.pred_activity_id, out.succ_activity_id, out.relationship_type) == (
            row.pred_activity_id,
            row.succ_activity_id,
            row.relationship_type,
        )
        assert out.lag_hours == row.lag_hr
    seen: list[str] = []
    offset: int | None = 0
    while offset is not None:
        page = read(world, certified.certified_relationships, "MAIN", 1, limit=7, offset=offset)
        seen.extend(f"{r.pred_activity_id}>{r.succ_activity_id}" for r in page.rows)
        offset = page.next_offset
    assert seen == [f"{r.pred_activity_id}>{r.succ_activity_id}" for r in expected]


# --- the twin: one answer for missing, other-project and unknown ------------------------------


def test_missing_other_project_and_unknown_certifications_give_one_message(
    world: ScheduleWorld,
) -> None:
    _, two = published_pair(world)
    world.certify(two)
    calls = [
        lambda: read(world, certified.certified_header, "NOPE", 1),
        lambda: read(world, certified.certified_header, "MAIN", 9),
        lambda: read_in(world, OTHER_SCOPE, certified.certified_header, "MAIN", 1),
        lambda: read(world, certified.certified_activities, "NOPE", 1),
        lambda: read(world, certified.certified_activities, "MAIN", 9),
        lambda: read_in(world, OTHER_SCOPE, certified.certified_activities, "MAIN", 1),
        lambda: read(world, certified.certified_relationships, "NOPE", 1),
        lambda: read(world, certified.certified_relationships, "MAIN", 9),
        lambda: read_in(world, OTHER_SCOPE, certified.certified_relationships, "MAIN", 1),
        lambda: read(world, certified.certified_list, schedule="NOPE"),
        lambda: read_in(world, OTHER_SCOPE, certified.certified_list, schedule="MAIN"),
    ]
    for call in calls:
        with pytest.raises(ScheduleNotFoundError) as info:
            call()
        assert str(info.value) == NOT_FOUND == "no such certified schedule"


def test_another_project_never_sees_these_certifications(world: ScheduleWorld) -> None:
    _, two = published_pair(world)
    world.certify(two)
    assert read(world, certified.certified_list, status="all").total == 1
    assert read_in(world, OTHER_SCOPE, certified.certified_list, status="all").rows == []


# --- rows missing after a restore -------------------------------------------------------------


def test_typed_rows_missing_after_a_restore_are_an_error_not_an_empty_page(
    world: ScheduleWorld,
) -> None:
    _, two = published_pair(world)
    world.certify(two)
    execute(world, f"DELETE FROM {ACTIVITY_TABLE} WHERE snapshot_id = :id", id=two)
    execute(world, f"DELETE FROM {RELATIONSHIP_TABLE} WHERE snapshot_id = :id", id=two)
    with pytest.raises(TypedRowsMissingError):
        read(world, certified.certified_activities, "MAIN", 1)
    with pytest.raises(TypedRowsMissingError):
        read(world, certified.certified_relationships, "MAIN", 1)


# --- the field names are the CSV columns -------------------------------------------------------


def test_the_row_models_have_exactly_the_csv_columns() -> None:
    assert tuple(certified.ActivityRowOut.model_fields) == certified_csv.ACTIVITY_COLUMNS
    assert tuple(certified.RelationshipRowOut.model_fields) == certified_csv.RELATIONSHIP_COLUMNS
