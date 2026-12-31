"""The scaffold days are the site's calendar days (P2-SITEFORMS-S14d; default zone Toronto).

One fixed clock stamps every record from the first one on, and the handler clock is moved over it:
nothing here depends on the time the test runs.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, time

import pytest
from tl_adapters.db import make_engine, open_uow
from tl_core.readiness import IwpFacts
from tl_core.settings import set_setting
from tl_core.uow import UnitOfWork
from tl_mod_scaffold.readiness import scaffold_tagged
from tl_testkit.clock import pinned_clock
from tl_testkit.scaffold.scaffold_world import SCOPE, World


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def clock(monkeypatch: pytest.MonkeyPatch, now: datetime) -> None:
    monkeypatch.setattr("tl_core.kit.engine.utcnow", lambda: now)


@pytest.fixture(autouse=True)
def registered_before_every_moment() -> Iterator[None]:
    """Autouse, so it is in force before ``world`` writes its first record."""
    with pinned_clock(utc("2027-01-08T12:00")):
        yield


def erecting(world: World) -> str:
    return world.advance(world.register(), "Erecting")


def days(world: World, sid: str) -> tuple[str, str]:
    row = world.row(sid)
    return str(row["last_inspected_on"]), str(row["next_due_on"])


@pytest.mark.parametrize(
    ("at", "inspected", "due"),
    [
        ("2027-01-16T02:00", "2027-01-15", "2027-01-22"),  # 21:00 the evening before
        ("2027-01-16T07:00", "2027-01-16", "2027-01-23"),  # 02:00
        ("2027-03-14T04:59", "2027-03-13", "2027-03-20"),  # spring forward
        ("2027-03-14T05:00", "2027-03-14", "2027-03-21"),
        ("2027-11-07T03:59", "2027-11-06", "2027-11-13"),  # fall back
        ("2027-11-07T04:00", "2027-11-07", "2027-11-14"),
    ],
)
def test_an_inspection_is_dated_on_the_site(
    world: World, monkeypatch: pytest.MonkeyPatch, at: str, inspected: str, due: str
) -> None:
    sid = erecting(world)
    clock(monkeypatch, utc("2027-12-01T12:00"))
    world.call("uma", "InspectScaffold", scaffold=sid, result="conditional", at=utc(at))
    assert days(world, sid) == (inspected, due)
    child = world.scalar(
        "SELECT inspected_on FROM cur_scaffold_scaffold_inspection WHERE scaffold_id = :i", i=sid
    )
    assert str(child) == inspected


@pytest.mark.parametrize(
    ("now", "due"),
    [("2027-07-16T03:59", "2027-07-22"), ("2027-07-16T04:00", "2027-07-23")],
)
def test_the_first_due_day_counts_from_the_site_day_of_the_erection(
    world: World, monkeypatch: pytest.MonkeyPatch, now: str, due: str
) -> None:
    sid = world.advance(world.register(), "Designed")
    clock(monkeypatch, utc(now))
    world.call("uma", "ErectScaffold", scaffold=sid)
    assert str(world.row(sid)["next_due_on"]) == due


def test_registered_and_inspected_the_same_evening_is_accepted(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The guard compares two UTC days; the site day of this moment is the day before."""
    sid = erecting(world)
    recorded = world.scalar("SELECT min(recorded_at) FROM events WHERE stream_id = :i", i=sid)
    registered = date_of(recorded)
    clock(monkeypatch, datetime.combine(registered, time(23, 59), UTC))
    moment = datetime.combine(registered, time(0, 30), UTC)
    world.call("sue", "TagScaffoldGreen", scaffold=sid, at=moment)
    assert days(world, sid)[0] < registered.isoformat()


def date_of(recorded: object) -> date:
    return date.fromisoformat(str(recorded)[:10])


def test_the_project_zone_decides_the_day(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    with open_uow(world.db) as uow:
        put_zone(uow, "America/Vancouver")
    sid = erecting(world)
    clock(monkeypatch, utc("2027-12-01T12:00"))
    world.call("sue", "TagScaffoldGreen", scaffold=sid, at=utc("2027-07-16T06:30"))
    assert days(world, sid)[0] == "2027-07-15"


def put_zone(uow: UnitOfWork, zone: str) -> None:
    set_setting(
        uow,
        key="project.time_zone",
        layer=SCOPE,
        value=zone,
        actor="user:ada",
        source="test",
        reason="t",
    )


def readiness(
    world: World, monkeypatch: pytest.MonkeyPatch, sid: str, now: str, job_day: date
) -> str:
    """The check's answer for a work package that requires ``sid``, at the instant ``now``."""
    iwp = world.iwp("IWP-1", "Issued")
    world.require(iwp, sid)
    monkeypatch.setattr("tl_mod_scaffold.readiness.utcnow", lambda: utc(now))
    engine = make_engine(world.db)
    try:
        with engine.connect() as conn:
            facts = IwpFacts(record_id=iwp, scope=SCOPE, key="IWP-1", status="Issued")
            return scaffold_tagged().evaluate(conn, facts, job_day).state
    finally:
        engine.dispose()


def tagged(world: World, monkeypatch: pytest.MonkeyPatch, zone: str, at: str) -> str:
    """A scaffold tagged green at ``at`` on a site in ``zone``."""
    with open_uow(world.db) as uow:
        put_zone(uow, zone)
    sid = erecting(world)
    clock(monkeypatch, utc(at))
    world.call("sue", "TagScaffoldGreen", scaffold=sid, at=utc(at))
    return sid


@pytest.mark.parametrize(
    ("now", "job_day", "state"),
    [
        # site 24th 07:00, the job's day still the 23rd: overdue on site
        ("2027-01-23T23:00", date(2027, 1, 23), "blocked"),
        ("2027-01-23T15:00", date(2027, 1, 23), "ok"),  # site 23rd 23:00, the due day
        ("2027-01-23T15:00", date(2027, 1, 24), "blocked"),  # never more permissive than asked
    ],
)
def test_readiness_east_of_the_server_reads_overdue_on_the_site_day(
    world: World, monkeypatch: pytest.MonkeyPatch, now: str, job_day: date, state: str
) -> None:
    sid = tagged(world, monkeypatch, "Australia/Perth", "2027-01-15T22:00")  # site 16th 06:00
    assert days(world, sid) == ("2027-01-16", "2027-01-23")
    assert readiness(world, monkeypatch, sid, now, job_day) == state


@pytest.mark.parametrize(
    ("job_day", "state"),
    [(date(2027, 7, 24), "blocked"), (date(2027, 7, 23), "ok")],
)
def test_readiness_west_of_the_server_errs_on_the_blocked_side_only(
    world: World, monkeypatch: pytest.MonkeyPatch, job_day: date, state: str
) -> None:
    """Toronto 23rd 21:00 on the due day; the UTC server's day is already the 24th."""
    sid = tagged(world, monkeypatch, "America/Toronto", "2027-07-16T16:00")
    assert days(world, sid)[1] == "2027-07-23"
    assert readiness(world, monkeypatch, sid, "2027-07-24T01:00", job_day) == state
