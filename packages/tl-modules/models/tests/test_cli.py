"""`tl model` and `tl model scope`: each verb, plain `property: value` output, hidden is unknown.

Writes run with ``--actor`` on a dev ledger file; a reader signs in as a person first, so the
viewer is that person's.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from tl_adapters.db import as_target, create_schema
from tl_cli.main import app
from tl_testkit.models.world import ELSEWHERE, LOCATOR, PASSWORD, World
from typer.testing import CliRunner, Result

PROJECT = "P123"
NOTICE = "external, access not enforced by the platform"


class Cli:
    def __init__(self, db: Path, tmp: Path, world: World) -> None:
        self.db, self.tmp, self.world = db, tmp, world
        self.env = {"TL_ENV": "dev", "TL_SESSION_FILE": str(tmp / "session.json")}
        self.doc_key = str(world.scalar(
            "SELECT key FROM cur_core_record WHERE id = :i", i=world.open_doc))  # fmt: skip
        self.secret_key = str(world.scalar(
            "SELECT key FROM cur_core_record WHERE id = :i", i=world.secret_doc))  # fmt: skip

    def run(self, *argv: str, env: dict[str, str] | None = None) -> Result:
        result = CliRunner().invoke(
            app, ["--db", str(self.db), "model", *argv], env=env or self.env
        )
        assert result.exception is None or isinstance(result.exception, SystemExit), result.output
        assert "Traceback" not in result.output
        return result

    def as_person(self, name: str) -> dict[str, str]:
        env = {
            "TL_ENV": "dev",
            "TL_DB": str(self.db),
            "TL_SESSION_FILE": str(self.tmp / f"{name}.json"),
        }
        done = CliRunner().invoke(app, ["login", name, "--password-stdin"], env=env, input=PASSWORD)
        assert done.exit_code == 0, done.output
        return env

    def write(self, *argv: str, who: str = "dora") -> Result:
        return self.run(*argv, "--project", PROJECT, "--actor", f"user:{who}")

    def read(self, *argv: str, who: str = "uma") -> Result:
        return self.run(
            *argv, "--project", PROJECT, "--actor", f"user:{who}", env=self.as_person(who)
        )


@pytest.fixture
def cli(tmp_path: Path) -> Iterator[Cli]:
    path = tmp_path / "tl.db"
    target = as_target(str(path))
    create_schema(target)
    yield Cli(path, tmp_path, World(target))


def made(result: Result) -> str:
    """The id a verb prints: the last word of its one line."""
    assert result.exit_code == 0, result.output
    return result.output.split()[-1]


def test_register_an_external_model_then_list_and_show_it(cli: Cli) -> None:
    result = cli.write("register", "Unit 1", "--locator", LOCATOR, "--note", "first export")
    model = made(result)
    assert result.output == f"registered {model}\n"
    listing = cli.read("list").output.splitlines()
    assert listing[0] == "models: 1"
    assert listing[1] == f"{model}  active  external  1  0  Unit 1  [{NOTICE}]"
    shown = cli.read("show", model).output.splitlines()
    assert f"id: {model}" in shown and "title: Unit 1" in shown and "storage: external" in shown
    assert "document_id: -" in shown and "lifecycle: active" in shown
    assert f"revision 1: {LOCATOR}  first export" in shown


def test_register_a_stored_model_by_the_document_key(cli: Cli) -> None:
    model = made(cli.write("register", "Stored", "--document", cli.doc_key))
    shown = cli.read("show", model).output.splitlines()
    assert "storage: stored" in shown and f"document_id: {cli.world.open_doc}" in shown
    assert not [line for line in shown if line.startswith("revision")]


def test_register_needs_one_place_and_a_good_address(cli: Cli) -> None:
    both = cli.write("register", "T", "--document", cli.doc_key, "--locator", LOCATOR)
    neither = cli.write("register", "T")
    bad = cli.write("register", "T", "--locator", "http://files.example.com/a.ifc")
    assert (both.exit_code, neither.exit_code, bad.exit_code) == (2, 2, 2)
    assert "An external location must be an https address" in bad.output.replace("\n", " ")
    assert cli.world.count("cur_models_model") == 0


def test_add_revision_then_the_old_address_stays_in_show(cli: Cli) -> None:
    model = made(cli.write("register", "Unit 1", "--locator", LOCATOR))
    result = cli.write("add-revision", model, "--locator", ELSEWHERE, "--note", "v2")
    assert result.output.startswith("revision ") and result.exit_code == 0
    shown = cli.read("show", model).output.splitlines()
    assert f"revision 1: {LOCATOR}  -" in shown and f"revision 2: {ELSEWHERE}  v2" in shown
    stored = made(cli.write("register", "S", "--document", cli.doc_key))
    refused = cli.write("add-revision", stored, "--locator", LOCATOR)
    assert refused.exit_code == 1 and "only an external model" in refused.output


def test_retire_needs_the_controller_word_and_says_so(cli: Cli) -> None:
    model = made(cli.write("register", "Unit 1", "--locator", LOCATOR))
    no = cli.write("retire", model, "--reason", "Superseded", who="uma")
    assert no.exit_code == 1 and "forbidden" in no.output
    yes = cli.write("retire", model, "--reason", "Superseded", who="ada")
    assert yes.output == f"retired {model}\n"
    shown = cli.read("show", model).output
    assert "lifecycle: retired" in shown and "retire_reason: Superseded" in shown
    again = cli.write("retire", model, "--reason", "Again", who="ada")
    assert again.exit_code == 1 and "retired" in again.output


def test_scope_add_list_show_and_retire(cli: Cli) -> None:
    model = made(cli.write("register", "Unit 1", "--locator", LOCATOR))
    scope = made(cli.write("scope", "add", model, "CWA 1", "--locator", ELSEWHERE))
    stored = made(cli.write("scope", "add", model, "CWA 2", "--document", cli.doc_key))
    listing = cli.read("scope", "list", "--model", model).output.splitlines()
    assert listing[0] == "scopes: 2"
    assert f"{scope}  active  external  {model}  CWA 1  [{NOTICE}]" in listing
    assert f"{stored}  active  stored  {model}  CWA 2" in listing
    shown = cli.read("scope", "show", scope).output.splitlines()
    assert f"locator: {ELSEWHERE}" in shown and "document_id: -" in shown
    assert cli.write("scope", "retire", scope, "--reason", "done", who="ada").exit_code == 0
    assert "lifecycle: retired" in cli.read("scope", "show", scope).output
    cli.write("retire", model, "--reason", "old", who="ada")
    assert "lifecycle: retired" in cli.read("scope", "show", stored).output  # the model's state


def test_a_hidden_record_answers_as_an_unknown_one_in_every_verb(cli: Cli) -> None:
    secret = made(cli.write("register", "Secret", "--document", cli.secret_key))
    scope = made(cli.write("scope", "add", secret, "Part", "--locator", LOCATOR))
    never = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
    assert cli.read("list").output == "models: 0\n"  # the user's list holds none of it
    assert cli.read("scope", "list").output == "scopes: 0\n"
    for hidden, missing, verb in ((secret, never, ("show",)), (scope, never, ("scope", "show"))):
        a, b = cli.read(*verb, hidden), cli.read(*verb, missing)
        assert a.exit_code == b.exit_code == 1
        assert a.output == b.output.replace(missing, hidden) != ""
    assert cli.read("show", secret, who="dora").exit_code == 0  # the controller reads it
    a = cli.write("retire", secret, "--reason", "r", who="rob")
    b = cli.write("retire", never, "--reason", "r", who="rob")
    assert a.exit_code == b.exit_code == 1
    assert a.output == b.output.replace(never, secret) and "no model" in a.output


def test_a_stored_registration_of_a_hidden_document_is_an_unknown_document(cli: Cli) -> None:
    hidden = cli.write("register", "T", "--document", cli.secret_key, who="uma")
    missing = cli.write("register", "T", "--document", "NO-SUCH-KEY", who="uma")
    assert (hidden.exit_code, missing.exit_code) == (1, 1)
    assert hidden.output.replace(cli.secret_key, "K") == missing.output.replace("NO-SUCH-KEY", "K")
    assert cli.world.count("cur_models_model") == 0


def test_an_external_model_and_scope_carry_the_notice_on_every_surface(cli: Cli) -> None:
    model = made(cli.write("register", "Unit 1", "--locator", LOCATOR))
    scope = made(cli.write("scope", "add", model, "CWA 1", "--locator", ELSEWHERE))
    listing = cli.read("list").output.splitlines()
    assert listing[1] == f"{model}  active  external  1  1  Unit 1  [{NOTICE}]"
    shown = cli.read("show", model).output.splitlines()
    notice = shown.index(f"notice: {NOTICE}")  # after the property lines, before the revisions
    assert notice > shown.index("lifecycle: active")
    assert notice < next(i for i, line in enumerate(shown) if line.startswith("revision"))
    scoped = cli.read("scope", "list").output.splitlines()
    assert f"{scope}  active  external  {model}  CWA 1  [{NOTICE}]" in scoped
    scope_shown = cli.read("scope", "show", scope).output.splitlines()
    assert scope_shown[-1] == f"notice: {NOTICE}"


def test_a_stored_model_and_scope_print_no_notice(cli: Cli) -> None:
    model = made(cli.write("register", "Stored", "--document", cli.doc_key))
    scope = made(cli.write("scope", "add", model, "CWA 2", "--document", cli.doc_key))
    listing = cli.read("list").output.splitlines()
    assert listing[1] == f"{model}  active  stored  0  1  Stored"
    scoped = cli.read("scope", "list").output.splitlines()
    assert scoped[1] == f"{scope}  active  stored  {model}  CWA 2"
    for out in (cli.read("show", model).output, cli.read("scope", "show", scope).output):
        assert NOTICE not in out and "external" not in out and "notice" not in out


def test_a_hidden_model_answers_with_no_notice_text(cli: Cli) -> None:
    secret = made(cli.write("register", "Secret", "--document", cli.secret_key))
    hidden = cli.read("show", secret).output
    assert hidden.startswith("error: no model") and "notice" not in hidden


def test_no_verb_prints_a_database_address(cli: Cli) -> None:
    out = cli.write("register", "Unit 1", "--locator", LOCATOR).output + cli.read("list").output
    assert str(cli.db) not in out and "postgresql://" not in out
