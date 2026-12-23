"""The terminal's scaffold reads and register count due and overdue from the site's day
(P2-SITEFORMS-S14d round 2). The clock is patched and the days are far from any day the test can
run on."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from textual.pilot import Pilot
from tl_adapters.db import DbTarget, create_schema
from tl_api.backend import open_backend
from tl_testkit.scaffold.scaffold_world import SCOPE, World
from tl_testkit.tui.helpers import run_pilot, screen_text, settle
from tl_tui.app import TlApp
from tl_tui.embedded import EmbeddedClient
from tl_tui.widgets.scaffold_register import ScaffoldLogScreen

DUE = "2090-01-22"
#: (the instant, the site's day, in the due list, overdue)
INSTANTS = [
    (datetime(2090, 1, 23, 2, tzinfo=UTC), "2090-01-22", 1, 0),  # 21:00 on the due day
    (datetime(2090, 1, 23, 12, tzinfo=UTC), "2090-01-23", 1, 1),
]


@pytest.fixture
def client(new_db: Callable[[], DbTarget]) -> Iterator[EmbeddedClient]:
    db = new_db()
    create_schema(db)
    world = World(db)
    world.people()
    world.standing_due(DUE)
    factory = open_backend(db)
    try:
        yield EmbeddedClient(factory, actor="user:uma")
    finally:
        factory.close()


@pytest.mark.parametrize(("now", "day", "due", "overdue"), INSTANTS)
def test_the_reads_count_from_the_site_day(
    client: EmbeddedClient,
    monkeypatch: pytest.MonkeyPatch,
    now: datetime,
    day: str,
    due: int,
    overdue: int,
) -> None:
    monkeypatch.setattr("tl_core.kit.common.utcnow", lambda: now)
    assert client.list_scaffolds("P123", overdue=True).total == overdue
    assert len(client.list_scaffolds_due("P123")) == due
    assert len(client.export_scaffolds("P123", overdue=True).splitlines()) == 1 + overdue
    assert client.list_register("P123", "scaffolds").as_of == day


@pytest.mark.parametrize(("now", "day", "due", "overdue"), INSTANTS)
def test_the_register_screen_counts_overdue_from_the_read(
    client: EmbeddedClient,
    monkeypatch: pytest.MonkeyPatch,
    now: datetime,
    day: str,
    due: int,
    overdue: int,
) -> None:
    monkeypatch.setattr("tl_core.kit.common.utcnow", lambda: now)
    seen: list[str] = []

    async def steps(pilot: Pilot[Any]) -> None:
        app.push_screen(ScaffoldLogScreen(client, "P123"))
        await settle(pilot)
        await settle(pilot)
        seen.append(screen_text(app))

    app = TlApp(client, scope=SCOPE, actor="user:uma", mode="embedded")
    run_pilot(app, steps, size=(160, 44))
    assert "1 scaffold: 1 In Use" in seen[0]
    assert ("1 overdue" in seen[0]) is bool(overdue)
