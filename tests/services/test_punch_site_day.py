"""Punch ``overdue`` counts from the site's day on every surface, never the machine's
(P2-SITEFORMS-S14e). The clock is patched and the due days are far from any day a test runs on."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_api.routes import punch as routes
from tl_cli import punch_read
from tl_core import confidentiality as cf
from tl_core.settings.service import set_setting
from tl_mcp import punch_tools
from tl_testkit.quality.punch_world import World
from tl_tui.embedded import EmbeddedClient, target_uow_factory

PROJECT = "P123"
UMA = cf.Viewer(actor="user:uma", level=0, account="user:uma")


@pytest.fixture
def world(new_db: Callable[[], DbTarget]) -> World:
    target = new_db()
    create_schema(target)
    made = World(target)
    made.people()
    return made


@contextmanager
def _opened(db: DbTarget, readonly: bool) -> Iterator[Any]:
    with open_uow(db, readonly=readonly) as uow:
        yield uow


def _api(world: World, _: pytest.MonkeyPatch, __: Any) -> int:
    ctx: Any = SimpleNamespace(backend=lambda readonly: _opened(world.db, readonly))
    page = routes.list_punch_items(
        ctx, "user:uma", PROJECT, state=None, area=None, system=None, assignee=None,
        category=None, from_=None, overdue=True, limit=200,
    )  # fmt: skip
    return page.total


def _cli(world: World, patch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> int:
    patch.setattr(punch_read, "enter", lambda db, scope, actor: UMA)
    capsys.readouterr()
    punch_read.punch_ls(
        SimpleNamespace(obj=world.db),  # type: ignore[arg-type]
        PROJECT,
        actor="user:uma",
        overdue=True,
        limit=200,
    )
    return int(capsys.readouterr().out.splitlines()[0].removeprefix("punch items: "))


def _mcp(world: World, _: pytest.MonkeyPatch, __: Any) -> int:
    ctx: Any = SimpleNamespace(factory=lambda readonly: _opened(world.db, readonly))
    return punch_tools.list_punch_items_impl(
        ctx, project=PROJECT, state=None, area=None, system=None, assignee=None,
        category=None, overdue=True,
    ).total  # fmt: skip


def _tui(world: World, _: pytest.MonkeyPatch, __: Any) -> int:
    client = EmbeddedClient(target_uow_factory(world.db), actor="user:uma")
    return client.list_punch_items(PROJECT, overdue=True).total


@pytest.mark.parametrize("surface", [_api, _cli, _mcp, _tui])
@pytest.mark.parametrize(
    ("zone", "now", "due", "overdue"),
    [
        # 21:00 on the due day in Toronto, a day later in UTC
        ("America/Toronto", datetime(2090, 1, 23, 2, tzinfo=UTC), "2090-01-22", 0),
        # 07:00 the day after in Perth, still the due day in UTC
        ("Australia/Perth", datetime(2090, 1, 22, 23, tzinfo=UTC), "2090-01-22", 1),
    ],
    ids=["toronto evening", "perth morning"],
)
def test_overdue_counts_from_the_site_day(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    surface: Callable[..., int],
    zone: str,
    now: datetime,
    due: str,
    overdue: int,
) -> None:
    world.raise_item(due_on=due)
    with open_uow(world.db) as uow:
        set_setting(
            uow, key="project.time_zone", layer="company", value=zone,
            actor="user:ada", source="test", reason="t",
        )  # fmt: skip
    monkeypatch.setattr("tl_core.kit.common.utcnow", lambda: now)
    with cf.use_viewer(UMA):
        assert surface(world, monkeypatch, capsys) == overdue
