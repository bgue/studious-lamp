"""`tl traveler confirm|refuse|void` (P2-REGISTER S10) over the walk world. Each person is signed
in, and the command runs on the ledger of the adapter under test."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from tl_adapters.db import DbTarget, create_schema
from tl_cli import session
from tl_cli.main import app
from tl_core.auth import sessions
from tl_mod_assign.errors import MSG_CONFIRM_ASSIGNMENT
from tl_mod_assign.testing import provider
from tl_mod_assign.walk_world import MISSING_KEY, WalkWorld
from tl_mod_route.errors import (
    MSG_DOER,
    MSG_FACT_CHANGED,
    MSG_NO_STEP,
    MSG_NOT_DONE,
    MSG_SHEET_ENDED,
)
from tl_testkit.forms.forms_world import World as Forms
from typer.testing import CliRunner, Result

PASSWORD = "correct horse battery"
NOT_WAITING = "This step is not waiting for confirmation."


@pytest.fixture
def world(
    new_db: Callable[[], DbTarget], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[WalkWorld]:
    with provider(tmp_path):
        target = new_db()
        create_schema(target)
        made = WalkWorld(target)
        made.people()
        made.editions()
        made.build()
        made.classify(monkeypatch)
        yield made


def sign_in(db: DbTarget, env: dict[str, str], name: str) -> None:
    """Sign in as `tl login` does and store the session in ``env``'s file (either adapter)."""
    with mock.patch.dict(os.environ, env):
        principal, token = sessions.sign_in(
            session.open_backend(db), username=name, password=PASSWORD
        )
        session.save(
            session.StoredSession(
                target=session.db_target(db),
                username=name,
                actor=principal.actor,
                expires_at=session.expires_at_from(sessions.SESSION_TTL),
                token=token,
            )
        )


class Cli:
    def __init__(self, world: WalkWorld, tmp_path: Path) -> None:
        self.world = world
        self.tmp = tmp_path

    def run(self, who: str, *argv: str, answer: str | None = None) -> Result:
        """``tl traveler ARGV --project P123`` signed in as ``who``."""
        env = {
            "TL_ENV": "dev",
            "TL_DB": str(self.world.db),
            "TL_SESSION_FILE": str(self.tmp / f"session-{who}.json"),
        }
        if not Path(env["TL_SESSION_FILE"]).exists():
            sign_in(self.world.db, env, who)
        full = ["traveler", *argv, "--project", "P123", "--actor", f"user:{who}"]
        result = CliRunner().invoke(app, full, env=env, input=answer)
        assert result.exception is None or isinstance(result.exception, SystemExit), result.output
        assert "Traceback" not in result.stdout + result.stderr
        return result

    def key(self, traveler: str = "") -> str:
        return self.world.key(traveler or self.world.open_traveler)

    def events(self) -> int:
        return int(self.world.scalar("SELECT count(*) FROM events"))


@pytest.fixture
def cli(world: WalkWorld, tmp_path: Path) -> Cli:
    return Cli(world, tmp_path)


def record(w: WalkWorld, step: str = "formwork", who: str = "rob", **more: Any) -> None:
    w.step(who, w.open_traveler, step, **more)


def end_the_assignment(w: WalkWorld) -> None:
    """The walk's own assignment holds formwork: while it is open, the step is confirmed with it."""
    w.call("dora", "CancelAssignment", assignment_id=w.open_assignment, reason="free")


def test_confirm_prints_the_step_asks_and_confirms(cli: Cli, world: WalkWorld) -> None:
    record(world)
    held = cli.run("dora", "confirm", cli.key(), "formwork", "--yes")
    assert held.exit_code == 1 and held.stderr == f"error: {MSG_CONFIRM_ASSIGNMENT}\n"
    end_the_assignment(world)
    (fact,) = world.fact_ids(world.open_traveler, "formwork")
    no = cli.run("dora", "confirm", cli.key(), "formwork", answer="n\n")
    assert no.exit_code == 1 and "confirm this step?" in no.stdout
    assert world.step_state(world.open_traveler, "formwork") == "done"
    done = cli.run("dora", "confirm", cli.key(), "formwork", answer="y\n")
    assert done.exit_code == 0, done.output
    lines = done.stdout.splitlines()
    assert lines[:3] == [f"traveler {cli.key()}", "step  Formwork (formwork)", "attempt  1"]
    assert "done by  1" in lines and f"facts  {fact}" in lines
    assert "user:" not in done.stdout and "disagree" not in done.stdout
    assert world.step_state(world.open_traveler, "formwork") == "confirmed"


def test_yes_answers_and_a_step_not_recorded_is_not_waiting(cli: Cli, world: WalkWorld) -> None:
    end_the_assignment(world)
    before = cli.events()
    early = cli.run("dora", "confirm", cli.key(), "formwork", "--yes")
    assert early.exit_code == 1 and early.stderr == f"error: {NOT_WAITING}\n"
    unknown = cli.run("dora", "confirm", cli.key(), "nothing", "--yes")
    assert unknown.stderr == f"error: {MSG_NO_STEP}\n" and cli.events() == before
    record(world)
    done = cli.run("dora", "confirm", cli.key(), "formwork", "--yes")
    assert done.exit_code == 0 and "confirm this step?" not in done.stdout, done.output


