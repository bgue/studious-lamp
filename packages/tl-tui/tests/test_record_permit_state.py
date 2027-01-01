"""The terminal's record view never says a lapsed permit is Active (P2-WEB A-S7).

The same rule and words as the web record page (A-S5). The permit ledger is the permits testkit's
``World`` on SQLite, read by the ``EmbeddedClient``.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from textual.app import App, ComposeResult
from textual.pilot import Pilot
from tl_adapters.backend import open_backend
from tl_adapters.db import as_target, create_schema, open_uow
from tl_core.auth.errors import ForbiddenError
from tl_core.schema_provider import use_provider
from tl_core.settings.service import set_setting
from tl_mod_permits.handlers import common as common_handlers
from tl_mod_permits.handlers import permit as permit_handlers
from tl_testkit.permits.permit_world import SCOPE, World, shared_provider
from tl_testkit.tui.helpers import run_pilot, screen_text, settle, static_of
from tl_tui import embedded
from tl_tui.display import DisplayMode
from tl_tui.embedded import EmbeddedClient
from tl_tui.widgets import record_view
from tl_tui.widgets.record_view import TABS, RecordView

AS_OF = datetime(2026, 3, 4, 5, 6, 59, tzinfo=UTC)
STAMP = "as of 2026-03-04 05:06 UTC"
#: Long past on any clock: the permit issued then is stored Active and shown Lapsed.
THEN = datetime(2020, 1, 5, 7, 0, tzinfo=UTC)
FAR = datetime(2099, 1, 5, 7, 0, tzinfo=UTC)


@dataclass
class Site:
    world: World
    client: EmbeddedClient

    def key(self, record: str) -> str:
        return str(self.world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))

    def ends(self, permit: str) -> datetime:
        found = datetime.fromisoformat(
            str(
                self.world.scalar(
                    "SELECT valid_until FROM cur_permits_permit WHERE id = :i", i=permit
                )
            )
        )
        return found if found.tzinfo else found.replace(tzinfo=UTC)

    def lapsed(self) -> str:
        """An issued permit whose ``valid_until`` has passed: stored Active."""
        self.world.at = THEN
        permit = self.world.active(needed_from="2020-01-05", needed_until="2020-01-06")
        assert self.world.state(permit) == "Active"
        return permit

    def current(self) -> str:
        self.world.at = FAR
        return self.world.active(needed_from="2099-01-05", needed_until="2099-01-06")


@pytest.fixture
def site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Site]:
    db = as_target(tmp_path / "permits.db")
    create_schema(db)
    world = World(db)
    factory = open_backend(db)
    monkeypatch.setattr(permit_handlers, "now", lambda: world.at)
    monkeypatch.setattr(common_handlers, "now", lambda: world.at)
    monkeypatch.setattr(record_view, "page_now", lambda: AS_OF)
    with use_provider(shared_provider()):
        world.people()
        with open_uow(db) as uow:
            set_setting(
                uow, key="project.time_zone", layer="company", value="UTC",
                actor="user:sue", source="test", reason="test",
            )  # fmt: skip
        try:
            yield Site(world, EmbeddedClient(factory, actor="user:sue"))
        finally:
            factory.close()


class Host(App[None]):
    def __init__(self, client: EmbeddedClient, key: str) -> None:
        super().__init__()
        self.client = client
        self.key = key
        self.display_mode = DisplayMode()

    def compose(self) -> ComposeResult:
        yield RecordView(self.client, SCOPE, self.key, id="record")


def run(site: Site, permit: str, steps: Callable[[Pilot[Any], Host], Awaitable[None]]) -> None:
    app = Host(site.client, site.key(permit))

    async def go(pilot: Pilot[Any]) -> None:
        await settle(pilot)
        await steps(pilot, app)

    run_pilot(app, go, size=(170, 44))


def header(app: Host) -> str:
    """The state line of the record header."""
    return static_of(app.screen, "#rv-header").splitlines()[1]


def status_row(app: Host) -> str:
    """The value of the Details ``Status`` row."""
    rows = re.findall(r"^Status +(.*)$", app.query_one(RecordView).details, re.MULTILINE)
    assert len(rows) == 1, app.query_one(RecordView).details
    return rows[0]


def view_of(site: Site, permit: str) -> tuple[str, str]:
    """The state line and the Details status of the record view."""
    seen: list[tuple[str, str]] = []

    async def steps(pilot: Pilot[Any], app: Host) -> None:
        seen.append((header(app), status_row(app)))

    run(site, permit, steps)
    return seen[0]


def test_a_lapsed_permit_reads_lapsed_and_never_active(site: Site) -> None:
    line, status = view_of(site, site.lapsed())
    assert line.startswith(f"Lapsed · {STAMP} · ")
    assert status == f"Lapsed · {STAMP}"
    # "since" is the time the stored state was entered: it must not stand beside Lapsed
    assert "since " not in line


def test_a_permit_still_valid_reads_active_with_its_time(site: Site) -> None:
    line, status = view_of(site, site.current())
    assert line.startswith(f"Active · {STAMP} · ")
    assert " · since " in line
    assert status == f"Active · {STAMP}"


def test_a_suspended_permit_reads_suspended(site: Site) -> None:
    permit = site.current()
    site.world.call("sue", "SuspendPermit", permit=permit, reason="wind")
    line, status = view_of(site, permit)
    assert line.startswith(f"Suspended · {STAMP} · ")
    assert " · since " in line
    assert status == f"Suspended · {STAMP}"


def refuse(*_: Any, **__: Any) -> Any:
    raise ForbiddenError("permits.view")


def test_a_refused_read_says_the_state_is_not_shown(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    permit = site.lapsed()
    monkeypatch.setattr(site.client, "get_permit", refuse)
    line, status = view_of(site, permit)
    assert line.startswith("state not shown · ")
    assert not re.search(r"\b(Active|Lapsed|as of|since)\b", line)
    assert status == "state not shown"


def test_a_failure_that_is_not_a_refusal_is_not_swallowed(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    permit = site.lapsed()

    def boom(*_: Any) -> Any:
        raise RuntimeError("boom")

    monkeypatch.setattr(site.client, "get_permit", boom)
    with pytest.raises(RuntimeError, match="boom"):
        view_of(site, permit)


def test_a_permit_that_lapses_during_the_read_is_not_active_at_a_later_time(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    permit = site.lapsed()
    first = site.ends(permit) - timedelta(milliseconds=5)
    second = first + timedelta(milliseconds=10)
    ticks: list[datetime] = []

    def clock() -> datetime:
        ticks.append(second if ticks else first)
        return ticks[-1]

    monkeypatch.setattr(embedded, "utcnow", clock)
    monkeypatch.setattr(record_view, "page_now", clock)
    line, status = view_of(site, permit)
    assert len(ticks) >= 2
    assert line.startswith(f"Lapsed · as of {first:%Y-%m-%d %H:%M} UTC")
    assert status == f"Lapsed · as of {first:%Y-%m-%d %H:%M} UTC"


def move_clock(monkeypatch: pytest.MonkeyPatch, to: datetime) -> None:
    monkeypatch.setattr(embedded, "utcnow", lambda: to)
    monkeypatch.setattr(record_view, "page_now", lambda: to)


@pytest.mark.parametrize("how", ["reload", "mode switch", "record read fails"])
def test_a_view_opened_before_the_lapse_says_lapsed_after_a_redraw(
    site: Site, monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    permit = site.current()
    later = site.ends(permit) + timedelta(hours=1)

    async def steps(pilot: Pilot[Any], app: Host) -> None:
        view = app.query_one(RecordView)
        assert header(app).startswith("Active · ")
        move_clock(monkeypatch, later)
        if how == "mode switch":
            app.display_mode.technical = True
            view.refresh_for_display_mode()
        else:
            if how == "record read fails":
                monkeypatch.setattr(site.client, "get_record", refuse)
            view.reload()
        await settle(pilot)
        assert header(app).startswith(f"Lapsed · as of {later:%Y-%m-%d %H:%M} UTC")
        assert status_row(app).startswith("Lapsed · ")
        assert "since " not in header(app)
        assert (" · v" in header(app)) is (how == "mode switch")

    run(site, permit, steps)


@pytest.mark.parametrize("technical", [False, True])
def test_no_tab_of_a_lapsed_permit_says_active(site: Site, technical: bool) -> None:
    permit = site.lapsed()

    async def steps(pilot: Pilot[Any], app: Host) -> None:
        view = app.query_one(RecordView)
        app.display_mode.technical = technical
        view.refresh_for_display_mode()
        for name in TABS:
            if name == "files":  # hidden: the permit has no files
                continue
            view.show_tab(name)
            await settle(pilot)
            text = screen_text(app)
            assert "Lapsed · as of" in text, name
            assert not re.search(r"\bActive\b", text), name
        assert status_row(app) == f"Lapsed · {STAMP}"

    run(site, permit, steps)
