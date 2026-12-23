"""Revalidate and resume end at a shift of the site's clock, here America/Vancouver, three hours
behind the default (P2-SITEFORMS-S12). July moments: the offset is UTC-7."""

from __future__ import annotations

from datetime import UTC, datetime

from tl_testkit.permits.permit_world import World

SITE_ZONE = "America/Vancouver"


def utc(day: int, hour: int) -> datetime:
    return datetime(2027, 7, day, hour, tzinfo=UTC)


def until(world: World, permit: str) -> datetime:
    value = world.row(permit)["valid_until"]
    found = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    return found if found.tzinfo else found.replace(tzinfo=UTC)


def issued(world: World) -> str:
    world.at = utc(15, 15)  # 08:00 on the site: the day shift ends 18:00 there
    permit = world.active(needed_from="2027-07-15", needed_until="2027-07-20")
    assert until(world, permit) == utc(16, 1)
    return permit


def test_revalidate_moves_to_the_end_of_the_next_site_shift(world: World) -> None:
    permit = issued(world)
    world.call("pam", "RevalidatePermit", permit=permit)
    assert until(world, permit) == utc(16, 13)  # 06:00 on the site


def test_resume_ends_with_the_site_shift_that_holds_the_moment(world: World) -> None:
    permit = issued(world)
    world.call("pam", "SuspendPermit", permit=permit, reason="wind")
    world.at = utc(16, 14)  # 07:00 on the site, the next day
    world.call("pam", "ResumePermit", permit=permit)
    assert until(world, permit) == utc(17, 1)
