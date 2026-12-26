"""``jsonschema`` is loaded before a ``tl`` process takes the write lock (P2-TOOLS-CL1).

The CLI imports it when it is first used. A command that writes must have done so before its first
``BEGIN IMMEDIATE``; a command that only reads never does. Each command runs in a new process, as
``tl`` does. There is no list of commands to keep: the ledger's ``write_tx`` runs the import.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from auth_support import bootstrap, login
from filing_support import grant_filing
from thread_cli_support import P, create, thread_env
from tl_adapters.db import open_uow
from tl_cli.main import app
from tl_core.services import proposals
from tl_core.services.commands import CreateRecord
from typer.testing import CliRunner

PROBE = """
import json, os, sys
from sqlalchemy import event
from sqlalchemy.engine import Engine
from tl_cli.main import app

assert "jsonschema" not in sys.modules
out = os.dup(1)


def report(locked, code=None):
    found = {name: name in sys.modules for name in ("jsonschema", "tl_api.commands")}
    os.write(out, ("\\n" + json.dumps({"locked": locked, "code": code, **found})).encode())
    os._exit(0)


def seen(conn, cursor, statement, *rest):
    if statement == "BEGIN IMMEDIATE":
        report(True)


event.listen(Engine, "before_cursor_execute", seen)
try:
    app(sys.argv[1:], prog_name="tl")
except SystemExit as stop:
    report(False, stop.code)
"""


def probe(args: list[str], env: dict[str, str]) -> dict[str, object]:
    """Run ``tl <args>`` up to its first write lock, or to its end, and say what is loaded."""
    done = subprocess.run(  # noqa: S603 - this interpreter and fixed text
        [sys.executable, "-c", PROBE, *args],
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.splitlines()[-1])


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    # a SQLite file: the lock under test is its BEGIN IMMEDIATE
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    values = {
        "TL_DB": str(tmp_path / "tl.db"),
        "TL_ENV": "dev",
        "TL_SESSION_FILE": str(tmp_path / "session.json"),
    }
    assert CliRunner().invoke(app, ["init"], env=values).exit_code == 0
    return values


@pytest.mark.parametrize(
    "line",
    [
        "pset set --project P123 R-1 valve_data size=2",
        "record create --project P123 --title Gate",
        "wf transition --project P123 R-1 submit",
        # a module's own command: nothing of it is listed anywhere
        "qr revoke --project P123 R-1 --reason lost",
    ],
)
def test_a_command_that_writes_has_jsonschema_before_it_takes_the_lock(
    env: dict[str, str], line: str
) -> None:
    found = probe(line.split(), env)
    assert found["locked"] and found["jsonschema"], found


@pytest.mark.parametrize("line", ["whoami", "record show --project P123 R-1"])
def test_a_command_that_only_reads_ends_without_jsonschema(env: dict[str, str], line: str) -> None:
    assert bootstrap(env).exit_code == 0 and login(env).exit_code == 0
    made = CliRunner().invoke(
        app, ["record", "create", "--project", "P123", "--title", "Gate", "--key", "R-1"], env=env
    )
    assert made.exit_code == 0, made.output
    found = probe(line.split(), env)
    assert found == {"locked": False, "code": 0, "jsonschema": False, "tl_api.commands": False}


def test_thread_dispatch_and_proposal_accept_load_the_command_table_before_the_lock(
    tmp_path: Path,
    env: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    values = thread_env(lambda: tmp_path / "thread.db", monkeypatch, tmp_path)
    env = {**env, **values}
    key, other = create(env, "Gate valve"), create(env, "Spool")
    line = f"/link {other}"
    with open_uow(env["TL_DB"]) as uow:
        grant_filing(uow, "triage")
    command = CreateRecord(
        actor="agent:triage",
        source="mcp:triage",
        scope=f"project:{P}",
        record_type="core.Record",
        title="Proposed",
        key="R-3",
    )
    view = proposals.submit(
        lambda readonly=False: open_uow(env["TL_DB"], readonly=readonly),
        tool="create_record",
        agent="agent:triage",
        command=command,
        summary="Create R-3",
    )
    # with --token the command does not preview first, so nothing else has made the runner
    shown = CliRunner().invoke(app, ["thread", "preview", "--project", P, key, line], env=env)
    token = shown.stdout.split()[1]
    args = {
        "thread dispatch": [*("thread", "dispatch", "--project", P, key, line, "--token", token)],
        "proposal accept": ["proposal", "accept", view.proposal_id],
    }
    loaded = {"locked": True, "code": None, "jsonschema": True, "tl_api.commands": True}
    assert {path: probe(line, env) for path, line in args.items()} == {p: loaded for p in args}
