"""The permit shift is the shift on the site's wall clock (P2-SITEFORMS-S12). Moments are exact
and injected; a shift starts 06:00 and lasts 12 hours unless a test says otherwise."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from tl_adapters.db import open_uow, rebuild_projections
from tl_core import confidentiality as cf
from tl_core.settings.service import set_setting
from tl_mod_permits.form_source import PermitFormSource
from tl_mod_permits.shifts import shift_bounds
from tl_testkit.permits.permit_world import SCOPE, World, stage_pin

TORONTO = ZoneInfo("America/Toronto")
SITE_ZONE = None  # the default, not the UTC of the other permit tests


def utc(month: int, day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2027, month, day, hour, minute, tzinfo=UTC)


def put(world: World, key: str, value: Any, layer: str = SCOPE) -> None:
    with open_uow(world.db) as uow:
        set_setting(
            uow, key=key, layer=layer, value=value, actor="user:sue", source="test", reason="t"
        )


def bounds(world: World, at: datetime, scope: str = SCOPE) -> tuple[datetime, datetime]:
    with open_uow(world.db, readonly=True) as uow:
        return shift_bounds(uow.conn(), scope, at)


def test_the_shift_starts_at_six_on_the_site(world: World) -> None:
    night = bounds(world, utc(1, 15, 10, 59))  # 05:59 Toronto
    day = bounds(world, utc(1, 15, 11, 1))  # 06:01 Toronto
    assert night == (utc(1, 14, 23), utc(1, 15, 11))
    assert day == (utc(1, 15, 11), utc(1, 15, 23))
    assert all(moment.utcoffset() == timedelta(0) for moment in (*night, *day))


def test_another_project_has_its_own_shift(world: World) -> None:
    put(world, "project.time_zone", "America/Vancouver", "project:P124")
    at = utc(1, 15, 12)  # 07:00 Toronto, 04:00 Vancouver
    assert bounds(world, at)[0] == utc(1, 15, 11)
    evening = datetime(2027, 1, 14, 18, tzinfo=ZoneInfo("America/Vancouver"))  # the tz database's
    assert bounds(world, at, "project:P124")[0] == evening.astimezone(UTC)


@pytest.mark.parametrize("start", ["00:00", "01:00", "01:30", "02:00", "02:30", "03:15", "06:00"])
@pytest.mark.parametrize("hours", [4, 5, 12, 23, 24])
@pytest.mark.parametrize("change", [date(2027, 3, 14), date(2027, 11, 7)])
def test_both_clock_changes_leave_no_gap_and_no_overlap(
    world: World, start: str, hours: int, change: date
) -> None:
    """Every quarter hour of three days around a change is inside its shift; the next shift
    starts where the last ended; each boundary that exists on the wall is the wall time."""
    put(world, "permits.shift_start", start)
    put(world, "permits.shift_hours", hours)
    first = datetime.combine(change - timedelta(days=1), datetime.min.time(), UTC)
    seen: list[tuple[datetime, datetime]] = []
    with open_uow(world.db, readonly=True) as uow:
        for i in range(3 * 24 * 4):
            moment = first + timedelta(minutes=15 * i)
            begin, end = shift_bounds(uow.conn(), SCOPE, moment)
            assert begin <= moment < end, (moment, begin, end)
            if not seen or seen[-1] != (begin, end):
                if seen:
                    assert begin == seen[-1][1], (moment, seen[-1], begin)
                seen.append((begin, end))
    origin = int(start[:2]) * 60 + int(start[3:])
    for begin, _ in seen:
        wall = begin.astimezone(TORONTO)
        minutes = (wall.hour * 60 + wall.minute - origin) % 1440
        skipped = wall.date() == date(2027, 3, 14) and wall.hour == 3
        assert skipped or minutes % (hours * 60) == 0, wall


def test_the_change_night_is_an_hour_shorter_or_longer(world: World) -> None:
    spring = bounds(world, utc(3, 14, 6))  # the night of the change: 18:00 to 06:00 on the wall
    fall = bounds(world, utc(11, 7, 6))
    assert spring[1] - spring[0] == timedelta(hours=11)
    assert fall[1] - fall[0] == timedelta(hours=13)


def test_a_permit_issued_ends_with_the_site_shift_and_keeps_that_end(world: World) -> None:
    world.at = utc(1, 15, 11, 30)  # 06:30 Toronto
    permit = world.active(needed_from="2027-01-15", needed_until="2027-01-20")
    assert str(world.row(permit)["valid_until"]).startswith("2027-01-15")
    assert _until(world, permit) == utc(1, 15, 23)
    put(world, "project.time_zone", "America/Vancouver")
    put(world, "permits.shift_start", "09:00")
    before = world.row(permit)
    rebuild_projections(world.db)
    assert world.row(permit) == before  # replay reads the event, never the setting
    assert _until(world, permit) == utc(1, 15, 23)


def _until(world: World, permit: str) -> datetime:
    value = world.row(permit)["valid_until"]
    found = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    return found if found.tzinfo else found.replace(tzinfo=UTC)


def test_the_window_ends_with_the_last_shift_that_starts_on_its_day(world: World) -> None:
    """19:30 Toronto on the last day needed: the night shift runs to 06:00 the next morning."""
    world.at = utc(1, 16, 0, 30)
    permit = world.active(needed_from="2027-01-15", needed_until="2027-01-15")
    assert _until(world, permit) == utc(1, 16, 11)


def test_a_sign_on_counts_for_the_site_shift(world: World) -> None:
    world.at = utc(1, 15, 12)  # 07:00 on the site: the day shift runs 11:00Z to 23:00Z
    permit = world.active(needed_from="2027-01-15", needed_until="2027-01-20")
    pin = stage_pin(world.provider, "sign_on", "general")
    answers = [{"q": "note", "value": "ready", "note": None}]
    world.call("uma", "SignOnPermit", permit=permit, form_pin=pin, answers=answers)
    stored = world.scalar(
        "SELECT payload FROM events WHERE stream_id = :i AND event_type = 'Permit.SignedOn'",
        i=permit,
    )
    found = stored if isinstance(stored, dict) else json.loads(stored)
    assert str(found["shift"]).startswith("2027-01-15T11:00:00")
    viewer = cf.Viewer(actor="user:uma", level=0, account="user:uma")
    with open_uow(world.db, readonly=True) as uow:  # 13:30 on the site: the same shift
        later = PermitFormSource().stage_binding(
            uow.conn(), permit, "sign_on", viewer, utc(1, 15, 18, 30)
        )
    assert later is not None and later.reason == "already_signed_on"


@pytest.mark.parametrize(
    ("now", "this_shift", "next_shift"),
    [
        (utc(1, 15, 0, 30), "2027-01-14", "2027-01-15"),  # 19:30: the night ends next morning
        (utc(1, 15, 12, 0), "2027-01-15", "2027-01-15"),  # 07:00: the day shift ends today
        (utc(1, 16, 3, 0), "2027-01-15", "2027-01-16"),  # 22:00
    ],
)
def test_the_request_form_offers_site_days(
    world: World, now: datetime, this_shift: str, next_shift: str
) -> None:
    viewer = cf.Viewer(actor="user:rob", level=0, account="user:rob")
    with open_uow(world.db, readonly=True) as uow:
        found = PermitFormSource().raise_binding(uow.conn(), SCOPE, "general", viewer, now)
    assert found is not None
    window = found.fixed_args["_context"]["window"]
    assert window == {
        "this_shift": [this_shift, this_shift],
        "next_shift": [next_shift, next_shift],
    }
