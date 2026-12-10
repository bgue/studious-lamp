"""The rules of a certified schedule: current, past, superseded by, in force on a day (pure)."""

from __future__ import annotations

import pytest
from tl_mod_schedule.certified_rules import current_numbers, in_force_on, status_of, superseded_by
from tl_mod_schedule.registry import CertificationRow


def row(number: int, kind: str, at: str) -> CertificationRow:
    return CertificationRow(
        id=f"id{number}", scope="project:P1", key=f"MAIN#C{number}", schedule_id="s",
        schedule_code="MAIN", number=number, snapshot_id=f"snap{number}", snapshot_number=number,
        kind=kind, note=None, certified_by="user:c", certified_at=at, data_date=None,
        source_sha256=None, typed_sha256=None,
    )  # fmt: skip


#: Three kinds over a month; baseline 1 and 4, update 2 and 5, recovery 3.
HISTORY = [
    row(1, "baseline", "2026-03-01T09:00:00.000000+00:00"),
    row(2, "update", "2026-03-05T09:00:00.000000+00:00"),
    row(3, "recovery", "2026-03-09T23:59:00.000000+00:00"),
    row(4, "baseline", "2026-03-12T00:00:00.000000+00:00"),
    row(5, "update", "2026-03-20T16:00:00.000000+00:00"),
]


def numbers(found: list[CertificationRow]) -> list[tuple[str, int]]:
    return [(r.kind, r.number) for r in found]


def test_current_numbers_is_the_highest_of_each_kind() -> None:
    assert current_numbers(HISTORY) == {"baseline": 4, "update": 5, "recovery": 3}
    assert current_numbers([]) == {}
    assert current_numbers(list(reversed(HISTORY))) == current_numbers(HISTORY)  # order is free


@pytest.mark.parametrize(
    ("number", "status"),
    [(1, "past"), (2, "past"), (3, "current"), (4, "current"), (5, "current")],
)
def test_status_of(number: int, status: str) -> None:
    assert status_of(HISTORY[number - 1], HISTORY) == status


@pytest.mark.parametrize(("number", "newer"), [(1, 4), (2, 5), (3, None), (4, None), (5, None)])
def test_superseded_by_is_the_next_higher_number_of_the_same_kind(
    number: int, newer: int | None
) -> None:
    assert superseded_by(HISTORY[number - 1], HISTORY) == newer


def test_superseded_by_takes_the_next_and_not_the_highest() -> None:
    rows = [*HISTORY, row(6, "baseline", "2026-04-01T09:00:00.000000+00:00")]
    assert superseded_by(rows[0], rows) == 4
    assert superseded_by(rows[3], rows) == 6
    assert status_of(rows[3], rows) == "past" and status_of(rows[5], rows) == "current"


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        ("2026-02-28", []),  # before the first
        ("2026-03-01", [("baseline", 1)]),  # on the day itself
        ("2026-03-05", [("baseline", 1), ("update", 2)]),
        ("2026-03-09", [("baseline", 1), ("recovery", 3), ("update", 2)]),  # 23:59 is in
        ("2026-03-11", [("baseline", 1), ("recovery", 3), ("update", 2)]),
        ("2026-03-12", [("baseline", 4), ("recovery", 3), ("update", 2)]),  # 00:00 is that day
        ("2026-03-19", [("baseline", 4), ("recovery", 3), ("update", 2)]),  # update 5 is after
        ("2026-03-20", [("baseline", 4), ("recovery", 3), ("update", 5)]),
        ("2027-01-01", [("baseline", 4), ("recovery", 3), ("update", 5)]),
    ],
)
def test_in_force_on_a_day(day: str, expected: list[tuple[str, int]]) -> None:
    assert numbers(in_force_on(HISTORY, day)) == expected


def test_the_end_of_the_day_is_in_and_the_next_midnight_is_out() -> None:
    rows = [
        row(1, "update", "2026-03-09T23:59:59.999999+00:00"),
        row(2, "update", "2026-03-10T00:00:00.000000+00:00"),
    ]
    assert numbers(in_force_on(rows, "2026-03-09")) == [("update", 1)]
    assert numbers(in_force_on(rows, "2026-03-10")) == [("update", 2)]


def test_a_stamp_in_another_offset_is_read_in_utc_by_date() -> None:
    late = row(1, "update", "2026-03-10T01:30:00.000000+03:00")  # 22:30 UTC on the 9th
    assert numbers(in_force_on([late], "2026-03-09")) == [("update", 1)]
    assert in_force_on([late], "2026-03-08") == []


def test_in_force_on_filters_by_kind() -> None:
    assert numbers(in_force_on(HISTORY, "2026-03-31", kind="update")) == [("update", 5)]
    assert in_force_on(HISTORY, "2026-03-31", kind="as-built") == []
    # a kind whose newer certification is after the day keeps the older one
    assert numbers(in_force_on(HISTORY, "2026-03-11", kind="baseline")) == [("baseline", 1)]


def test_in_force_on_nothing_is_nothing() -> None:
    assert in_force_on([], "2026-03-01") == []


@pytest.mark.parametrize(
    "day", ["2026-02-30", "2026-13-01", "2026-3-1", "20260301", "2026-W10-1", "", "tomorrow",
            "2026-03-01T10:00", "٢٠٢٦-٠٣-٠١"]
)  # fmt: skip
def test_a_day_that_is_not_a_date_raises(day: str) -> None:
    with pytest.raises(ValueError):
        in_force_on(HISTORY, day)
