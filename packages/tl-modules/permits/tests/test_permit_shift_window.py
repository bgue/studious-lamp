"""A permit ends with the shift asked for (P2-SITEFORMS-S13): a date in the window names the shifts
that start on that day on the site's clock, and a one-day window is one shift that no command
extends. Moments are exact and injected, on the default zone (America/Toronto)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core import sitetime
from tl_core.auth.errors import ForbiddenError
from tl_core.settings.service import set_setting
from tl_mod_permits.actions import permit_actions
from tl_mod_permits.errors import PermitRuleError, StaleVersionError
from tl_mod_permits.form_source import PermitFormSource
from tl_mod_permits.handlers.permit import MSG_NOT_STARTED, MSG_SELF_ISSUE, MSG_WINDOW_OVER
from tl_mod_permits.shifts import shift_bounds, window_end
from tl_testkit.permits.permit_world import SCOPE, World

SITE_ZONE = None  # the default, not the UTC of the other permit tests
ONE_SHIFT = "the permit was asked for one shift or one day; request a new one"
MINUTE = timedelta(minutes=1)


def utc(month: int, day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2027, month, day, hour, minute, tzinfo=UTC)


def put(world: World, key: str, value: Any, layer: str = SCOPE) -> None:
    with open_uow(world.db) as uow:
        set_setting(
            uow, key=key, layer=layer, value=value, actor="user:sue", source="test", reason="t"
        )


def until(world: World, permit: str) -> datetime:
    value = world.row(permit)["valid_until"]
    found = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    return found if found.tzinfo else found.replace(tzinfo=UTC)


def offered_day(world: World, at: datetime, choice: str = "this_shift") -> str:
    """The date the request form asked at ``at`` puts on both ends of the window."""
    viewer = cf.Viewer(actor="user:rob", level=0, account="user:rob")
    with open_uow(world.db, readonly=True) as uow:
        found = PermitFormSource().raise_binding(uow.conn(), SCOPE, "general", viewer, at)
    assert found is not None
    first, last = found.fixed_args["_context"]["window"][choice]
    assert first == last
    return str(first)


def one_shift(world: World, at: datetime) -> str:
    """A permit asked for "this shift" at ``at`` and issued then."""
    world.at = at
    day = offered_day(world, at)
    return world.active(needed_from=day, needed_until=day)


def refused(world: World, who: str, name: str, **fields: Any) -> str:
    with pytest.raises(PermitRuleError) as caught:
        world.call(who, name, **fields)
    return str(caught.value)


def test_a_night_permit_asked_in_the_evening_runs_to_six(world: World) -> None:
    permit = one_shift(world, utc(1, 16, 0, 30))  # 19:30 Jan 15 on the site
    assert world.row(permit)["needed_until"] is not None
    assert str(world.row(permit)["needed_until"]) == "2027-01-15"
    assert until(world, permit) == utc(1, 16, 11)
    for at in (utc(1, 16, 10, 59), utc(1, 16, 11)):
        world.at = at
        assert refused(world, "rob", "RevalidatePermit", permit=permit) == ONE_SHIFT
        assert until(world, permit) == utc(1, 16, 11)


def test_resume_keeps_the_end_and_is_refused_at_the_end(world: World) -> None:
    permit = one_shift(world, utc(1, 16, 0, 30))
    world.at = utc(1, 16, 10, 59)
    world.call("uma", "SuspendPermit", permit=permit, reason="wind")
    world.call("pam", "ResumePermit", permit=permit)
    assert until(world, permit) == utc(1, 16, 11)
    world.call("uma", "SuspendPermit", permit=permit, reason="wind")
    world.at = utc(1, 16, 11)
    assert refused(world, "pam", "ResumePermit", permit=permit) == MSG_WINDOW_OVER
    assert until(world, permit) == utc(1, 16, 11)


def test_resume_of_one_shift_never_moves_the_end_when_the_shift_setting_grows(
    world: World,
) -> None:
    permit = one_shift(world, utc(1, 16, 0, 30))
    put(world, "permits.shift_start", "08:00")  # the night would now end 08:00, 13:00Z
    world.at = utc(1, 16, 10)
    world.call("uma", "SuspendPermit", permit=permit, reason="wind")
    world.call("pam", "ResumePermit", permit=permit)
    assert until(world, permit) == utc(1, 16, 11)


def test_resume_of_one_shift_with_no_end_is_refused(world: World) -> None:
    permit = one_shift(world, utc(1, 16, 0, 30))
    world.call("uma", "SuspendPermit", permit=permit, reason="wind")
    with open_uow(world.db) as uow:  # no event makes such a row; the guard is for one that did
        uow.conn().execute(
            text("UPDATE cur_permits_permit SET valid_until = NULL WHERE id = :i"), {"i": permit}
        )
    assert refused(world, "pam", "ResumePermit", permit=permit) == MSG_WINDOW_OVER


def test_the_party_rule_comes_before_the_one_shift_refusal(world: World) -> None:
    permit = one_shift(world, utc(1, 16, 0, 30))
    with pytest.raises(ForbiddenError):
        world.call("uma", "RevalidatePermit", permit=permit)


def test_a_request_at_two_in_the_morning_is_for_the_night_that_began(world: World) -> None:
    world.at = utc(1, 16, 7)  # 02:00 Jan 16 on the site
    day = offered_day(world, world.at)
    assert day == "2027-01-15"
    permit = world.approved(needed_from=day, needed_until=day)
    world.at = utc(1, 16, 12)  # 07:00: that night has ended
    with pytest.raises(PermitRuleError) as caught:
        world.issue(permit)
    assert str(caught.value) == MSG_WINDOW_OVER
    assert world.state(permit) == "Approved"


@pytest.mark.parametrize(
    ("at", "ends"),
    [
        (utc(7, 15, 23, 30), utc(7, 16, 10)),  # summer
        (utc(3, 14, 0, 30), utc(3, 14, 10)),  # 19:30 Mar 13: the clocks go forward that night
        (utc(11, 6, 23, 30), utc(11, 7, 11)),  # 19:30 Nov 6: the clocks go back that night
    ],
)
def test_the_night_ends_at_six_on_the_wall(world: World, at: datetime, ends: datetime) -> None:
    permit = one_shift(world, at)
    assert until(world, permit) == ends


def test_a_day_shift_permit_ends_at_six_in_the_evening_and_is_not_extended(world: World) -> None:
    permit = one_shift(world, utc(1, 15, 12))  # 07:00 Jan 15
    assert until(world, permit) == utc(1, 15, 23)
    world.at = utc(1, 15, 22)
    assert refused(world, "rob", "RevalidatePermit", permit=permit) == ONE_SHIFT


def test_another_zone_has_its_own_night(world: World) -> None:
    put(world, "project.time_zone", "America/Vancouver")
    permit = one_shift(world, utc(7, 16, 2, 30))  # 19:30 Jul 15 in Vancouver
    assert until(world, permit) == utc(7, 16, 13)


def test_a_two_day_window_is_revalidated_to_its_last_shift_and_no_further(world: World) -> None:
    world.at = utc(1, 15, 12)  # 07:00 Jan 15
    permit = world.active(needed_from="2027-01-15", needed_until="2027-01-16")
    assert until(world, permit) == utc(1, 15, 23)
    for at, ends in (
        (utc(1, 15, 22), utc(1, 16, 11)),
        (utc(1, 16, 10), utc(1, 16, 23)),
        (utc(1, 16, 22), utc(1, 17, 11)),
        (utc(1, 17, 10), utc(1, 17, 11)),  # inside the last shift: the end does not move
    ):
        world.at = at
        world.call("rob", "RevalidatePermit", permit=permit)
        assert until(world, permit) == ends
    world.at = utc(1, 17, 11)
    assert refused(world, "rob", "RevalidatePermit", permit=permit) == MSG_WINDOW_OVER
    assert until(world, permit) == utc(1, 17, 11)


@pytest.mark.parametrize(
    ("start", "hours", "ends"),
    [
        ("06:00", 12, utc(1, 16, 11)),
        ("06:00", 8, utc(1, 16, 11)),  # 22:00 to 06:00
        ("06:00", 24, utc(1, 16, 11)),
        ("07:00", 8, utc(1, 16, 12)),  # 23:00 to 07:00
        ("14:00", 8, utc(1, 16, 11)),  # 22:00 to 06:00
        ("18:00", 12, utc(1, 16, 11)),
        ("00:00", 8, utc(1, 16, 5)),  # midnight
        ("00:00", 12, utc(1, 16, 5)),
        ("00:00", 24, utc(1, 16, 5)),
        ("23:30", 12, utc(1, 16, 16, 30)),  # 23:30 to 11:30
    ],
)
def test_the_window_ends_with_the_last_shift_that_starts_on_the_day(
    world: World, start: str, hours: int, ends: datetime
) -> None:
    put(world, "permits.shift_start", start)
    put(world, "permits.shift_hours", hours)
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        found = window_end(conn, SCOPE, date(2027, 1, 15))
        last = shift_bounds(conn, SCOPE, found - MINUTE)[0]
        after = shift_bounds(conn, SCOPE, found)[0]
        assert sitetime.site_day(conn, SCOPE, last) == date(2027, 1, 15)
        assert sitetime.site_day(conn, SCOPE, after) == date(2027, 1, 16)
    assert found == ends and after == ends


@pytest.mark.parametrize(
    ("start", "hours", "at", "day"),
    [
        ("00:00", 8, utc(1, 16, 5, 30), "2027-01-16"),  # 00:30 site
        ("00:00", 24, utc(1, 16, 4, 30), "2027-01-15"),  # 23:30 site
        ("06:00", 24, utc(1, 16, 7), "2027-01-15"),  # 02:00 site
        ("06:00", 8, utc(1, 16, 7), "2027-01-15"),  # 02:00 site: the 22:00 shift
    ],
)
def test_this_shift_is_the_day_the_shift_started(
    world: World, start: str, hours: int, at: datetime, day: str
) -> None:
    put(world, "permits.shift_start", start)
    put(world, "permits.shift_hours", hours)
    assert offered_day(world, at) == day


@pytest.mark.parametrize(("last", "offers"), [("2027-01-15", False), ("2027-01-16", True)])
def test_revalidate_is_offered_only_for_a_window_of_several_days(
    world: World, last: str, offers: bool
) -> None:
    world.at = utc(1, 15, 12)
    permit = world.active(needed_from="2027-01-15", needed_until=last)
    with open_uow(world.db, readonly=True) as uow:
        found = permit_actions(uow.conn(), permit, lambda _level: True, actor="user:rob")
    commands = [offer.command for offer in found]
    assert ("RevalidatePermit" in commands) is offers
    assert "SuspendPermit" in commands


def test_the_site_zone_of_these_tests_is_the_default(world: World) -> None:
    with open_uow(world.db, readonly=True) as uow:
        assert sitetime.zone_of(uow.conn(), SCOPE) == ZoneInfo("America/Toronto")


def not_started(world: World, permit: str) -> None:
    """The issue is refused at ``world.at`` because the asked shift has not started."""
    events = world.count()
    with pytest.raises(PermitRuleError) as caught:
        world.issue(permit)
    assert str(caught.value) == MSG_NOT_STARTED
    assert world.state(permit) == "Approved" and world.count() == events


@pytest.mark.parametrize(
    ("asked", "day", "starts", "ends"),
    [
        (utc(1, 16, 0, 30), "2027-01-16", utc(1, 16, 11), utc(1, 16, 23)),
        (utc(3, 14, 0, 30), "2027-03-14", utc(3, 14, 10), utc(3, 14, 22)),  # clocks forward
        (utc(11, 6, 23, 30), "2027-11-07", utc(11, 7, 11), utc(11, 7, 23)),  # clocks back
    ],
)
def test_next_shift_is_not_issued_before_it_starts(
    world: World, asked: datetime, day: str, starts: datetime, ends: datetime
) -> None:
    world.at = asked  # 19:30: "next shift" is the day shift from 06:00
    assert offered_day(world, asked, "next_shift") == day
    permit = world.approved(needed_from=day, needed_until=day)
    for early in (asked + 15 * MINUTE, starts - MINUTE):
        world.at = early
        not_started(world, permit)
    world.at = starts
    world.issue(permit)
    assert until(world, permit) == ends


def test_a_window_that_began_earlier_is_issued(world: World) -> None:
    world.at = utc(1, 15, 12)
    permit = world.active(needed_from="2027-01-10", needed_until="2027-01-20")
    assert until(world, permit) == utc(1, 15, 23)


def test_a_two_day_window_is_not_issued_before_its_first_shift(world: World) -> None:
    world.at = utc(1, 16, 10, 59)  # 05:59 Jan 16
    permit = world.approved(needed_from="2027-01-16", needed_until="2027-01-17")
    not_started(world, permit)
    world.at = utc(1, 16, 11)
    world.issue(permit)
    assert until(world, permit) == utc(1, 16, 23)


def test_with_shifts_from_midnight_a_day_starts_at_midnight(world: World) -> None:
    put(world, "permits.shift_start", "00:00")
    world.at = utc(1, 16, 4, 59)  # 23:59 Jan 15
    permit = world.approved(needed_from="2027-01-16", needed_until="2027-01-16")
    not_started(world, permit)
    world.at = utc(1, 16, 5)
    world.issue(permit)
    assert until(world, permit) == utc(1, 16, 17)


def test_self_issue_is_refused_before_the_start_is_looked_at(world: World) -> None:
    world.at = utc(1, 15, 12)
    permit = world.request("sue", needed_from="2027-01-16", needed_until="2027-01-16")
    world.call("pam", "ApprovePermit", permit=permit)
    with pytest.raises(ForbiddenError) as caught:
        world.issue(permit, who="sue")
    assert str(caught.value) == MSG_SELF_ISSUE


def test_a_stale_version_is_refused_before_the_start_is_looked_at(world: World) -> None:
    world.at = utc(1, 15, 12)
    permit = world.approved(needed_from="2027-01-16", needed_until="2027-01-16")
    with pytest.raises(StaleVersionError):
        world.issue(permit, expected_version=1)
