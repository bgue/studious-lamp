"""What starting ``tl`` imports, by module name in a fresh process (P2-TOOLS-CL1).

``jsonschema`` and ``rfc3987_syntax`` are not in ``ABSENT``: ``tl_schema.validation`` still
imports them at its top, outside this piece's paths. The last test holds the parts that are free
of them.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import typer.main
from tl_cli.main import app
from tl_cli.sim_agent import provider
from typer.testing import CliRunner

ABSENT = ("linkml", "linkml_runtime", "mcp", "tl_sim", "tl_api.commands")
SIM_VERBS = {"create", "advance", "inject", "status", "assert", "run", "seed"}

PROBE = """
import json, sys
for name in json.loads(sys.argv[1]):
    __import__(name)
args = json.loads(sys.argv[2])
if args is not None:
    from tl_cli.main import app
    try:
        app(args)
    except SystemExit:
        pass
print("\\n" + json.dumps(sorted(sys.modules)))
"""


def loaded(args: list[str] | None, tmp_path: Path, preload: tuple[str, ...] = ()) -> set[str]:
    """The modules of a new process that imports ``preload`` and then runs ``tl <args>``."""
    env = {**os.environ, "HOME": str(tmp_path), "TL_DB": str(tmp_path / "tl.db")}
    done = subprocess.run(  # noqa: S603 - this interpreter and fixed text
        [sys.executable, "-c", PROBE, json.dumps(preload), json.dumps(args)],
        env=env,
        capture_output=True,
        text=True,
        check=True,
        cwd=tmp_path,
    )
    return set(json.loads(done.stdout.splitlines()[-1]))


def found(modules: set[str], names: tuple[str, ...]) -> list[str]:
    return [n for n in names if any(m == n or m.startswith(n + ".") for m in modules)]


def test_help_imports_none_of_them(tmp_path: Path) -> None:
    modules = loaded(["--help"], tmp_path)
    assert "tl_cli.main" in modules
    assert found(modules, ABSENT) == []


def test_whoami_on_a_ledger_imports_none_of_them(tmp_path: Path) -> None:
    loaded(["init"], tmp_path)
    assert (tmp_path / "tl.db").is_file()
    modules = loaded(["whoami"], tmp_path)
    assert "tl_cli.login" in modules
    assert found(modules, ABSENT) == []


@pytest.mark.parametrize("name", ABSENT)
def test_the_probe_sees_each_name_when_it_is_imported(name: str, tmp_path: Path) -> None:
    assert name in found(loaded(["--help"], tmp_path, preload=(name,)), ABSENT)


def test_compiling_and_validating_modules_import_no_compiler(tmp_path: Path) -> None:
    modules = loaded(
        None,
        tmp_path,
        preload=(
            "tl_core.extypes.provider",
            "tl_mod_documents.derivation.validation",
            "tl_mod_documents.derivation.mapping",
        ),
    )
    names = ("jsonschema", "rfc3987_syntax", "linkml", "linkml_runtime")
    assert found(modules, names) == []


def test_the_sim_group_is_the_real_one_when_looked_into() -> None:
    from tl_sim import cli as sim_cli

    root = typer.main.get_command(app)
    stand_in = root.commands["sim"]  # type: ignore[attr-defined]
    assert stand_in.help == sim_cli.app.info.help
    assert set(stand_in.commands) == SIM_VERBS


def test_naming_the_sim_group_runs_it_and_wires_the_agent_token() -> None:
    from tl_sim import cli as sim_cli

    sim_cli.AGENT_TOKEN_SOURCE = None
    result = CliRunner().invoke(app, ["sim", "statu"])
    assert result.exit_code == 2
    assert "status" in result.output  # the real group's commands, so its suggestion
    assert sim_cli.AGENT_TOKEN_SOURCE is provider


def test_naming_the_sim_group_shows_its_own_options() -> None:
    result = CliRunner().invoke(app, ["sim", "--help"], env={"COLUMNS": "100"})
    assert result.exit_code == 0
    assert "--sim-dir" in result.output  # the real group's option; the stand-in has none
