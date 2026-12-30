"""The site day and the site clock (P2-SITEFORMS-S12): the project's zone, the clock injected."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import sitetime
from tl_core.channels.notify import send
from tl_core.services.errors import InvalidSettingValueError
from tl_core.settings.registry import get_definition
from tl_core.settings.service import reset_setting, set_setting

KEY = "project.time_zone"
VAN = "project:VAN"
TOR = "project:TOR"


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


def put(db: DbTarget, layer: str, value: Any) -> None:
    with open_uow(db) as uow:
        set_setting(
            uow, key=KEY, layer=layer, value=value, actor="user:ada", source="test", reason="t"
        )


def at(month: int, day: int, hour: int, minute: int = 0, year: int = 2027) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def day_of(db: DbTarget, scope: str, now: datetime) -> date:
    with open_uow(db, readonly=True) as uow:
        return sitetime.site_day(uow.conn(), scope, now)


def test_the_default_is_toronto_and_is_said_in_one_value(db: DbTarget) -> None:
    defn = get_definition(KEY)
    assert defn.default == sitetime.DEFAULT_ZONE == send.DEFAULT_ZONE == "America/Toronto"
    assert set(defn.scopes) == {"platform", "company", "project"} and defn.lockable
    with open_uow(db, readonly=True) as uow:
        assert sitetime.zone_of(uow.conn(), TOR) == ZoneInfo("America/Toronto")
        assert sitetime.zone_of(uow.conn(), "company") == ZoneInfo("America/Toronto")


@pytest.mark.parametrize(
    ("now", "day"),
    [
        (at(1, 15, 0, 30), date(2027, 1, 14)),  # winter: 19:30 the evening before
        (at(1, 15, 4, 59), date(2027, 1, 14)),
        (at(1, 15, 5, 0), date(2027, 1, 15)),
        (at(7, 15, 0, 30), date(2027, 7, 14)),  # summer: 20:30 the evening before
        (at(7, 15, 3, 59), date(2027, 7, 14)),
        (at(7, 15, 4, 0), date(2027, 7, 15)),
    ],
)
def test_the_site_day_is_the_day_on_the_wall(db: DbTarget, now: datetime, day: date) -> None:
    assert day_of(db, TOR, now) == day
    with open_uow(db, readonly=True) as uow:
        local = sitetime.site_now(uow.conn(), TOR, now)
    assert local == now and local.date() == day and local.tzinfo == ZoneInfo("America/Toronto")


def test_each_project_has_its_own_day(db: DbTarget) -> None:
    put(db, "project:VAN", "America/Vancouver")
    now = at(1, 15, 6, 0)  # 01:00 in Toronto, 22:00 the day before in Vancouver
    assert day_of(db, TOR, now) == date(2027, 1, 15)
    assert day_of(db, VAN, now) == date(2027, 1, 14)
    put(db, "company", "Europe/London")
    assert day_of(db, TOR, now) == date(2027, 1, 15) and day_of(db, VAN, now) == date(2027, 1, 14)
    with open_uow(db, readonly=True) as uow:
        assert sitetime.zone_of(uow.conn(), TOR).key == "Europe/London"
        assert sitetime.zone_of(uow.conn(), VAN).key == "America/Vancouver"


def test_a_project_with_no_value_and_one_that_does_not_exist_answer_alike(db: DbTarget) -> None:
    put(db, "project:VAN", "America/Vancouver")
    with open_uow(db, readonly=True) as uow:
        assert sitetime.zone_of(uow.conn(), TOR) == sitetime.zone_of(uow.conn(), "project:NOPE")


@pytest.mark.parametrize(
    "name", ["Mars/Olympus", "", "localtime", "Factory", "../etc/passwd", "america/toronto"]
)
def test_an_unknown_zone_is_refused_when_it_is_set(db: DbTarget, name: str) -> None:
    with pytest.raises(InvalidSettingValueError) as caught:
        put(db, "project:TOR", name)
    assert "is not a time zone name" in str(caught.value)
    with open_uow(db, readonly=True) as uow:
        assert uow.conn().execute(text("SELECT count(*) FROM events")).scalar_one() == 0


def test_a_reset_goes_back_to_the_default(db: DbTarget) -> None:
    put(db, "project:TOR", "UTC")
    with open_uow(db) as uow:
        reset_setting(
            uow, key=KEY, layer="project:TOR", actor="user:ada", source="test", reason="t"
        )
    with open_uow(db, readonly=True) as uow:
        assert sitetime.zone_of(uow.conn(), TOR).key == "America/Toronto"


def test_a_naive_clock_is_refused(db: DbTarget) -> None:
    with open_uow(db, readonly=True) as uow, pytest.raises(ValueError, match="aware"):
        sitetime.site_now(uow.conn(), TOR, datetime(2027, 1, 1, 12))


def test_the_end_of_a_site_day(db: DbTarget) -> None:
    with open_uow(db, readonly=True) as uow:
        assert sitetime.day_end(uow.conn(), TOR, date(2027, 1, 14)) == at(1, 15, 5)
        assert sitetime.day_end(uow.conn(), TOR, date(2027, 3, 14)) == at(3, 15, 4)  # 23 hours


def test_a_notice_env_reads_the_setting_unless_a_zone_is_injected(db: DbTarget) -> None:
    put(db, "project:VAN", "America/Vancouver")
    plain = send.NoticeEnv(adapters={}, clock=lambda: at(1, 1, 0))
    injected = send.NoticeEnv(adapters={}, clock=plain.clock, zone_of=lambda _: "UTC")
    with open_uow(db, readonly=True) as uow:
        assert plain.zone(uow.conn(), VAN) == "America/Vancouver"
        assert plain.zone(uow.conn(), TOR) == "America/Toronto"
        assert injected.zone(uow.conn(), VAN) == "UTC"


def test_a_day_that_is_over_stays_the_day_it_was(db: DbTarget) -> None:
    """``site_day_then``: the zone in force at the moment, not the one of now."""
    moment = datetime(2020, 3, 10, 12, tzinfo=UTC)
    put(db, TOR, "Pacific/Auckland")
    with open_uow(db, readonly=True) as uow:
        conn = uow.conn()
        assert sitetime.site_day(conn, TOR, moment) == date(2020, 3, 11)
        assert sitetime.site_day_then(conn, TOR, moment) == date(2020, 3, 10)
        later = datetime.now(UTC) + timedelta(days=1)
        assert sitetime.site_day_then(conn, TOR, later) == sitetime.site_day(conn, TOR, later)
        with pytest.raises(ValueError, match="aware"):
            sitetime.site_day_then(conn, TOR, datetime(2020, 3, 10))
