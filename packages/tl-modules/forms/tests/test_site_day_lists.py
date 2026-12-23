"""The "running today" list of distributions, by the web route and by ``tl form distributions``,
reads the site's day (P2-SITEFORMS-S12). The clock is injected, so the hour the test runs at does
not matter: 00:30 UTC is still the evening before in Toronto, in winter and in summer."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.kit import common
from tl_core.settings.service import set_setting
from tl_mod_forms import cli, routes
from tl_testkit.forms.forms_world import World

PROJECT = "P123"
ADA = cf.Viewer(actor="user:ada", level=0, account="user:ada")


def _clock(moment: datetime) -> type[datetime]:
    class At(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> Any:
            return moment if tz is None else moment.astimezone(tz)

    return At


def _web(world: World, active: bool) -> list[str]:
    @contextmanager
    def backend(readonly: bool) -> Iterator[Any]:
        with open_uow(world.db, readonly=readonly) as uow:
            yield uow

    with cf.use_viewer(ADA):
        page = routes.list_form_distributions(
            SimpleNamespace(backend=backend),  # type: ignore[arg-type]
            None,  # type: ignore[arg-type]
            project=PROJECT,
            active=active,
            limit=100,
            offset=0,
        )
    return [str(row.key) for row in page.rows]


def _command_line(
    world: World,
    active: bool,
    patch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> list[str]:
    def read(target: Any, actor: str, scope: str, call: Callable[..., Any]) -> Any:
        with open_uow(target, readonly=True) as uow:
            return call(uow.conn(), ADA)

    patch.setattr(cli, "_read", read)
    capsys.readouterr()
    cli.form_distributions(
        SimpleNamespace(obj=world.db),  # type: ignore[arg-type]
        PROJECT,
        active=active,
        inactive=not active,
        limit=100,
        actor="user:ada",
    )
    return [line.split("  ")[0] for line in capsys.readouterr().out.splitlines()[1:]]


@pytest.mark.parametrize("month", [1, 7])
@pytest.mark.parametrize(
    ("day", "hour", "running"),
    [
        (15, 0, False),  # 00:30 UTC: the 14th on the site, one day before active_from
        (15, 12, True),
        (16, 0, True),  # 00:30 UTC: still the 15th on the site, the last day
        (16, 12, False),
    ],
)
def test_a_list_of_distributions_takes_today_from_the_site(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    month: int,
    day: int,
    hour: int,
    running: bool,
) -> None:
    world.template(form_code="daily-prestart")
    only = f"2027-{month:02d}-15"
    key = str(
        world.call(
            "ada",
            "DistributeForm",
            form_code="daily-prestart",
            audience=["account:uma"],
            cadence="daily",
            active_from=only,
            active_until=only,
            heading="One day",
        ).key
    )
    moment = datetime(2027, month, day, hour, 30, tzinfo=UTC)
    monkeypatch.setattr(routes, "datetime", _clock(moment))
    monkeypatch.setattr(cli, "datetime", _clock(moment))
    yes, no = ([key], []) if running else ([], [key])
    assert _web(world, True) == yes and _web(world, False) == no
    assert _command_line(world, True, monkeypatch, capsys) == yes
    assert _command_line(world, False, monkeypatch, capsys) == no


@pytest.mark.parametrize(
    ("zone", "moment", "day"),
    [
        ("America/Toronto", datetime(2027, 1, 16, 0, 30, tzinfo=UTC), "2027-01-15"),
        ("Australia/Perth", datetime(2027, 1, 15, 17, 30, tzinfo=UTC), "2027-01-16"),
    ],
)
def test_the_submission_reads_send_the_site_day(
    world: World, monkeypatch: pytest.MonkeyPatch, zone: str, moment: datetime, day: str
) -> None:
    """The terminal form runner counts ``t`` and ``+N`` from it (P2-SITEFORMS-S14e)."""
    world.template()
    saved = world.save("uma", world.rows("SELECT id FROM cur_forms_template")[0]["id"])
    with open_uow(world.db) as uow:
        set_setting(
            uow, key="project.time_zone", layer="company", value=zone,
            actor="user:sue", source="test", reason="test",
        )  # fmt: skip
    monkeypatch.setattr(common, "utcnow", lambda: moment)

    @contextmanager
    def backend(readonly: bool) -> Iterator[Any]:
        with open_uow(world.db, readonly=readonly) as uow:
            yield uow

    ctx: Any = SimpleNamespace(backend=backend)
    with cf.use_viewer(cf.Viewer(actor="user:uma", level=0, account="user:uma")):
        page = routes.list_form_submissions(ctx, "user:uma", project=PROJECT, limit=100, offset=0)
        detail = routes.get_form_submission(saved.stream_id, ctx, "user:uma", project=PROJECT)
    assert (page.as_of, detail.as_of) == (day, day)
