"""`tl traveler preview|reconfigure|due|location` (P2-RT2A W6d): the four verbs over the walk
world, on a file ledger. The route ``co.acme.routes`` has a version 2 in a package of its own
(the same steps), so a traveler on version 1 is behind. Each verb runs in-process through
``CliRunner``, signed in as the person it names. Nothing here calls the API.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml
from test_traveler_cli import Cli, key_of  # pyright: ignore[reportMissingImports]
from tl_adapters.db import as_target, create_schema
from tl_cli import session
from tl_cli.main import app
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import require_command_access
from tl_mod_assign.testing import provider
from tl_mod_assign.walk_world import MISSING_KEY, SECRET_WORD, WalkWorld
from tl_mod_route import cli as route_cli
from tl_mod_route import reconfigure_reads
from typer.testing import CliRunner, Result

PROJECT = ["--project", "P123"]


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


def publish_version_two(schema_dir: Path) -> None:
    """Route version 2 in ``co.acme.routes@1.1.0``: the same steps, so only the version differs."""
    data = yaml.safe_load((schema_dir / "co.acme.routes@1.0.0.yaml").read_text(encoding="utf-8"))
    data["version"] = "1.1.0"
    data["routes"][0]["version"] = 2
    (schema_dir / "co.acme.routes@1.1.0.yaml").write_text(
        yaml.safe_dump(data, sort_keys=False), encoding="utf-8"
    )


def go(cli: Cli, who: str, *argv: str, stdin: str = "") -> Result:
    """``tl traveler ...`` as ``who`` (signed in, ``--actor`` names the same person), with ``stdin``
    as the answers to its questions."""
    result = CliRunner().invoke(
        app,
        ["--db", str(cli.db), "traveler", *argv, "--actor", f"user:{who}"],
        env=cli.as_person(who),
        input=stdin,
    )
    assert result.exception is None or isinstance(result.exception, SystemExit), result.output
    assert "Traceback" not in result.stdout + result.stderr
    return result


def traveler_version(world: WalkWorld, traveler: str) -> int:
    return int(
        world.scalar("SELECT route_version FROM cur_route_traveler WHERE id = :i", i=traveler)
    )


# --- preview --------------------------------------------------------------------------------------


def test_preview_prints_the_target_and_the_lines_of_the_plan(
    cli: Cli, world: WalkWorld, schema_dir: Path
) -> None:
    publish_version_two(schema_dir)
    key = key_of(world, world.open_traveler)
    result = go(cli, "dora", "preview", key, *PROJECT)
    assert result.exit_code == 0, result.stdout
    lines = result.stdout.splitlines()
    assert lines[:9] == [
        f"traveler {key}",
        "target  co.acme.routes@1.1.0 v2",
        "route changes  none",
        "added  none",
        "dropped  none",
        "changed  none",
        "differences  none",
        "planned quantities  none",
        "kept  none",
    ]
    assert lines[9] == "inspections to plan  none"
    assert lines[10] == "inspections to cancel  none"
    assert lines[11].startswith("earned before  ")
    assert lines[12].startswith("earned after  ")
    assert lines[13] in ("completes the traveler  yes", "completes the traveler  no")
    assert len(lines) == 14


def test_preview_without_a_target_is_the_highest_version(
    cli: Cli, world: WalkWorld, schema_dir: Path
) -> None:
    publish_version_two(schema_dir)
    key = key_of(world, world.open_traveler)
    highest = go(cli, "dora", "preview", key, *PROJECT)
    named = go(cli, "dora", "preview", key, *PROJECT, "--to", "2")
    assert highest.exit_code == named.exit_code == 0, highest.stdout
    assert highest.stdout == named.stdout


def test_preview_writes_nothing(cli: Cli, world: WalkWorld, schema_dir: Path) -> None:
    publish_version_two(schema_dir)
    key = key_of(world, world.open_traveler)
    before = (world.count("events"), traveler_version(world, world.open_traveler))
    assert go(cli, "dora", "preview", key, *PROJECT).exit_code == 0
    assert (world.count("events"), traveler_version(world, world.open_traveler)) == before


def test_preview_of_a_hidden_traveler_is_a_missing_key(
    cli: Cli, world: WalkWorld, schema_dir: Path
) -> None:
    publish_version_two(schema_dir)
    secret = key_of(world, world.secret_traveler)
    hidden = go(cli, "rob", "preview", secret, *PROJECT)
    missing = go(cli, "rob", "preview", MISSING_KEY, *PROJECT)
    assert hidden.exit_code == missing.exit_code == 1
    assert hidden.stdout == missing.stdout == ""
    assert hidden.stderr == f"error: no traveler {secret}\n"
    assert missing.stderr == f"error: no traveler {MISSING_KEY}\n"
    assert SECRET_WORD not in hidden.stderr + missing.stderr


def test_preview_with_a_null_character_is_a_missing_key(cli: Cli, world: WalkWorld) -> None:
    result = go(cli, "dora", "preview", "P123-TRV\x00", *PROJECT)
    assert result.exit_code == 1
    assert result.stderr.startswith("error: no traveler P123-TRV")
    assert "\x00" not in result.stderr


def test_preview_of_an_unknown_target_is_an_error(cli: Cli, world: WalkWorld) -> None:
    key = key_of(world, world.open_traveler)
    result = go(cli, "dora", "preview", key, *PROJECT, "--to", "9")
    assert result.exit_code == 1
    assert result.stderr.startswith("error: ")


def test_preview_refused_without_the_view_word(
    cli: Cli, world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise ForbiddenError("the actor does not hold the word")

    monkeypatch.setattr(route_cli, "require_word", refuse)
    key = key_of(world, world.open_traveler)
    result = go(cli, "rob", "preview", key, *PROJECT)
    assert result.exit_code == 1
    assert result.stderr.startswith("error: forbidden: ")
    assert result.stdout == ""


# --- reconfigure ----------------------------------------------------------------------------------


def test_reconfigure_with_yes_moves_the_traveler(
    cli: Cli, world: WalkWorld, schema_dir: Path
) -> None:
    publish_version_two(schema_dir)
    key = key_of(world, world.open_traveler)
    result = go(cli, "dora", "reconfigure", key, *PROJECT, "--reason", "new rev", "--yes")
    assert result.exit_code == 0, result.stdout
    lines = result.stdout.splitlines()
    assert lines[0] == f"traveler {key}"
    assert lines[1] == "target  co.acme.routes@1.1.0 v2"
    assert lines[-1].startswith(f"reconfigured {key}  version ")
    assert traveler_version(world, world.open_traveler) == 2


def test_reconfigure_asks_and_a_no_writes_nothing(
    cli: Cli, world: WalkWorld, schema_dir: Path
) -> None:
    publish_version_two(schema_dir)
    key = key_of(world, world.open_traveler)
    before = world.count("events")
    result = go(cli, "dora", "reconfigure", key, *PROJECT, "--reason", "new rev", stdin="n\n")
    assert result.exit_code == 1, result.stdout
    assert "reconfigure this traveler?" in result.stdout
    assert "Aborted" in result.stdout + result.stderr
    assert world.count("events") == before
    assert traveler_version(world, world.open_traveler) == 1


def test_reconfigure_asks_and_a_yes_moves_the_traveler(
    cli: Cli, world: WalkWorld, schema_dir: Path
) -> None:
    publish_version_two(schema_dir)
    key = key_of(world, world.open_traveler)
    result = go(cli, "dora", "reconfigure", key, *PROJECT, "--reason", "new rev", stdin="y\n")
    assert result.exit_code == 0, result.stdout
    assert "reconfigure this traveler?" in result.stdout
    assert traveler_version(world, world.open_traveler) == 2


def test_reconfigure_sends_the_hash_of_the_preview_it_printed(
    cli: Cli, world: WalkWorld, schema_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    publish_version_two(schema_dir)
    key = key_of(world, world.open_traveler)
    real = reconfigure_reads.preview

    def other_hash(*args: object, **kwargs: object) -> object:
        found = real(*args, **kwargs)  # type: ignore[arg-type]
        assert found is not None
        return type(found)(**{**found.__dict__, "delta_hash": "0" * 64})

    monkeypatch.setattr(reconfigure_reads, "preview", other_hash)
    result = go(cli, "dora", "reconfigure", key, *PROJECT, "--reason", "new rev", "--yes")
    assert result.exit_code == 1
    assert result.stderr.startswith("error: the traveler changed; preview again")
    assert traveler_version(world, world.open_traveler) == 1


def test_reconfigure_refused_without_the_word_writes_nothing(
    cli: Cli, world: WalkWorld, schema_dir: Path
) -> None:
    publish_version_two(schema_dir)
    key = key_of(world, world.open_traveler)
    before = world.count("events")
    result = go(cli, "rob", "reconfigure", key, *PROJECT, "--reason", "new rev", "--yes")
    assert result.exit_code == 1
    assert result.stderr.startswith("error: forbidden: ")
    assert world.count("events") == before
    assert traveler_version(world, world.open_traveler) == 1


def test_reconfigure_of_a_hidden_traveler_is_a_missing_key(
    cli: Cli, world: WalkWorld, schema_dir: Path
) -> None:
    publish_version_two(schema_dir)
    secret = key_of(world, world.secret_traveler)
    before = world.count("events")
    result = go(cli, "rob", "reconfigure", secret, *PROJECT, "--reason", "r", "--yes")
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == f"error: no traveler {secret}\n"
    assert world.count("events") == before


# --- due ------------------------------------------------------------------------------------------


def test_due_is_empty_while_no_newer_version_exists(cli: Cli, world: WalkWorld) -> None:
    result = go(cli, "dora", "due", *PROJECT)
    assert result.exit_code == 0, result.stdout
    assert result.stdout == ""


def test_due_lists_the_behind_traveler_by_key(cli: Cli, world: WalkWorld, schema_dir: Path) -> None:
    publish_version_two(schema_dir)
    key = key_of(world, world.open_traveler)
    subject = key_of(world, world.open_item)
    result = go(cli, "rob", "due", *PROJECT)
    assert result.exit_code == 0, result.stdout
    assert result.stdout.splitlines() == [f"{key}  {subject}  v1  version"]


def test_due_leaves_out_a_hidden_traveler(cli: Cli, world: WalkWorld, schema_dir: Path) -> None:
    publish_version_two(schema_dir)
    key = key_of(world, world.open_traveler)
    secret = key_of(world, world.secret_traveler)
    rob = go(cli, "rob", "due", *PROJECT)
    assert rob.exit_code == 0, rob.stdout
    assert [line.split("  ")[0] for line in rob.stdout.splitlines()] == [key]
    assert secret not in rob.stdout
    assert SECRET_WORD not in rob.stdout


def test_due_pages_by_key_with_next(cli: Cli, world: WalkWorld, schema_dir: Path) -> None:
    publish_version_two(schema_dir)
    first = go(cli, "dora", "due", *PROJECT, "--limit", "1")
    assert first.exit_code == 0, first.stdout
    lines = first.stdout.splitlines()
    assert len(lines) == 2 and lines[1].startswith("next: ")
    last = lines[1].removeprefix("next: ")
    assert lines[0].split("  ")[0] == last  # the page ends at the row it lists
    rest = go(cli, "dora", "due", *PROJECT, "--after", last)
    assert rest.exit_code == 0, rest.stdout
    assert len(rest.stdout.splitlines()) == 1  # the other traveler, and no next
    assert not rest.stdout.startswith("next: ")
    assert rest.stdout.splitlines()[0].split("  ")[0] != last


@pytest.mark.parametrize("limit", ["0", "101"])
def test_due_limit_outside_one_to_a_hundred_is_a_usage_error(
    cli: Cli, world: WalkWorld, limit: str
) -> None:
    result = go(cli, "dora", "due", *PROJECT, "--limit", limit)
    assert result.exit_code == 2
    assert "--limit" in result.stderr


# --- location -------------------------------------------------------------------------------------


def test_location_sets_the_place_the_show_prints(cli: Cli, world: WalkWorld) -> None:
    key = key_of(world, world.open_traveler)
    result = go(cli, "dora", "location", key, "Bay 3", *PROJECT)
    assert result.exit_code == 0, result.stdout
    assert result.stdout.startswith(f"located {key}  place Bay 3  version ")
    shown = cli.read("uma", "show", key, "--project", "P123")
    assert "place  Bay 3" in shown.stdout.splitlines()


def test_location_of_a_hidden_traveler_is_a_missing_key(cli: Cli, world: WalkWorld) -> None:
    secret = key_of(world, world.secret_traveler)
    before = world.count("events")
    result = go(cli, "rob", "location", secret, "Bay 3", *PROJECT)
    assert result.exit_code == 1
    assert result.stderr == f"error: no traveler {secret}\n"
    assert world.count("events") == before


def test_location_refused_without_the_word_writes_nothing(
    cli: Cli, world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``step.record`` is held by every user, so the refusal is the access check of the command
    itself, here answered as a missing word for ``SetTravelerLocation`` only."""
    real = require_command_access

    def refuse_location(conn: object, command: object) -> None:
        if type(command).__name__ == "SetTravelerLocation":
            raise ForbiddenError("the actor does not hold the word")
        real(conn, command)  # type: ignore[arg-type]

    monkeypatch.setattr(session, "require_command_access", refuse_location)
    key = key_of(world, world.open_traveler)
    before = world.count("events")
    result = go(cli, "rob", "location", key, "Bay 3", *PROJECT)
    assert result.exit_code == 1
    assert result.stderr.startswith("error: forbidden: ")
    assert world.count("events") == before


def test_preview_names_the_parts_that_differ_and_the_quantities_that_move(
    cli: Cli, world: WalkWorld, schema_dir: Path
) -> None:
    # made first: a new traveler takes the version in force only
    traveler = world.open_traveler_on_new_item()
    publish_version_two(schema_dir)
    path = schema_dir / "co.acme.routes@1.1.0.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    steps = {s["key"]: s for s in data["routes"][0]["steps"]}
    steps["cure"]["instruction"] = "Keep it wet."
    data["routes"][0]["dial"] = "strict"
    steps["formwork"]["quantity"] = {"unit": "t"}
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    result = go(cli, "dora", "preview", key_of(world, traveler), *PROJECT)
    assert result.exit_code == 0, result.stdout
    assert "differences  formwork (unit); cure (instruction)" in result.stdout
    assert "route changes  strictness controlled -> strict\n" in result.stdout
    assert re.search(r"planned quantities  formwork - -> \S+ t\n", result.stdout), result.stdout
