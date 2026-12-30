"""What day and which shift it is on a site: the project's wall clock (setting
``project.time_zone``; P2-SITEFORMS-S12). Stored times stay UTC; only the working out of a day or
a shift uses the zone. The clock is a parameter: nothing here reads it. Which zone is in force is
the answer of the settings door, as for every other project setting.

No access check: a setting is read for a project the caller already asks about, and a project with
no value of its own answers as one that does not exist.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from typing import Final
from zoneinfo import ZoneInfo

from sqlalchemy import Connection

from tl_core.settings.layers import project_of_scope
from tl_core.settings.resolver import value_of

KEY_TIME_ZONE: Final = "project.time_zone"
#: The default of the setting (``schema/settings/platform.yaml``; a test holds them equal).
DEFAULT_ZONE: Final = "America/Toronto"


def zone_of(conn: Connection, scope: str) -> ZoneInfo:
    """The zone of the project of ``scope`` (``company``: the company's)."""
    return ZoneInfo(str(value_of(conn, KEY_TIME_ZONE, project=project_of_scope(scope))))


def site_now(conn: Connection, scope: str, now: datetime) -> datetime:
    """``now``, an aware time, on the site's wall clock."""
    if now.utcoffset() is None:
        raise ValueError("now must be a timezone-aware datetime")
    return now.astimezone(zone_of(conn, scope))


def site_day(conn: Connection, scope: str, now: datetime) -> date:
    """The calendar day on the site at ``now``."""
    return site_now(conn, scope, now).date()


def site_day_then(conn: Connection, scope: str, moment: datetime) -> date:
    """The calendar day on the site at a past ``moment``, in the zone that was in force then: a
    later change of the setting (it cannot be backdated) does not move a day that is over."""
    if moment.utcoffset() is None:
        raise ValueError("moment must be a timezone-aware datetime")
    zone = value_of(conn, KEY_TIME_ZONE, project=project_of_scope(scope), at=moment)
    return moment.astimezone(ZoneInfo(str(zone))).date()


def day_end(conn: Connection, scope: str, day: date) -> datetime:
    """The midnight that ends ``day`` on the site, in UTC."""
    after = datetime.combine(day + timedelta(days=1), time.min, zone_of(conn, scope))
    return after.astimezone(UTC)


def wall_block(
    at: datetime, block: Callable[[datetime], tuple[datetime, datetime]]
) -> tuple[datetime, datetime]:
    """The ``[start, end)``, in UTC, of the block of wall-clock time that holds ``at``.

    ``at`` is aware and in the zone whose wall clock counts. ``block`` is the rule on a clock that
    never changes: it takes a wall time (labelled UTC) and returns the block around it. Each
    boundary keeps its wall time; a time that occurs twice is the first of them, and one the clock
    skips moves forward by the skip. Neighbouring blocks share a boundary, so there is no gap and
    no overlap, and a block the skip leaves empty holds nothing.
    """
    zone, moment = at.tzinfo, at.astimezone(UTC)
    wall = at.replace(tzinfo=UTC, fold=0)
    while True:
        begin, end = block(wall)
        start, stop = (b.replace(tzinfo=zone).astimezone(UTC) for b in (begin, end))
        if stop <= moment:
            wall = end
        elif moment < start:
            wall = begin - timedelta(microseconds=1)
        else:
            return start, stop


__all__ = [
    "DEFAULT_ZONE",
    "KEY_TIME_ZONE",
    "day_end",
    "site_day",
    "site_day_then",
    "site_now",
    "wall_block",
    "zone_of",
]
