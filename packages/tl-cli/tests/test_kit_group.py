"""The command group built from a kit module's declaration (P2-KIT-S6), over the scaffold world.

Names, words and answers only: which handler runs a command is not the group's business.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import re
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import typer
import yaml
from auth_support import sign_in_agent
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, is_postgres, open_uow
from tl_cli import kit_group
from tl_cli.main import app
from tl_cli.session import require_command
from tl_core.auth import module_roles, queries
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.modules import ModuleSpec, load_modules
from tl_schema.kit.ir import CommandIR, KitModule
from tl_testkit.scaffold.scaffold_world import World
from tl_testkit.subjects import fill_subjects
from typer.testing import CliRunner, Result

PROJECT = "P123"
NEVER = "P123-SCF-9999"
NO_WORD = "agent:nobody"  # no word at all (see no_word)
HEX32 = re.compile(r"\b[0-9a-f]{32}\b")
ULID = re.compile(r"\b[0-9A-HJKMNP-TV-Z]{26}\b")


class Cli:
    def __init__(self, world: World, tmp_path: Path) -> None:
        self.world = world
        self.env = {
            "TL_ENV": "dev",
            "TL_DB": str(world.db),
            "TL_SESSION_FILE": str(tmp_path / "session.json"),
        }

    def run(self, *argv: str, who: str = "user:uma", input: str | None = None) -> Result:
        result = CliRunner().invoke(
            app,
            ["scaffold", *argv, "--project", PROJECT, "--actor", who],
            env=self.env,
            input=input,
        )
        assert result.exception is None or isinstance(result.exception, SystemExit), result.output
        assert "Traceback" not in result.output
        assert not HEX32.search(result.output) and not ULID.search(result.output), result.output
        return result

    def ok(self, *argv: str, who: str = "user:uma") -> str:
        result = self.run(*argv, who=who)
        assert result.exit_code == 0, result.output
        return result.output

    def said(self, *argv: str, who: str = "user:uma") -> tuple[int, str]:
        result = self.run(*argv, who=who)
        assert result.exit_code != 0, result.output
        return result.exit_code, result.output


@pytest.fixture
def world(new_db: Callable[[], DbTarget]) -> World:
    db = new_db()
    create_schema(db)
    made = World(db)
    made.people()
    return made


@pytest.fixture
def cli(world: World, tmp_path: Path) -> Cli:
    return Cli(world, tmp_path)


def key_of(world: World, record: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


def request_key(world: World) -> str:
    return key_of(world, world.request())


def registered(cli: Cli, title: str = "Scaffold A") -> str:
    out = cli.ok("register", "--request-id", request_key(cli.world), "--title", title)
    found = re.fullmatch(r"register (\S+)  version \d+\n", out)
    assert found, out
    return found[1]


def hide(world: World, key: str) -> None:
    secret = world.hidden_record()
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text(
                "UPDATE cur_scaffold_scaffold SET for_record_id = :s "
                "WHERE id = (SELECT id FROM cur_core_record WHERE key = :k)"
            ),
            {"s": secret, "k": key},
        )
        fill_subjects(uow.conn())


def shown(cli: Cli, key: str, who: str = "user:uma") -> dict[str, Any]:
    return json.loads(cli.ok("show", key, "--json", who=who))["row"]


def test_register_to_removed(cli: Cli) -> None:
    key = registered(cli)
    assert shown(cli, key)["state"] == "Requested"
    for verb, argv, who, state in (
        ("design", ("--note", "drawn"), "user:uma", "Designed"),
        ("erect", (), "user:uma", "Erecting"),
        ("inspect", ("--result", "conditional"), "user:uma", "Erecting"),
        ("tag-green", ("--yes",), "user:sue", "Inspected"),
        ("release", (), "user:uma", "In Use"),
        ("modify", ("--reason", "taller"), "user:uma", "Modify"),
        ("dismantle", ("--reason", "done"), "user:sue", "Dismantle"),
        ("remove", ("--reason", "gone"), "user:sue", "Removed"),
    ):
        out = cli.ok(verb, key, *argv, who=who)
        assert re.fullmatch(rf"{verb} {key}  version \d+\n", out), out
        assert shown(cli, key)["state"] == state, verb
    listed = json.loads(cli.ok("list", "--filter", "state=Removed", "--json"))
    assert listed["total"] == 1 and listed["rows"][0]["key"] == key


def test_the_read_verbs_print_the_declared_columns(cli: Cli) -> None:
    key = registered(cli, "=2+2")
    head = cli.ok("list").splitlines()[0]
    assert head.split()[:3] == ["Number", "Subject", "State"] and "Gridline" not in head
    assert "Gridline" in cli.ok("list", "--all-columns").splitlines()[0]
    body = json.loads(cli.ok("list", "--json"))
    assert set(body) == {"total", "rows"} and body["total"] == 1
    assert set(body["rows"][0]) == {
        "key", "subject", "state", "tag", "last_inspected_on", "next_due_on", "location",
    }  # fmt: skip
    every = json.loads(cli.ok("list", "--json", "--all-columns"))["rows"][0]
    assert "id" not in every and "version" not in every and every["gridline"] == "C-4"
    detail = json.loads(cli.ok("show", key, "--json"))
    assert set(detail) == {"row", "children"} and detail["children"] == {"inspections": []}
    assert detail["row"]["version"] >= 1 and "id" not in detail["row"]
    text_form = cli.ok("show", key)
    assert "Version" in text_form and "Inspections\n  none" in text_form
    assert cli.ok("due") == "no scaffolds\n"
    rows = list(csv.reader(io.StringIO(cli.ok("export"))))
    assert rows[0][0] == "key" and rows[1][0] == key and rows[1][1] == "'=2+2"
    assert json.loads(cli.ok("export", "--format", "jsonl"))["key"] == key
    assert cli.ok("export", "--list", "due").count("\n") == 1


def test_list_limit_says_how_many_there_are(cli: Cli) -> None:
    registered(cli)
    registered(cli, "Second")
    assert cli.ok("list", "--limit", "1").endswith("1 of 2\n")


def test_every_read_refusal(cli: Cli) -> None:
    for argv, text_of, code in (
        (("list", "--filter", "nope=1"), "unknown filter", 2),
        (("list", "--filter", "state"), "name=value", 2),
        (("list", "--filter", "state=Nope"), "unknown filter value", 2),
        (("list", "--filter", "state=Removed", "--filter", "state=Requested"), "given twice", 2),
        (("export", "--filter", "tag=green", "--filter", "tag=red"), "given twice", 2),
        (("list", "--filter", "state=" + "q" * 129), "a filter is too long", 2),
        (("list", "--filter", "q" * 129 + "=1"), "a filter is too long", 2),
        (("list", *("--filter", "state=Requested") * 21), "too many filters", 2),
        (("export", "--list", "nope"), "unknown list", 2),
        (("export", "--format", "xml"), "unknown export format", 2),
        (("show", NEVER), "error: no such record", 1),
    ):
        got, out = cli.said(*argv)
        assert got == code and text_of in out, (argv, out)
        assert "qqqq" not in out


def test_every_write_refusal(cli: Cli) -> None:
    key = registered(cli)
    events = cli.world.count()
    for argv, who, text_of, code in (
        (("release", key), "user:uma", "error: ", 1),  # the state does not take it
        (("design", NEVER), "user:uma", "error: no such record", 1),
        (("design", key, "--expected-version", "99"), "user:uma", "error: ", 1),
        (("design", key, "--note", "x" * 301), "user:uma", "note", 2),
        (("inspect", key), "user:uma", "Result is required", 2),
        (("inspect", key, "--result", "zzz"), "user:uma", "Result takes one of", 2),
        (("inspect", key, "--result", "fail", "--at", "soon"), "user:uma", "Inspected at", 2),
        (("modify", key), "user:uma", "Reason is required", 2),
        (("tag-green", key), "user:sue", "--yes", 2),
        (("register", "--title", "t"), "user:uma", "Scaffold request is required", 2),
        (("register", "--title", "t", "--request-id", "NO-1"), "user:uma", "no such record", 1),
        (("design", key), "user:vera", "error: forbidden:", 1),
        (("tag-green", key, "--yes"), "user:uma", "error: forbidden:", 1),
    ):
        got, out = cli.said(*argv, who=who)
        assert got == code and text_of in out, (argv, out)
        assert "zzz" not in out and "soon" not in out
    assert cli.world.count() == events


def no_word(cli: Cli, monkeypatch: pytest.MonkeyPatch) -> None:
    """On a ledger file ``NO_WORD`` has no account. A database server takes ``--actor`` only from
    that actor's session, and a live account derives words: there the agent is signed in and holds
    an explicit grant of a role with no word."""
    if not is_postgres(cli.world.db):
        return
    table = yaml.safe_load(module_roles.DEFAULT_ROLE_TABLE_FILE.read_text(encoding="utf-8"))
    table["roles"]["mute"] = []
    table["agent_roles"].append("mute")
    monkeypatch.setattr(module_roles, "_default_table", module_roles.parse_role_table(table))
    sign_in_agent(cli.env, NO_WORD)
    with open_uow(cli.world.db) as uow:
        found = queries.find_account(uow.conn(), username=NO_WORD.removeprefix("agent:"))
        assert found is not None
        grant_module_role(
            uow,
            GrantModuleRole(
                actor="user:ada", source="test", scope="company", account_id=found.account_id,
                project=f"project:{PROJECT}", module="scaffold", role="mute", reason="test",
            ),
        )  # fmt: skip


def test_the_word_comes_before_any_lookup(cli: Cli, monkeypatch: pytest.MonkeyPatch) -> None:
    key = registered(cli)
    hidden = registered(cli, "Secret one")
    hide(cli.world, hidden)
    wanted = request_key(cli.world)
    for argv in (("design",), ("remove",)):
        answers = {cli.said(*argv, k, who="user:vera") for k in (key, hidden, NEVER)}
        assert len(answers) == 1 and "forbidden" in next(iter(answers))[1], answers
    answers = {
        cli.said("register", "--title", "t", "--request-id", k, who="user:vera")
        for k in (wanted, "NO-1")
    }
    assert len(answers) == 1 and "forbidden" in next(iter(answers))[1], answers
    no_word(cli, monkeypatch)
    for argv in (("list",), ("due",), ("export",), ("show", key), ("show", NEVER)):
        code, out = cli.said(*argv, who=NO_WORD)
        assert code == 1 and "error: forbidden:" in out and "scaffold.view" in out, out
    assert cli.said("show", key, who=NO_WORD) == cli.said("show", NEVER, who=NO_WORD)


@pytest.mark.parametrize("who", ["user:uma", "user:vera", "user:rob", "user:sue"])
def test_a_hidden_record_answers_as_a_missing_one(cli: Cli, who: str) -> None:
    seen = registered(cli)
    reads = (("list", "--json"), ("export",), ("export", "--format", "jsonl"), ("list",))
    before = {argv: cli.ok(*argv, who=who) for argv in reads}
    hidden = registered(cli, "Secret one")
    hide(cli.world, hidden)
    for argv in reads:
        assert cli.ok(*argv, who=who) == before[argv], argv
    assert cli.said("show", hidden, who=who) == cli.said("show", NEVER, who=who)
    assert cli.said("design", hidden, who=who) == cli.said("design", NEVER, who=who)
    assert seen in before[("list",)]
    assert hidden in cli.ok("list", who="user:dora")
    assert hidden in cli.ok("show", hidden, who="user:dora")


def test_a_hidden_record_input_answers_as_a_missing_one(cli: Cli) -> None:
    rid = cli.world.request()
    secret = cli.world.hidden_record()
    with open_uow(cli.world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_requisitions_scaffold_request SET for_record_id = :s WHERE id = :i"),
            {"s": secret, "i": rid},
        )
        fill_subjects(uow.conn(), [rid])
    said = {
        cli.said("register", "--title", "t", "--request-id", k)
        for k in (key_of(cli.world, rid), "NO-1", rid)  # an id is not a key
    }
    assert said == {(1, "error: no such record\n")}


def test_a_record_input_needs_the_read_word_of_the_module_that_owns_it(
    cli: Cli, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A table with a role that works and does not read: its holder has the command's word and no
    `read` on the module that owns the input, so the record's key answers as an invented one."""
    table = yaml.safe_load(module_roles.DEFAULT_ROLE_TABLE_FILE.read_text(encoding="utf-8"))
    table["roles"]["maker"] = ["user"]
    monkeypatch.setattr(module_roles, "_default_table", module_roles.parse_role_table(table))
    cli.world.person("max", ("user",), {"requisitions": "maker"})
    real = request_key(cli.world)
    events = cli.world.count()
    said = {
        cli.said("register", "--title", "t", "--request-id", k, who="user:max")
        for k in (real, "NO-1")
    }
    assert said == {(1, "error: no such record\n")}
    assert cli.world.count() == events
    cli.ok("register", "--title", "t", "--request-id", real)  # a reader of it may name it


