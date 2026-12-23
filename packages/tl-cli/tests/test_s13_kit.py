"""P2-KIT-S13 (F7): every write verb of a kit module refuses an agent before anything else."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from auth_support import sign_in_agent
from tl_adapters.db import DbTarget, create_schema
from tl_cli import kit_group
from tl_cli.main import app
from tl_mod_scaffold._kit import KIT
from tl_testkit.scaffold.scaffold_world import World
from typer.testing import CliRunner

VERBS = kit_group._verbs(KIT, set())  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize("verb", sorted(VERBS))
def test_an_agent_runs_no_write_verb(
    verb: str, new_db: Callable[[], DbTarget], tmp_path: Path
) -> None:
    db = new_db()
    create_schema(db)
    world = World(db)
    world.people()
    env = {"TL_ENV": "dev", "TL_DB": str(db), "TL_SESSION_FILE": str(tmp_path / "s.json")}
    sign_in_agent(env, "agent:nobody")  # a database server takes --actor only from its session
    before = world.count()
    command = VERBS[verb]
    argv = ["scaffold", verb, *(["NO-SUCH-KEY"] if command.target else [])]
    result = CliRunner().invoke(
        app,
        [*argv, "--project", "P123", "--actor", "agent:nobody"],
        env=env,
    )
    assert result.exit_code == 1, result.output
    assert result.output.startswith("error: agent_must_propose:"), result.output
    assert world.count() == before
