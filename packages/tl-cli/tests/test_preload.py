"""No slow import under the ledger's write lock (P2-TOOLS-CL1 fix round 1, F2).

``tl`` imports ``jsonschema`` and ``tl_api.commands`` when they are first used. Every command
below must have done so before its first ``BEGIN IMMEDIATE``. A process is forked for each, from
one that has imported ``tl`` and opened nothing, so each starts as a new ``tl`` does. The
arguments are made up, so a command may refuse them before it takes the lock: then the modules are
read when it ends, which still shows that the import is in front of the command's function.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from filing_support import grant_filing
from thread_cli_support import P, create, thread_env
from tl_adapters.db import open_uow
from tl_cli.main import app
from tl_core.services import proposals
from tl_core.services.commands import CreateRecord
from typer.testing import CliRunner

#: The commands that write and reach ``validate_psets``, the mapping or schema check, or
#: ``tl_api.commands``. Their arguments are made up from their required parameters.
COMMANDS = """
awp rollup
awp cwa define | awp cwa revise | awp cwa retire
awp cwp create | awp cwp revise | awp cwp allocate | awp cwp move | awp cwp void
awp iwp create | awp iwp item-create | awp iwp add-scope | awp iwp remove-scope | awp iwp pin
awp iwp split | awp iwp move | awp iwp cancel | awp iwp sign-off | awp iwp issue | awp iwp hold
awp iwp release-hold | awp iwp start-work | awp iwp complete-field | awp iwp item-move
awp iwp step
awp package record | awp package update | awp package void
awp path define | awp path move
awp wbs define | awp wbs revise | awp wbs retire | awp wbs map
awp week open | awp week commit | awp week outcome | awp week close
checklist create | checklist edit | checklist publish | checklist retire
comm raise | comm submit | comm review | comm return | comm issue | comm assess | comm close
comm legal
constraint raise | constraint assign | constraint clear | constraint withdraw
corr receive | corr triage | corr draft | corr issue | corr respond | corr close | corr void
corr mail ingest
derive start | derive cancel | derive validate | derive publish | derive compensate
derive schema register
doc register | doc supersede | doc void | doc import
doc rev issue | doc rev supersede | doc rev void
enrich accept | enrich run
form publish | form fill | form submit | form review | form record
gastest record
insp plan | insp schedule | insp record | insp verify | insp cancel
intake accept | intake reject | intake code revoke
isolation apply | isolation verify | isolation remove
load extract | load profile | load plan | load load | load reconcile | load compensate
mat receipt inspect | mat receipt accept | mat receipt reject | mat receipt void
permit request | permit approve | permit reject | permit issue | permit revalidate
permit suspend | permit resume | permit handback | permit close | permit cancel
pset set
punch raise | punch edit | punch clear | punch verify | punch reopen | punch void
record create
req raise-labor | req edit | req approve | req reject | req cancel
review open | review close | review override
rfi raise | rfi submit | rfi return | rfi issue | rfi answer | rfi review | rfi reissue
rfi close | rfi escalate
schema package submit | schema package changes | schema package approve
schema package publish | schema package deprecate | schema package retire
schema waiver approve | schema waiver revoke
tag create | tag reclassify | tag rename | tag split | tag merge | tag import
techreg import
transmittal issue | transmittal answer | transmittal close | transmittal void
wf transition
wo schedule | wo start | wo complete | wo close
xer publish | xer void
"""

PROBE = """
import importlib.abc, importlib.util, json, os, sys
import typer.main
from sqlalchemy import event
from sqlalchemy.engine import Engine
from tl_cli.main import app

rows, extra, files = json.loads(sys.argv[1]), json.loads(sys.argv[2]), sys.argv[3]
root = typer.main.get_command(app)


class Empty(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    # an empty jsonschema: whether it was imported is all that is asked, and the real one takes
    # most of a second in every child
    def find_spec(self, name, path, target=None):
        return importlib.util.spec_from_loader(name, self) if name == "jsonschema" else None

    def exec_module(self, module):
        # what tl_schema.validation takes from it
        module.Draft202012Validator = lambda document: type(
            "Passes", (), {"iter_errors": lambda self, value: []}
        )()


assert "jsonschema" not in sys.modules
sys.meta_path.insert(0, Empty())


def made_up(path):
    command = root
    for name in path.split():
        command = command.commands[name]
    args = path.split()
    for param in command.params:
        if not param.required:
            continue
        kind = param.type.name
        if kind in ("path", "file", "filename", "directory"):
            value = files
        elif kind == "choice":
            value = param.type.choices[0]
        elif kind.startswith(("int", "float")):
            value = "1"
        else:
            value = "x"
        if param.param_type_name != "option":
            args.append(value)
        elif param.is_flag:
            args.append(param.opts[0])
        else:
            args += [param.opts[0], value]
    return args


def first_write(args):
    read, write = os.pipe()
    child = os.fork()
    if child:
        os.close(write)
        with os.fdopen(read) as out:
            text = out.read()
        os.waitpid(child, 0)
        return json.loads(text)
    os.close(read)

    def report(locked):
        found = {name: name in sys.modules for name in ("jsonschema", "tl_api.commands")}
        os.write(write, json.dumps({"locked": locked, **found}).encode())
        os._exit(0)

    def seen(conn, cursor, statement, *rest):
        if statement == "BEGIN IMMEDIATE":
            report(True)

    event.listen(Engine, "before_cursor_execute", seen)
    quiet = os.open(os.devnull, os.O_WRONLY)
    os.dup2(quiet, 1)
    os.dup2(quiet, 2)
    try:
        root.main(args, prog_name="tl")
    except BaseException:
        pass
    report(False)


print("\\n" + json.dumps({path: first_write(extra.get(path) or made_up(path)) for path in rows}))
"""

Seen = dict[str, dict[str, bool]]


def probe(
    rows: list[str], extra: dict[str, list[str]], tmp_path: Path, env: dict[str, str]
) -> Seen:
    files = tmp_path / "input.json"
    files.write_text("{}", encoding="utf-8")
    done = subprocess.run(  # noqa: S603 - this interpreter and fixed text
        [sys.executable, "-c", PROBE, json.dumps(rows), json.dumps(extra), str(files)],
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        check=False,
        cwd=tmp_path,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.splitlines()[-1])


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    # a SQLite file: the lock under test is its BEGIN IMMEDIATE
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    values = {"TL_DB": str(tmp_path / "tl.db"), "HOME": str(tmp_path), "TL_ENV": "dev"}
    assert CliRunner().invoke(app, ["init"], env=values).exit_code == 0
    return values


def test_jsonschema_is_loaded_before_each_command_takes_the_write_lock(
    tmp_path: Path, env: dict[str, str]
) -> None:
    rows = [row.strip() for row in COMMANDS.replace("\n", "|").split("|") if row.strip()]
    seen = probe(rows, {}, tmp_path, env)
    assert [path for path, found in seen.items() if not found["jsonschema"]] == []
    # the probe does see the lock: these get as far as taking it
    assert [p for p in ("record create", "wf transition") if not seen[p]["locked"]] == []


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
    seen = probe(list(args), args, tmp_path, env)
    loaded = {"locked": True, "jsonschema": True, "tl_api.commands": True}
    assert seen == {path: loaded for path in args}