@pytest.mark.parametrize("verb", ["confirm", "refuse"])
def test_the_doer_is_refused_and_nothing_is_written(cli: Cli, world: WalkWorld, verb: str) -> None:
    record(world, who="dora")
    cli.run("dora", "show", cli.key())  # signed in before the count
    before = cli.events()
    more = ["--yes"] if verb == "confirm" else ["--reason", "Not square"]
    done = cli.run("dora", verb, cli.key(), "formwork", *more)
    assert done.exit_code == 1 and done.stderr == f"error: {MSG_DOER}\n"
    assert cli.events() == before


def test_the_author_of_the_check_sheet_is_refused(cli: Cli, world: WalkWorld) -> None:
    forms = Forms(world.db)
    sheet = str(forms.submit("dora", forms.template()).stream_id)
    record(world, evidence={"submission_id": sheet})
    done = cli.run("dora", "confirm", cli.key(), "formwork", "--yes")
    assert done.exit_code == 1 and done.stderr == f"error: {MSG_DOER}\n"
    assert world.step_state(world.open_traveler, "formwork") == "done"


def test_a_check_sheet_that_was_returned_refuses_the_confirm(cli: Cli, world: WalkWorld) -> None:
    forms = Forms(world.db)
    sheet = str(forms.submit("uma", forms.template()).stream_id)
    record(world, evidence={"submission_id": sheet})
    forms.call("ada", "ReturnFormSubmission", submission_id=sheet, note="Wrong area")
    done = cli.run("dora", "confirm", cli.key(), "formwork", "--yes")
    assert done.exit_code == 1 and done.stderr == f"error: {MSG_SHEET_ENDED}\n", done.output
    assert world.step_state(world.open_traveler, "formwork") == "done"


@pytest.mark.parametrize(
    ("change", "message"), [("fact", MSG_FACT_CHANGED), ("attempt", MSG_NOT_DONE)]
)
def test_confirm_sends_what_it_printed(
    cli: Cli, world: WalkWorld, monkeypatch: pytest.MonkeyPatch, change: str, message: str
) -> None:
    world.verify_gate(world.open_traveler)
    record(world, "pour", quantity="12")

    def meanwhile(*_args: Any, **_kw: Any) -> bool:
        if change == "fact":
            record(world, "pour", "ria", quantity="10")
        else:
            world.call(
                "con", "RefuseStep", traveler_id=world.open_traveler, step_key="pour",
                attempt=1, reason="Again",
            )  # fmt: skip
            record(world, "pour", quantity="12")
        return True

    monkeypatch.setattr("typer.confirm", meanwhile)
    done = cli.run("dora", "confirm", cli.key(), "pour")
    assert done.exit_code == 1 and done.stderr == f"error: {message}\n", done.output
    assert "quantity  12 m3" in done.stdout


def test_refuse_and_void(cli: Cli, world: WalkWorld) -> None:
    record(world)
    blank = cli.run("dora", "refuse", cli.key(), "formwork", "--reason", " ")
    assert blank.exit_code == 1 and "text must not be blank" in blank.stderr
    done = cli.run("dora", "refuse", cli.key(), "formwork", "--reason", "Not square")
    assert done.exit_code == 0, done.output
    assert done.stdout.startswith(f"refused {cli.key()} formwork  attempt 1  version ")
    before = cli.events()
    asked = cli.run("dora", "void", cli.key(), "--reason", "Revised", answer="n\n")
    assert asked.exit_code == 1 and "void this traveler?" in asked.stdout
    assert "The steps confirmed on it stop counting." in asked.stdout and cli.events() == before
    voided = cli.run("dora", "void", cli.key(), "--reason", "Revised", "--yes")
    assert voided.exit_code == 0 and f"voided {cli.key()}  version " in voided.stdout
    assert world.state(world.open_traveler) == "Void"


def test_a_person_without_the_word_is_refused(cli: Cli, world: WalkWorld) -> None:
    record(world)
    cli.run("uma", "show", cli.key())
    before = cli.events()
    done = cli.run("uma", "confirm", cli.key(), "formwork", "--yes")
    assert done.exit_code == 1 and done.stderr.startswith("error: forbidden: ")
    assert cli.events() == before


@pytest.mark.parametrize("verb", ["confirm", "refuse", "void"])
def test_a_hidden_traveler_answers_as_an_unknown_key(cli: Cli, world: WalkWorld, verb: str) -> None:
    world.step("dora", world.secret_traveler, "formwork")
    more = {
        "confirm": ["formwork", "--yes"],
        "refuse": ["formwork", "--reason", "No"],
        "void": ["--reason", "No", "--yes"],
    }[verb]
    cli.run("rob", "ls")
    before = cli.events()
    hidden = cli.run("rob", verb, cli.key(world.secret_traveler), *more)
    missing = cli.run("rob", verb, MISSING_KEY, *more)
    assert hidden.exit_code == missing.exit_code == 1
    assert hidden.stdout == missing.stdout == ""
    assert hidden.stderr.replace(cli.key(world.secret_traveler), MISSING_KEY) == missing.stderr
    assert missing.stderr == f"error: no traveler {MISSING_KEY}\n"
    assert cli.events() == before
