"""One rule (P2-SITEFORMS-S12): the web list, the command line, the ``FORMS`` text, the "form due"
job and the permit shift give the same day and the same shift at the same moment."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from tl_adapters.db import open_uow
from tl_adapters.postgres.ledger import PostgresLedger
from tl_adapters.sqlite.ledger import SqliteLedger
from tl_core import confidentiality as cf
from tl_core import sitetime
from tl_core.channels.notify.classes import Route
from tl_core.channels.notify.send import bindings_of
from tl_mod_forms import cli, due_notice, message_catalog, routes
from tl_mod_forms.my_forms import shift_window
from tl_mod_permits.shifts import shift_bounds
from tl_testkit.channels.fill_world import FillField, chat, clock, db, fill_field, sms
from tl_testkit.forms.forms_world import SCOPE

__all__ = ["chat", "clock", "db", "fill_field", "sms"]
PROJECT = "P123"
UMA = cf.Viewer(actor="user:uma", level=0, account="user:uma")
START = datetime(2027, 1, 11, 0, 30, tzinfo=UTC)  # Sunday evening on the site
#: 40 moments across a week, on both sides of the site's midnight and of 06:00 and 18:00.
MOMENTS = [START + timedelta(hours=4 * i, minutes=(i % 3) * 25) for i in range(40)]
#: When uma sends the form: 19:30, 07:00 and 17:59 on the site.
SENT = [
    datetime(2027, 1, 12, 0, 30, tzinfo=UTC),
    datetime(2027, 1, 13, 12, 0, tzinfo=UTC),
    datetime(2027, 1, 14, 22, 59, tzinfo=UTC),
]


@contextmanager
def recorded_at(monkeypatch: pytest.MonkeyPatch, moment: datetime) -> Iterator[None]:
    """Events appended inside are stamped ``moment`` (the injected clock of the ledger)."""
    with monkeypatch.context() as patch:
        for ledger in (SqliteLedger, PostgresLedger):
            kwdefaults = ledger.__init__.__kwdefaults__
            assert kwdefaults is not None
            patch.setitem(kwdefaults, "clock", lambda: moment)
        yield


def clock_of(moment: datetime) -> type[datetime]:
    class At(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> Any:
            return moment if tz is None else moment.astimezone(tz)

    return At


def web(f: FillField, patch: pytest.MonkeyPatch) -> list[str]:
    @contextmanager
    def backend(readonly: bool) -> Iterator[Any]:
        with open_uow(f.lab.db, readonly=readonly) as uow:
            yield uow

    with cf.use_viewer(UMA):
        page = routes.list_my_forms(
            SimpleNamespace(backend=backend),  # type: ignore[arg-type]
            None,  # type: ignore[arg-type]
            project=PROJECT,
            limit=100,
            offset=0,
        )
    return sorted(str(r.key) for r in page.rows if r.kind == "distribution")


def command_line(
    f: FillField, patch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> list[str]:
    def read(target: Any, actor: str, scope: str, call: Callable[..., Any]) -> Any:
        with open_uow(target, readonly=True) as uow:
            return call(uow.conn(), UMA)

    patch.setattr(cli, "_read", read)
    capsys.readouterr()
    cli.form_my(SimpleNamespace(obj=f.lab.db), PROJECT, 100, "user:uma")  # type: ignore[arg-type]
    lines = capsys.readouterr().out.splitlines()[1:]
    return sorted(line.split("  ")[3] for line in lines if line.startswith("distribution"))


def by_text(f: FillField, moment: datetime) -> list[str]:
    with open_uow(f.lab.db, readonly=True) as uow:
        (binding,) = bindings_of(uow.conn(), "user:uma")
        listed = message_catalog.catalog().listing(uow.conn(), binding, moment)
    return sorted(str(row.key) for row in listed)


def by_notice(f: FillField, patch: pytest.MonkeyPatch, moment: datetime) -> list[str]:
    owed: list[str] = []
    real = due_notice._owes  # pyright: ignore[reportPrivateUsage]

    def owes(conn: Any, actor: str, row: Any, scope: str, local: datetime) -> bool:
        found = real(conn, actor, row, scope, local)
        if found and actor == "user:uma":
            owed.append(str(row.key))
        return found

    patch.setattr(due_notice, "_owes", owes)
    patch.setattr(due_notice, "send_notice", lambda *a: Route("user:uma", "none", "test", None))
    env = f.lab.env()
    env = type(env)(adapters=env.adapters, clock=lambda: moment, sleep=env.sleep)
    due_notice.run_due(lambda **kw: open_uow(f.lab.db, **kw), env, moment)
    return sorted(owed)


def test_every_way_of_asking_agrees_at_forty_moments(
    fill_field: FillField,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    template = fill_field.template("daily-prestart")
    asked = {
        "audience": ["account:uma"],
        "due_time": "00:00",
        "active_from": "2027-01-11",
        "active_until": "2027-01-15",
    }
    daily = fill_field.distribute(cadence="daily", heading="D", **asked)
    shift = fill_field.distribute(cadence="each_shift", heading="S", **asked)
    for moment in SENT:
        with recorded_at(monkeypatch, moment):
            fill_field.forms().submit("uma", template, answers=_answers())
    seen: set[tuple[str, ...]] = set()
    for moment in MOMENTS:
        with monkeypatch.context() as patch:
            patch.setattr(routes, "datetime", clock_of(moment))
            patch.setattr(cli, "datetime", clock_of(moment))
            listed = web(fill_field, patch)
            headings = command_line(fill_field, patch, capsys)
            assert sorted({"D": daily, "S": shift}[h] for h in headings) == listed, moment
            assert by_text(fill_field, moment) == listed, moment
            assert by_notice(fill_field, patch, moment) == listed, moment
        assert listed == _expected(moment, daily, shift), moment
        seen.add(tuple(listed))
    assert len(seen) == 4  # none, each alone, both: the week is not all one answer


def _answers() -> list[dict[str, Any]]:
    given = {
        "ok": "yes",
        "count": 4,
        "colour": "Red",
        "tools": ["Saw"],
        "day": "2027-01-12",
        "at": "06:15",
    }
    return [{"q": q, "value": v, "note": None} for q, v in given.items()]


def _expected(moment: datetime, daily: str, shift: str) -> list[str]:
    """Worked from the wall clock alone: the site is five hours behind UTC in January, the day
    turns at midnight and the shift at 06:00 and 18:00."""
    wall = moment - timedelta(hours=5)
    sent = [s - timedelta(hours=5) for s in SENT]
    if not datetime(2027, 1, 11, tzinfo=UTC) <= wall < datetime(2027, 1, 16, tzinfo=UTC):
        return []
    out: list[str] = []
    if all(s.date() != wall.date() for s in sent):
        out.append(daily)
    block = (wall - timedelta(hours=6)).replace(minute=0, second=0, microsecond=0)
    block = block.replace(hour=0 if block.hour < 12 else 12)
    if all(not block <= s - timedelta(hours=6) < block + timedelta(hours=12) for s in sent):
        out.append(shift)
    return sorted(out)


@pytest.mark.parametrize("zone", ["America/Toronto", "America/Havana", "Europe/London"])
@pytest.mark.parametrize("start", ["01:30", "06:00"])
def test_forms_and_permits_work_out_the_same_shift_across_the_clock_changes(
    fill_field: FillField, zone: str, start: str
) -> None:
    fill_field.forms().setting("project.time_zone", zone)
    fill_field.forms().setting("permits.shift_start", start)
    moments = [
        first + timedelta(minutes=20 * i)
        for first in (datetime(2027, 3, 13, tzinfo=UTC), datetime(2027, 10, 30, tzinfo=UTC))
        for i in range(10 * 72)
    ]
    with open_uow(fill_field.lab.db, readonly=True) as uow:
        conn = uow.conn()
        for moment in moments:
            local = sitetime.site_now(conn, SCOPE, moment)
            assert local.tzinfo == ZoneInfo(zone)
            window = tuple(b.astimezone(UTC) for b in shift_window(local, start, 12))
            assert window == shift_bounds(conn, SCOPE, moment), moment
