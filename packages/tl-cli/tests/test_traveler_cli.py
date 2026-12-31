"""`tl traveler ls|show` (P2-RT1-T4): the read verbs over the walk world, on a file ledger.

The world is ``WalkWorld`` (two scope items, a restricted one with ``SECRET_WORD`` in its title,
and a traveler on each); the classes are set by ``classify``. Each read runs in-process through
``CliRunner`` signed in as the person it names, so the viewer is that person's. The route package
is installed with ``provider``. Nothing here writes through the CLI.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from auth_support import sign_in
from tl_adapters.db import as_target, create_schema
from tl_cli.main import app
from tl_core.auth.errors import ForbiddenError
from tl_mod_assign.testing import provider
from tl_mod_assign.walk_world import MISSING_KEY, SECRET_WORD, WalkWorld
from tl_mod_route import cli as route_cli
from typer.testing import CliRunner, Result

PASSWORD = "correct horse battery"
HEX32 = re.compile(r"\b[0-9a-f]{32}\b")


class Cli:
    """``tl --db DB traveler ...`` through CliRunner; each person has a session file of its own."""

    def __init__(self, db: Path, tmp_path: Path) -> None:
        self.db = db
        self.tmp = tmp_path
        self.env = {"TL_ENV": "dev", "TL_SESSION_FILE": str(tmp_path / "session.json")}

    def run(self, *argv: str, env: dict[str, str] | None = None) -> Result:
        result = CliRunner().invoke(
            app, ["--db", str(self.db), "traveler", *argv], env=env or self.env
        )
        assert result.exception is None or isinstance(result.exception, SystemExit), result.output
        assert "Traceback" not in result.stdout + result.stderr
        assert not HEX32.search(result.stdout + result.stderr), result.stdout
        return result

    def as_person(self, name: str) -> dict[str, str]:
        env = {
            "TL_ENV": "dev",
            "TL_DB": str(self.db),
            "TL_SESSION_FILE": str(self.tmp / f"session-{name}.json"),
        }
        sign_in(env, name, PASSWORD)
        return env

    def read(self, name: str, *argv: str) -> Result:
        """A read as ``name``: signed in, and ``--actor`` names that same person."""
        return self.run(*argv, "--actor", f"user:{name}", env=self.as_person(name))


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


@pytest.fixture
def world(tmp_path: Path, schema_dir: Path, monkeypatch: pytest.MonkeyPatch) -> WalkWorld:
    target = as_target(str(tmp_path / "tl.db"))
    create_schema(target)
    made = WalkWorld(target)
    made.people()
    made.editions()
    made.build()
    made.classify(monkeypatch)
    return made


@pytest.fixture
def cli(tmp_path: Path, world: WalkWorld) -> Cli:
    return Cli(tmp_path / "tl.db", tmp_path)


def key_of(world: WalkWorld, record: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


def ls_lines(cli: Cli, who: str = "rob", *extra: str) -> tuple[int, list[str]]:
    result = cli.read(who, "ls", "--project", "P123", *extra)
    assert result.exit_code == 0, result.stdout
    lines = result.stdout.splitlines()
    total = int(lines[0].removeprefix("travelers: "))
    return total, lines[1:]


def show(cli: Cli, key: str, who: str = "rob") -> Result:
    return cli.read(who, "show", key, "--project", "P123")


# --- ls -------------------------------------------------------------------------------------------


def test_ls_prints_the_open_traveler_line(cli: Cli, world: WalkWorld) -> None:
    key = key_of(world, world.open_traveler)
    subject = key_of(world, world.open_item)
    total, lines = ls_lines(cli)
    assert total == 1
    assert lines == [f"{key}  Open  0/6  concrete-pour v1  {subject}"]


def test_ls_state_filter_and_subject_filter(cli: Cli, world: WalkWorld) -> None:
    subject = key_of(world, world.open_item)
    assert ls_lines(cli, "rob", "--state", "Open")[0] == 1
    assert ls_lines(cli, "rob", "--state", "Complete")[0] == 0
    assert ls_lines(cli, "rob", "--subject", subject)[0] == 1
    assert ls_lines(cli, "rob", "--subject", "P123-ITM-9999") == (0, [])


def test_ls_empty_project_prints_zero(cli: Cli) -> None:
    result = cli.read("rob", "ls", "--project", "P999")
    assert result.exit_code == 0, result.stdout
    assert result.stdout == "travelers: 0\n"


def test_ls_bad_state_is_a_usage_error(cli: Cli) -> None:
    result = cli.read("rob", "ls", "--project", "P123", "--state", "Bogus")
    assert result.exit_code == 2
    assert "--state" in result.stderr or "--state" in result.stdout


# --- show -----------------------------------------------------------------------------------------


def test_show_prints_the_open_traveler(cli: Cli, world: WalkWorld) -> None:
    key = key_of(world, world.open_traveler)
    subject = key_of(world, world.open_item)
    result = show(cli, key, "uma")
    assert result.exit_code == 0, result.stdout
    lines = result.stdout.splitlines()
    assert lines[0] == f"traveler {key}"
    assert lines[1] == "state  Open"
    assert lines[2] == "route  concrete-pour v1 (co.acme.routes@1.0.0)"
    assert lines[3] == f"item  {subject}  Slab pour"
    assert lines[4] == "place  -"
    assert lines[5] == "steps  0 of 6 confirmed"
    assert lines[6:] == [
        "  Formwork  ready  -/- -",
        "  Reinforcement  ready  -/- -",
        "  Embeds  ready  -/- -",
        "  Pre-pour hold  ready  -/- -",
        "  Pour  not_ready  -/12 m3",
        "  Cure  not_ready  -/- -",
    ]


def test_show_prints_a_held_step_with_its_reason(cli: Cli, world: WalkWorld) -> None:
    key = key_of(world, world.open_traveler)
    world.call(
        "dora",
        "HoldStep",
        traveler_id=world.open_traveler,
        step_key="formwork",
        reason="Check the forms",
    )
    result = show(cli, key, "uma")
    assert result.exit_code == 0, result.stdout
    assert result.stdout.splitlines()[6:8] == [
        "  Formwork  held  -/- -  held: Check the forms",
        "  Reinforcement  ready  -/- -",
    ]
    assert "refused:" not in result.stdout


def test_show_missing_key_is_no_traveler(cli: Cli) -> None:
    result = show(cli, MISSING_KEY, "uma")
    assert result.exit_code == 1
    assert result.stderr == f"error: no traveler {MISSING_KEY}\n"


# --- the walk: what a reader may see --------------------------------------------------------------


def test_the_restricted_traveler_is_absent_for_a_plain_user(cli: Cli, world: WalkWorld) -> None:
    open_key = key_of(world, world.open_traveler)
    secret_key = key_of(world, world.secret_traveler)
    total, lines = ls_lines(cli, "rob")
    assert total == 1
    assert [line.split("  ")[0] for line in lines] == [open_key]
    assert SECRET_WORD not in cli.read("rob", "ls", "--project", "P123").stdout
    hidden = show(cli, secret_key, "rob")
    missing = show(cli, MISSING_KEY, "rob")
    assert hidden.exit_code == missing.exit_code == 1
    assert hidden.stdout == missing.stdout == ""
    assert hidden.stderr == f"error: no traveler {secret_key}\n"
    assert missing.stderr == f"error: no traveler {MISSING_KEY}\n"
    assert hidden.stderr.replace(secret_key, MISSING_KEY) == missing.stderr


@pytest.mark.parametrize("who", ["dora", "ada"])
def test_a_reader_who_may_read_the_item_sees_both(cli: Cli, world: WalkWorld, who: str) -> None:
    total, lines = ls_lines(cli, who)
    assert total == 2
    assert len(lines) == 2
    secret_key = key_of(world, world.secret_traveler)
    result = show(cli, secret_key, who)
    assert result.exit_code == 0, result.stdout
    assert result.stdout.splitlines()[0] == f"traveler {secret_key}"


# --- the word is checked first -------------------------------------------------------------------


def test_a_refused_word_stops_the_read(
    cli: Cli, world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*args: Any, **kwargs: Any) -> None:
        raise ForbiddenError("the actor does not hold the word")

    monkeypatch.setattr(route_cli, "require_word", refuse)
    key = key_of(world, world.open_traveler)
    for argv in (["ls", "--project", "P123"], ["show", key, "--project", "P123"]):
        result = cli.read("rob", *argv)
        assert result.exit_code == 1
        assert result.stderr.startswith("error: forbidden: ")
        assert result.stdout == ""


# --- the verbs of the group -----------------------------------------------------------------------


def test_the_group_holds_the_two_reads_and_the_three_acts() -> None:
    names = sorted(str(c.name) for c in route_cli.traveler_app.registered_commands)
    assert names == [
        "confirm",
        "due",
        "location",
        "ls",
        "preview",
        "reconfigure",
        "refuse",
        "show",
        "void",
    ]
