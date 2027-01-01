"""Site time on the A pages (A-T06): ``done_at`` and history times are shown as the site's
``YYYY-MM-DD HH:MM``, not as the raw UTC stamp; ``site_today`` is the day on the site.

The pure helpers are checked alone. The pages are checked through the Harness app with the walk
world of ``test_web_traveler.py``: the project zone is patched (``sitetime.zone_of``) to one zone
east of UTC and one west of it. The expected text is worked out from the stored stamp, so the
checks do not depend on the hour the suite runs. SQLite only.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, cast
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from tl_adapters.db import DbTarget, create_schema
from tl_api.context import ApiContext
from tl_api.routes import route
from tl_core import sitetime
from tl_core.auth import sessions
from tl_mod_assign import views as assign_views
from tl_mod_assign.testing import PASSWORD, provider
from tl_mod_assign.walk_world import WalkWorld
from tl_mod_route import views as route_views
from tl_testkit.api.harness import Harness

OWN = "http://127.0.0.1"  # the test origin (conftest.OWN)
PROJECT = "P123"
LIST = f"/web/p/{PROJECT}/travelers"
READERS = {"user": "rob", "controller": "dora"}
EAST = "Pacific/Auckland"  # UTC+12 or +13 on the site, east of UTC
WEST = "America/Toronto"  # UTC-4 or -5 on the site, west of UTC
ZONES = [EAST, WEST]
FORMAT = "%Y-%m-%d %H:%M"


class _Uow:
    def conn(self) -> None:
        return None


class _Ctx:
    """Stands in for ``ApiContext``: ``site_today`` only opens a read unit and asks the zone."""

    @contextmanager
    def backend(self, write: bool) -> Iterator[_Uow]:
        yield _Uow()


def use_zone(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setattr(sitetime, "zone_of", lambda conn, scope: ZoneInfo(name))


def expected(stamp: str, zone: str) -> str:
    """The site text of a stored stamp, worked out here from the raw value."""
    value = datetime.fromisoformat(stamp)
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(ZoneInfo(zone)).strftime(FORMAT)


# --- the pure helpers -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("stamp", "zone", "text"),
    [
        (None, WEST, ""),
        ("", WEST, ""),
        ("not a time", WEST, "not a time"),
        ("2027-01-01T05:00:00", WEST, "2027-01-01 00:00"),  # naive is UTC: midnight in Toronto
        ("2026-12-31T23:30:00+00:00", WEST, "2026-12-31 18:30"),  # west, the day before
        ("2026-12-31T23:30:00+00:00", EAST, "2027-01-01 12:30"),  # east, the day after
        ("2027-01-01T02:00:00Z", WEST, "2026-12-31 21:00"),  # the Z suffix is UTC
        ("2026-12-31T23:30:00-03:00", WEST, "2026-12-31 21:30"),  # text with its own offset
    ],
)
def test_site_wall_of_text(stamp: str | None, zone: str, text: str) -> None:
    assert route.site_wall(ZoneInfo(zone), stamp) == text


def test_site_wall_of_a_datetime_naive_is_utc_and_aware_is_converted() -> None:
    naive = datetime(2027, 1, 1, 2, 0)
    assert route.site_wall(ZoneInfo(EAST), naive) == "2027-01-01 15:00"
    aware = datetime(2027, 1, 1, 2, 0, tzinfo=ZoneInfo(WEST))
    assert route.site_wall(ZoneInfo(EAST), aware) == "2027-01-01 20:00"


def test_site_wall_outside_the_range_of_the_zone_answers_the_stamp_text() -> None:
    first = datetime(1, 1, 1, 0, 0, tzinfo=UTC)  # west of it is before year 1
    assert route.site_wall(ZoneInfo(WEST), first) == str(first)


@pytest.mark.parametrize(
    ("instant", "zone", "day"),
    [
        # 2027-01-01 02:00 UTC is still 31 December in Toronto and already 1 January in Auckland
        (datetime(2027, 1, 1, 2, 0, tzinfo=UTC), WEST, date(2026, 12, 31)),
        (datetime(2027, 1, 1, 2, 0, tzinfo=UTC), EAST, date(2027, 1, 1)),
        # just before and just after midnight in Toronto (05:00 UTC is 00:00 EST)
        (datetime(2027, 1, 1, 4, 59, 59, tzinfo=UTC), WEST, date(2026, 12, 31)),
        (datetime(2027, 1, 1, 5, 0, 0, tzinfo=UTC), WEST, date(2027, 1, 1)),
    ],
)
def test_site_today_is_the_day_on_the_site_near_midnight(
    monkeypatch: pytest.MonkeyPatch, instant: datetime, zone: str, day: date
) -> None:
    monkeypatch.setattr(route, "utcnow", lambda: instant)
    use_zone(monkeypatch, zone)
    assert route.site_today(cast(ApiContext, _Ctx()), PROJECT) == day


def test_site_zone_is_the_zone_of_the_project(monkeypatch: pytest.MonkeyPatch) -> None:
    use_zone(monkeypatch, EAST)
    assert route.site_zone(cast(ApiContext, _Ctx()), PROJECT) == ZoneInfo(EAST)


# --- the pages ------------------------------------------------------------------------------------


class Web:
    def __init__(self, harness: Harness, tokens: dict[str, str]) -> None:
        self.tokens = tokens
        self.client = TestClient(harness.app, base_url=OWN, follow_redirects=False)

    def get(self, who: str, url: str) -> Any:
        return self.client.get(url, headers={"Cookie": f"tl_session={self.tokens[who]}"})


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


@pytest.fixture
def db(new_db: Callable[[], DbTarget], schema_dir: Path) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


@pytest.fixture
def world(db: DbTarget, monkeypatch: pytest.MonkeyPatch) -> WalkWorld:
    w = WalkWorld(db)
    w.people()
    w.editions()
    w.build()
    w.classify(monkeypatch)
    return w


@pytest.fixture
def web(world: WalkWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Web]:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    root = tmp_path / "http"
    root.mkdir()
    harness = Harness.build(root, target=world.db)
    tokens = {
        reader: sessions.sign_in(harness.backend, username=name, password=PASSWORD)[1]
        for reader, name in READERS.items()
    }
    try:
        yield Web(harness, tokens)
    finally:
        harness.close()


def step_stamp(world: WalkWorld, traveler: str, step_key: str) -> str:
    """The stored ``done_at`` of one step, as the route reads it (raw UTC text)."""
    detail = world.read("user", route_views.traveler_detail_for, world.key(traveler), "user:rob")
    stamp = next(s.done_at for s in detail.steps if s.step_key == step_key)
    assert stamp, "the step has no done time to show"
    return stamp


def accepted_and_done(world: WalkWorld) -> None:
    """``rob`` accepts the open assignment, records its two steps and says it is done."""
    world.call("rob", "AcceptAssignment", assignment_id=world.open_assignment)
    for key in ("formwork", "rebar"):
        world.step("rob", world.open_traveler, key, assignment_id=world.open_assignment)
    world.call("rob", "MarkAssignmentDone", assignment_id=world.open_assignment)


@pytest.mark.parametrize("zone", ZONES)
def test_the_traveler_page_shows_the_done_time_on_the_site_clock(
    world: WalkWorld, web: Web, monkeypatch: pytest.MonkeyPatch, zone: str
) -> None:
    use_zone(monkeypatch, zone)
    world.step("rob", world.open_traveler, "formwork")
    stamp = step_stamp(world, world.open_traveler, "formwork")
    body = web.get("user", f"{LIST}/{world.key(world.open_traveler)}").text
    assert f"; done {expected(stamp, zone)}" in body
    assert stamp[:16] not in body  # the raw UTC text is not shown


@pytest.mark.parametrize("zone", ZONES)
def test_the_assignment_page_history_shows_the_times_on_the_site_clock(
    world: WalkWorld, web: Web, monkeypatch: pytest.MonkeyPatch, zone: str
) -> None:
    use_zone(monkeypatch, zone)
    accepted_and_done(world)
    detail = world.read("user", assign_views.assignment_detail, world.key(world.open_assignment))
    assert detail is not None and detail.accepted_at and detail.done_at
    body = web.get("user", f"/web/p/{PROJECT}/assignments/{world.key(world.open_assignment)}").text
    assert expected(detail.accepted_at, zone) in body
    assert expected(detail.done_at, zone) in body
    assert detail.done_at[:16] not in body


@pytest.mark.parametrize("zone", ZONES)
def test_the_assignment_confirm_page_shows_each_done_time_on_the_site_clock(
    world: WalkWorld, web: Web, monkeypatch: pytest.MonkeyPatch, zone: str
) -> None:
    use_zone(monkeypatch, zone)
    accepted_and_done(world)
    key = world.key(world.open_assignment)
    body = web.get("controller", f"/web/p/{PROJECT}/assignments/{key}/confirm").text
    for step_key in ("formwork", "rebar"):
        stamp = step_stamp(world, world.open_traveler, step_key)
        assert f"<td>{expected(stamp, zone)}</td>" in body
        assert stamp[:16] not in body


@pytest.mark.parametrize("zone", ZONES)
def test_the_step_confirm_page_shows_the_done_time_on_the_site_clock(
    world: WalkWorld, web: Web, monkeypatch: pytest.MonkeyPatch, zone: str
) -> None:
    use_zone(monkeypatch, zone)
    world.step("rob", world.open_traveler, "formwork")
    stamp = step_stamp(world, world.open_traveler, "formwork")
    key = world.key(world.open_traveler)
    body = web.get("controller", f"{LIST}/{key}/steps/formwork/confirm").text
    assert f"Done at {expected(stamp, zone)}" in body
    assert stamp[:16] not in body
