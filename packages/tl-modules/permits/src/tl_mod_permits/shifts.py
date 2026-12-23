"""The shift a moment falls in, read from the project's settings (``permits.shift_start``,
``permits.shift_hours``) on the site's wall clock (``tl_core.sitetime``). One place for the
handlers (issue, sign-on) and the form source (who has signed on this shift), so the two cannot
read it differently. The clock is a parameter.

A date in a permit's window names the shifts that start on that day on the site's clock, so the
window ends with the last of them (``window_end``), which may be the next morning."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import Connection
from tl_core import sitetime
from tl_core.settings.layers import project_of_scope
from tl_core.settings.resolver import value_of

from tl_mod_permits import rules

SHIFT_START = "permits.shift_start"
SHIFT_HOURS = "permits.shift_hours"


def shift_bounds(conn: Connection, scope: str, at: datetime) -> tuple[datetime, datetime]:
    """The ``[start, end)``, in UTC, of the shift of ``scope``'s project that contains ``at``."""
    project = project_of_scope(scope)
    start = str(value_of(conn, SHIFT_START, project=project))
    hours = int(value_of(conn, SHIFT_HOURS, project=project))
    return sitetime.wall_block(
        sitetime.site_now(conn, scope, at),
        lambda wall: (rules.shift_begin(wall, start, hours), rules.shift_end(wall, start, hours)),
    )


def window_end(conn: Connection, scope: str, day: date) -> datetime:
    """The end, in UTC, of the last shift that starts on ``day`` on the site of ``scope``."""
    midnight = sitetime.day_end(conn, scope, day)
    return shift_bounds(conn, scope, midnight - timedelta(microseconds=1))[1]


__all__ = ["SHIFT_HOURS", "SHIFT_START", "shift_bounds", "window_end"]
