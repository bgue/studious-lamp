"""Signing an issue step from the command line (P2-QUAL Q3b): without a version the refusal says
what is to be signed; a version older than the traveler is stale."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from tl_adapters.db import DbTarget, create_schema
from tl_cli.main import app
from tl_mod_assign.testing import RtWorld
from tl_mod_quality.testing import provider
from typer.testing import CliRunner, Result


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


@pytest.fixture
def world(new_db: Callable[[], DbTarget], schema_dir: Path) -> RtWorld:
    target = new_db()
    create_schema(target)
    made = RtWorld(target)
    made.people()
    made.editions()
    return made


def test_a_sign_needs_the_version_that_was_read(
    world: RtWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    made = world.call("uma", "RaiseIssue", issue_type="ncr", title="Cracked", severity="minor")
    issue = str(made.stream_id)
    world.call("rob", "RecordIssueStep", issue=issue, step="fix")
    env = {
        "TL_ENV": "dev",
        "TL_DB": str(world.db),
        "TL_SESSION_FILE": str(tmp_path / "session.json"),
        "COLUMNS": "400",
    }

    def sign(*more: str) -> Result:
        argv = ["quality", "sign-step", str(made.key), "--project", "P123", "--actor", "user:con"]
        return CliRunner().invoke(app, [*argv, *more], env=env)

    unnamed = sign()
    assert unnamed.exit_code != 0 and "one of these: Fix (fix)" in unnamed.output, unnamed.output
    asked = sign("--step", "fix")
    assert asked.exit_code != 0 and "recorded by Rob at " in asked.output, asked.output
    found = re.search(r"traveler_version (\d+):", asked.output)
    assert found is not None
    version = found.group(1)
    world.call("ria", "RecordIssueStep", issue=issue, step="fix")
    events = world.count("events")
    stale = sign("--step", "fix", "--traveler-version", version)
    assert stale.exit_code != 0 and "changed since it was read" in stale.output
    assert world.count("events") == events
    first, second = sign("--step", "fix").output.splitlines()  # two facts, two lines
    assert "recorded by Rob at " in first and second.startswith("Fix (fix): recorded by Ria at ")
    done = sign("--step", "fix", "--traveler-version", str(int(version) + 1))
    assert done.exit_code == 0, done.output
    assert world.count("events") > events