def test_the_write_sends_the_version_read_and_goes_through_require_command(
    cli: Cli, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = registered(cli)
    cli.ok("design", key)
    version = shown(cli, key)["version"]
    sent: list[Any] = []

    def spy(uow: Any, command: Any) -> None:
        sent.append(command.expected_version)
        require_command(uow, command)

    monkeypatch.setattr(kit_group, "require_command", spy)
    cli.ok("erect", key)
    assert sent == [version]

    def refuse(uow: Any, command: Any) -> None:
        raise typer.Exit(code=7)

    monkeypatch.setattr(kit_group, "require_command", refuse)
    events = cli.world.count()
    assert cli.run("inspect", key, "--result", "fail").exit_code == 7
    assert cli.world.count() == events


def test_a_change_between_the_read_and_the_write_is_refused(
    cli: Cli, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = registered(cli)
    cli.ok("design", key)
    cli.ok("erect", key)

    def meanwhile(question: str, yes: bool) -> None:
        cli.world.call("uma", "InspectScaffold", scaffold=record, result="conditional")

    record = str(cli.world.scalar("SELECT id FROM cur_core_record WHERE key = :k", k=key))
    monkeypatch.setattr(kit_group, "_confirm", meanwhile)
    code, out = cli.said("tag-green", key, "--yes", who="user:sue")
    assert code == 1 and out.startswith("error: ")
    assert shown(cli, key)["state"] == "Erecting"


def test_confirm_asks_on_a_terminal(cli: Cli, monkeypatch: pytest.MonkeyPatch) -> None:
    key = registered(cli)
    cli.ok("design", key)
    cli.ok("erect", key)
    monkeypatch.setattr(kit_group, "_interactive", lambda: True)
    no = cli.run("tag-green", key, who="user:sue", input="n\n")
    assert no.exit_code == 1 and "safe to use?" in no.output
    assert shown(cli, key)["state"] == "Erecting"
    yes = cli.run("tag-green", key, who="user:sue", input="y\n")
    assert yes.exit_code == 0, yes.output
    assert shown(cli, key)["state"] == "Inspected"


# --- the group of a declaration ----------------------------------------------------------------


def scaffold_spec() -> ModuleSpec:
    return next(s for s in load_modules() if s.name == "scaffold")


def verbs_of(kit: KitModule) -> list[str]:
    root = typer.Typer()
    kit_group.add_kit_groups(root, [replace(scaffold_spec(), kit=kit)])
    (group,) = root.registered_groups
    assert group.name == "scaffold" and group.typer_instance is not None
    return [str(c.name) for c in group.typer_instance.registered_commands]


def renamed(kit: KitModule, old: str, new: str) -> KitModule:
    commands: tuple[CommandIR, ...] = tuple(
        replace(c, name=new) if c.name == old else c for c in kit.commands
    )
    return replace(kit, commands=commands)


def test_two_verbs_that_clash_keep_the_full_name() -> None:
    kit = scaffold_spec().kit
    assert kit is not None
    plain = verbs_of(kit)
    assert plain[:4] == ["list", "due", "show", "export"]
    assert "tag-green" in plain and "register" in plain
    clashing = verbs_of(renamed(kit, "DesignScaffold", "ScaffoldErect"))
    assert {"scaffold-erect", "erect-scaffold"} <= set(clashing) and "erect" not in clashing
    reading = verbs_of(renamed(kit, "DesignScaffold", "ShowScaffold"))
    assert "show-scaffold" in reading and reading.count("show") == 1


def test_a_list_named_like_a_read_refuses_the_group(caplog: pytest.LogCaptureFixture) -> None:
    kit = scaffold_spec().kit
    assert kit is not None
    record = kit.record("Scaffold")
    lists = tuple(replace(li, name="show") if li.name == "due" else li for li in record.lists)
    records = tuple(replace(r, lists=lists) if r.name == "Scaffold" else r for r in kit.records)
    root = typer.Typer()
    with caplog.at_level(logging.WARNING, logger="tl_cli"):
        kit_group.add_kit_groups(
            root, [replace(scaffold_spec(), kit=replace(kit, records=records))]
        )
    assert root.registered_groups == [] and "cli_groups" in caplog.text


def test_two_registers_name_their_reads_by_register() -> None:
    kit = scaffold_spec().kit
    assert kit is not None
    other = replace(kit.record("Scaffold"), name="Tower", slug="towers")
    verbs = verbs_of(replace(kit, records=(*kit.records, other)))
    assert {"list-scaffolds", "show-towers", "export-towers", "due-scaffolds"} <= set(verbs)
    assert "list" not in verbs


@pytest.mark.parametrize("taken", ["group", "command"])
def test_a_taken_name_is_refused_with_the_hook_message(
    taken: str, caplog: pytest.LogCaptureFixture
) -> None:
    root = typer.Typer()
    if taken == "group":
        root.add_typer(typer.Typer(), name="scaffold")
    else:
        root.command("scaffold")(lambda: None)
    with caplog.at_level(logging.WARNING, logger="tl_cli"):
        kit_group.add_kit_groups(root, [scaffold_spec()])
    assert [g.name for g in root.registered_groups] == (["scaffold"] if taken == "group" else [])
    assert "scaffold" in caplog.text and "cli_groups" in caplog.text


def test_a_module_with_no_register_gets_no_group() -> None:
    kit = scaffold_spec().kit
    assert kit is not None
    silent = replace(kit, records=tuple(replace(r, slug="") for r in kit.records))
    root = typer.Typer()
    kit_group.add_kit_groups(root, [replace(scaffold_spec(), kit=silent)])
    assert root.registered_groups == []
