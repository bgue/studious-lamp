"""``tl scaffold`` counts due and overdue from the site's day (P2-SITEFORMS-S14d round 2). The
clock is patched and the days are far from any day the test can run on."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from tl_adapters.db import DbTarget, create_schema
from tl_cli.main import app
from tl_testkit.scaffold.scaffold_world import World
from typer.testing import CliRunner

DUE = "2090-01-22"


@pytest.mark.parametrize(
    ("now", "due", "overdue"),
    [
        (datetime(2090, 1, 23, 2, tzinfo=UTC), 1, 0),  # Toronto 21:00 on the due day
        (datetime(2090, 1, 23, 12, tzinfo=UTC), 1, 1),
    ],
)
def test_the_lists_count_from_the_site_day(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, now: datetime, due: int, overdue: int
) -> None:
    db: DbTarget = tmp_path / "tl.db"
    create_schema(db)
    world = World(db)
    world.people()
    world.standing_due(DUE)
    monkeypatch.setattr("tl_core.kit.common.utcnow", lambda: now)
    env = {"TL_ENV": "dev", "TL_DB": str(db), "TL_SESSION_FILE": str(tmp_path / "s.json")}

    def run(*argv: str) -> str:
        more = ["--project", "P123", "--actor", "user:uma"]
        result = CliRunner().invoke(app, ["scaffold", *argv, *more], env=env)
        assert result.exit_code == 0, result.output
        return result.output

    assert json.loads(run("list", "--filter", "overdue=true", "--json"))["total"] == overdue
    assert json.loads(run("due", "--json"))["total"] == due
    assert len(run("export", "--filter", "overdue=true").splitlines()) == 1 + overdue
