"""`tl assign ls|show-assignment|today` (P2-RT1-T4): the read verbs on the walk world.

The world is ``WalkWorld``: two scope items (the second one restricted, with ``SECRET_WORD`` in its
title), a traveler on each and an assignment of two steps on each, offered by ``uma`` to ``rob``.
Reads run in-process through ``CliRunner`` signed in as the person they name. The route package is
installed with ``provider``. Nothing here writes through the CLI.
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
from tl_mod_assign import cli as assign_cli
from tl_mod_assign.testing import provider
from tl_mod_assign.walk_world import MISSING_KEY, SECRET_WORD, WalkWorld
from typer.testing import CliRunner, Result

PASSWORD = "correct horse battery"
HEX32 = re.compile(r"\b[0-9a-f]{32}\b")
#: The window of the offered work (``WalkWorld.offer``) and a day inside it, and one outside.
WINDOW = ("2026-12-02", "2026-12-03")
INSIDE = "2026-12-02"
OUTSIDE = "2026-12-10"


class Cli:
    """``tl --db DB assign ...`` through CliRunner; each person has a session file of its own."""

    def __init__(self, db: Path, tmp_path: Path) -> None:
        self.db = db
        self.tmp = tmp_path
        self.env = {"TL_ENV": "dev", "TL_SESSION_FILE": str(tmp_path / "session.json")}

    def run(self, *argv: str, env: dict[str, str] | None = None) -> Result:
        result = CliRunner().invoke(
            app, ["--db", str(self.db), "assign", *argv], env=env or self.env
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


def traveler_key_of(world: WalkWorld, assignment: str) -> str:
    return str(
        world.scalar(
            "SELECT tr.key FROM cur_assign_assignment a JOIN cur_core_record tr "
            "ON tr.id = a.traveler_id WHERE a.id = :i",
            i=assignment,
        )
    )


def ls_lines(cli: Cli, who: str = "rob", *extra: str) -> tuple[int, list[str]]:
    result = cli.read(who, "ls", "--project", "P123", *extra)
    assert result.exit_code == 0, result.stdout
    lines = result.stdout.splitlines()
    total = int(lines[0].removeprefix("assignments: "))
    return total, lines[1:]


def today_lines(cli: Cli, who: str, day: str) -> tuple[int, list[str]]:
    result = cli.read(who, "today", "--project", "P123", "--day", day)
    assert result.exit_code == 0, result.stdout
    lines = result.stdout.splitlines()
    return int(lines[0].removeprefix("today: ")), lines[1:]


# --- ls -------------------------------------------------------------------------------------------


def test_ls_prints_the_offered_assignment_line(cli: Cli, world: WalkWorld) -> None:
    key = key_of(world, world.open_assignment)
    traveler = traveler_key_of(world, world.open_assignment)
    total, lines = ls_lines(cli)
    assert total == 1
    assert lines == [f"{key}  Offered  user:rob  {WINDOW[0]} to {WINDOW[1]}  2 lines  {traveler}"]


def test_ls_filters_by_state_assignee_and_day(cli: Cli) -> None:
    assert ls_lines(cli, "rob", "--state", "Offered")[0] == 1
    assert ls_lines(cli, "rob", "--state", "Done")[0] == 0
    assert ls_lines(cli, "rob", "--assignee", "user:rob")[0] == 1
    assert ls_lines(cli, "rob", "--assignee", "user:ria")[0] == 0
    assert ls_lines(cli, "rob", "--on", INSIDE)[0] == 1
    assert ls_lines(cli, "rob", "--on", OUTSIDE)[0] == 0


def test_ls_empty_project_prints_zero(cli: Cli) -> None:
    result = cli.read("rob", "ls", "--project", "P999")
    assert result.exit_code == 0, result.stdout
    assert result.stdout == "assignments: 0\n"


@pytest.mark.parametrize(
    "argv",
    [
        ["--state", "Bogus"],
        ["--on", "02-12-2026"],
        ["--on", "2026-13-01"],
    ],
)
def test_a_bad_state_or_day_is_a_usage_error(cli: Cli, argv: list[str]) -> None:
    result = cli.read("rob", "ls", "--project", "P123", *argv)
    assert result.exit_code == 2, result.stdout
    assert "Traceback" not in result.stderr


# --- show -----------------------------------------------------------------------------------------


def test_show_prints_the_assignment_and_its_lines(cli: Cli, world: WalkWorld) -> None:
    key = key_of(world, world.open_assignment)
    result = cli.read("rob", "show-assignment", key, "--project", "P123")
    assert result.exit_code == 0, result.stdout
    assert result.stdout.splitlines() == [
        f"assignment {key}",
        "state  Offered",
        "assignee  user:rob",
        f"window  {WINDOW[0]} to {WINDOW[1]}",
        "shift  -",
        "place  -",
        "offered by  user:uma",
        "accepted  -",
        "done  -",
        "confirmed  -  -",
        "cancelled  -",
        "  1  Formwork  ready  - -",
        "  2  Reinforcement  ready  - -",
    ]


def test_show_missing_key_is_no_assignment(cli: Cli) -> None:
    result = cli.read("rob", "show-assignment", MISSING_KEY, "--project", "P123")
    assert result.exit_code == 1
    assert result.stderr == f"error: no assignment {MISSING_KEY}\n"


# --- today ----------------------------------------------------------------------------------------


def test_today_lists_the_actors_own_open_work_with_its_lines(cli: Cli, world: WalkWorld) -> None:
    key = key_of(world, world.open_assignment)
    count, lines = today_lines(cli, "rob", INSIDE)
    assert count == 1
    assert lines[0].startswith(f"{key}  Offered  user:rob  ")
    assert lines[1:] == ["  1  Formwork  ready  - -", "  2  Reinforcement  ready  - -"]


def test_today_is_empty_for_someone_else_and_outside_the_window(cli: Cli) -> None:
    assert today_lines(cli, "uma", INSIDE) == (0, [])
    assert today_lines(cli, "rob", OUTSIDE) == (0, [])


def test_today_without_a_day_reads_the_clock_and_prints_a_count(cli: Cli) -> None:
    result = cli.read("rob", "today", "--project", "P123")
    assert result.exit_code == 0, result.stdout
    assert result.stdout.startswith("today: ")


# --- the walk: what a reader may see --------------------------------------------------------------


def test_the_restricted_assignment_is_absent_for_a_plain_user(cli: Cli, world: WalkWorld) -> None:
    open_key = key_of(world, world.open_assignment)
    secret_key = key_of(world, world.secret_assignment)
    total, lines = ls_lines(cli, "rob")
    assert total == 1
    assert [line.split("  ")[0] for line in lines] == [open_key]
    assert SECRET_WORD not in cli.read("rob", "ls", "--project", "P123").stdout
    assert today_lines(cli, "rob", INSIDE)[0] == 1
    hidden = cli.read("rob", "show-assignment", secret_key, "--project", "P123")
    missing = cli.read("rob", "show-assignment", MISSING_KEY, "--project", "P123")
    assert hidden.exit_code == missing.exit_code == 1
    assert hidden.stdout == missing.stdout == ""
    assert hidden.stderr == f"error: no assignment {secret_key}\n"
    assert missing.stderr == f"error: no assignment {MISSING_KEY}\n"
    assert hidden.stderr.replace(secret_key, MISSING_KEY) == missing.stderr


@pytest.mark.parametrize("who", ["dora", "ada"])
def test_a_reader_who_may_read_the_item_sees_both(cli: Cli, world: WalkWorld, who: str) -> None:
    total, lines = ls_lines(cli, who)
    assert total == 2
    assert len(lines) == 2
    secret_key = key_of(world, world.secret_assignment)
    result = cli.read(who, "show-assignment", secret_key, "--project", "P123")
    assert result.exit_code == 0, result.stdout
    assert result.stdout.splitlines()[0] == f"assignment {secret_key}"


# --- the word is checked first -------------------------------------------------------------------


def test_a_refused_word_stops_every_read(
    cli: Cli, world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*args: Any, **kwargs: Any) -> None:
        raise ForbiddenError("the actor does not hold the word")

    monkeypatch.setattr(assign_cli, "require_word", refuse)
    key = key_of(world, world.open_assignment)
    for argv in (
        ["ls", "--project", "P123"],
        ["show-assignment", key, "--project", "P123"],
        ["today", "--project", "P123", "--day", INSIDE],
    ):
        result = cli.read("rob", *argv)
        assert result.exit_code == 1
        assert result.stderr.startswith("error: forbidden: ")
        assert result.stdout == ""


# --- the group holds no write verb ---------------------------------------------------------------


def test_the_group_holds_only_the_three_reads() -> None:
    names = sorted(str(c.name) for c in assign_cli.assign_app.registered_commands)
    assert names == ["ls", "show-assignment", "today"]
