"""`tl record show` and `tl wf show` print the shown state of a lapsed permit (P2-READY-T1).

A permit stored Active past its end reads ``Lapsed`` on the ``status:`` line of ``tl record show``
and on the ``state:`` line of ``tl wf show``; a permit still valid reads ``Active``. A record that
is not a permit is printed as it is stored. A hidden permit is missing, as for any unknown key.
The permit ledger is made by ``permit_world.World``; the clock the helper reads is patched.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from auth_support import sign_in
from tl_adapters.db import DbTarget, as_target, create_schema, open_uow
from tl_cli.main import app
from tl_core import shown_state
from tl_core.schema_provider import use_provider
from tl_core.settings.service import set_setting
from tl_mod_permits.handlers import common as common_handlers
from tl_mod_permits.handlers import permit as permit_handlers
from tl_testkit.permits.permit_world import World, shared_provider
from typer.testing import CliRunner, Result

PROJECT = "P123"
PASSWORD = "correct horse battery"
AS_OF = datetime(2026, 3, 4, 5, 6, 59, tzinfo=UTC)
THEN = datetime(2020, 1, 5, 7, 0, tzinfo=UTC)
FAR = datetime(2099, 1, 5, 7, 0, tzinfo=UTC)
runner = CliRunner()


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[World]:
    path = tmp_path / "tl.db"
    target = as_target(str(path))
    create_schema(target)
    made = World(target)
    monkeypatch.setattr(permit_handlers, "now", lambda: made.at)
    monkeypatch.setattr(common_handlers, "now", lambda: made.at)
    monkeypatch.setattr(shown_state, "utcnow", lambda: AS_OF)
    with use_provider(shared_provider()):
        made.people()
        with open_uow(target) as uow:
            set_setting(
                uow, key="project.time_zone", layer="company", value="UTC",
                actor="user:sue", source="test", reason="test",
            )  # fmt: skip
        yield made


def run(db: DbTarget, *argv: str) -> Result:
    result = runner.invoke(app, ["--db", str(db), *argv], env={"TL_ENV": "dev"})
    assert result.exception is None or isinstance(result.exception, SystemExit), result.output
    assert "Traceback" not in result.output
    return result


def key_of(world: World, record: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


def lapsed(world: World) -> str:
    world.at = THEN
    permit = world.active(needed_from="2020-01-05", needed_until="2020-01-06")
    assert world.state(permit) == "Active"
    return permit


def current(world: World) -> str:
    world.at = FAR
    return world.active(needed_from="2099-01-05", needed_until="2099-01-06")


def line_of(output: str, name: str) -> str:
    found = re.findall(rf"^{name}: (.*)$", output, re.MULTILINE)
    assert len(found) == 1, output
    return found[0]


def test_record_show_prints_a_lapsed_permit_as_lapsed(world: World) -> None:
    key = key_of(world, lapsed(world))
    result = run(world.db, "record", "show", "--project", PROJECT, key)
    assert result.exit_code == 0, result.output
    assert line_of(result.output, "status") == "Lapsed"


def test_record_show_prints_a_current_permit_as_active(world: World) -> None:
    key = key_of(world, current(world))
    result = run(world.db, "record", "show", "--project", PROJECT, key)
    assert result.exit_code == 0, result.output
    assert line_of(result.output, "status") == "Active"


def test_wf_show_prints_a_lapsed_permit_as_lapsed(world: World) -> None:
    key = key_of(world, lapsed(world))
    result = run(world.db, "wf", "show", "--project", PROJECT, key)
    assert result.exit_code == 0, result.output
    assert line_of(result.output, "state") == "Lapsed"


def test_wf_show_prints_a_current_permit_as_active(world: World) -> None:
    key = key_of(world, current(world))
    result = run(world.db, "wf", "show", "--project", PROJECT, key)
    assert result.exit_code == 0, result.output
    assert line_of(result.output, "state") == "Active"


def test_a_hidden_permit_is_missing_for_record_show_and_wf_show(
    world: World, tmp_path: Path
) -> None:
    hidden = world.request("dora", for_record_id=world.hidden_record())
    key = key_of(world, hidden)
    env = {"TL_ENV": "dev", "TL_DB": str(world.db), "TL_SESSION_FILE": str(tmp_path / "s.json")}
    sign_in(env, "uma", PASSWORD)  # the lowest viewer: may not read the restricted permit
    for argv in (("record", "show"), ("wf", "show")):
        result = runner.invoke(
            app, ["--db", str(world.db), *argv, "--project", PROJECT, key], env=env
        )
        assert result.exit_code == 1, result.output
        assert result.output == f"error: no record with key {key!r} in project {PROJECT!r}\n"


def test_wf_show_of_a_record_that_is_not_a_permit_is_unchanged(
    new_db: Callable[[], DbTarget], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    # the ledger goes in TL_DB: conftest signs a person in there on Postgres
    env = {"TL_ENV": "dev", "TL_DB": str(new_db())}
    assert runner.invoke(app, ["init"], env=env).exit_code == 0
    made = runner.invoke(
        app, ["record", "create", "--project", PROJECT, "--title", "Plain"], env=env
    )
    assert made.exit_code == 0, made.output
    key = next(x.split()[1] for x in made.stdout.splitlines() if x.startswith("key "))
    monkeypatch.setattr(shown_state, "utcnow", lambda: FAR)

    result = runner.invoke(app, ["wf", "show", "--project", PROJECT, key], env=env)
    assert result.exit_code == 0, result.output
    assert line_of(result.output, "state") == "Draft"
