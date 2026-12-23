""" "My work today" is the site's calendar day (P2-SITEFORMS-S14d; default zone Toronto).

The route and ``tl assign today`` over one ledger, with the clock of each patched.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from tl_adapters.db import DbTarget
from tl_cli import session
from tl_cli.main import app
from tl_core.auth import sessions
from tl_mod_assign.testing import PASSWORD, RtWorld
from tl_testkit.api.harness import Harness
from typer.testing import CliRunner

#: A winter and a summer window of one day each, and the instants around the site's midnight.
CASES = [
    ("2027-01-15", "2027-01-16T00:30", True),  # 19:30 on the 15th
    ("2027-01-15", "2027-01-16T07:00", False),  # 02:00 on the 16th
    ("2027-07-15", "2027-07-16T03:59", True),
    ("2027-07-15", "2027-07-16T04:00", False),
]


def offered(world: RtWorld, day: str) -> str:
    """An assignment of one step to ``rob`` whose window is ``day``: its key."""
    traveler = world.traveler()
    made = world.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:rob",
        window_start=day,
        window_end=day,
        lines=[{"kind": "step", "traveler_id": traveler, "step_key": "formwork"}],
    )
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=str(made.stream_id)))


def clock(monkeypatch: pytest.MonkeyPatch, module: str, now: str) -> None:
    moment = datetime.fromisoformat(now).replace(tzinfo=UTC)
    monkeypatch.setattr(f"{module}.utcnow", lambda: moment)


@pytest.fixture
def http(world: RtWorld, tmp_path: Path) -> Iterator[Harness]:
    root = tmp_path / "http"
    root.mkdir()
    harness = Harness.build(root, target=world.db)
    try:
        yield harness
    finally:
        harness.close()


@pytest.mark.parametrize(("day", "now", "listed"), CASES)
def test_the_route_lists_the_work_of_the_site_day(
    world: RtWorld,
    http: Harness,
    monkeypatch: pytest.MonkeyPatch,
    day: str,
    now: str,
    listed: bool,
) -> None:
    key = offered(world, day)
    token = sessions.sign_in(http.backend, username="rob", password=PASSWORD)[1]
    clock(monkeypatch, "tl_api.routes.assign", now)
    response = http.client_for(None).get(
        "/projects/P123/my-work", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200, response.text
    assert [item["row"]["key"] for item in response.json()] == ([key] if listed else [])


def sign_in(db: DbTarget) -> None:
    """Sign ``rob`` in as ``tl login`` does (``--actor`` alone works on a dev SQLite file only)."""
    principal, token = sessions.sign_in(session.open_backend(db), username="rob", password=PASSWORD)
    session.save(
        session.StoredSession(
            target=session.db_target(db),
            username="rob",
            actor=principal.actor,
            expires_at=session.expires_at_from(sessions.SESSION_TTL),
            token=token,
        )
    )


def cli_today(
    db: DbTarget, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *extra: str
) -> list[str]:
    monkeypatch.setenv("TL_ENV", "dev")
    monkeypatch.setenv("TL_SESSION_FILE", str(tmp_path / "session.json"))
    sign_in(db)
    argv = ["--db", str(db), "assign", "today", "--project", "P123", "--actor", "user:rob"]
    result = CliRunner().invoke(app, [*argv, *extra])
    assert result.exit_code == 0, result.output
    return result.stdout.splitlines()


@pytest.mark.parametrize(("day", "now", "listed"), CASES)
def test_the_command_lists_the_work_of_the_site_day(
    world: RtWorld,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    day: str,
    now: str,
    listed: bool,
) -> None:
    key = offered(world, day)
    clock(monkeypatch, "tl_mod_assign.cli", now)
    lines = cli_today(world.db, tmp_path, monkeypatch)
    assert lines[0] == f"today: {int(listed)}"
    assert any(line.startswith(f"{key}  ") for line in lines) is listed


def test_a_given_day_is_taken_as_it_is(
    world: RtWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    offered(world, "2027-01-15")
    clock(monkeypatch, "tl_mod_assign.cli", "2027-01-16T00:30")
    assert cli_today(world.db, tmp_path, monkeypatch, "--day", "2027-01-16") == ["today: 0"]
