"""The export verb of a register, and kit verbs beside a module's own group (P2-KIT-K1)."""

from __future__ import annotations

import csv
import io
import json
import logging
import sys
import types
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import typer
from auth_support import sign_in_agent
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_api.routes.registers import MSG_AGENT
from tl_cli import kit_group
from tl_cli.main import _add_groups, _add_module_groups
from tl_core.auth import accounts
from tl_core.kit import reads
from tl_core.modules import ModuleSpec, load_modules, use_modules
from tl_schema.kit.ir import FilterIR, Term
from tl_testkit.scaffold.scaffold_world import World
from tl_testkit.subjects import fill_subjects
from typer.testing import CliRunner, Result

WORD = "scaffold.tag.green"


def scaffold_spec() -> ModuleSpec:
    return next(s for s in load_modules() if s.name == "scaffold")


def changed(**changes: Any) -> ModuleSpec:
    spec = scaffold_spec()
    assert spec.kit is not None
    first, *rest = spec.kit.records
    return replace(spec, kit=replace(spec.kit, records=(replace(first, **changes), *rest)))


@contextmanager
def installed(spec: ModuleSpec) -> Iterator[None]:
    with use_modules([spec if m.name == spec.name else m for m in load_modules()]):
        yield


@pytest.fixture
def world(new_db: Callable[[], DbTarget]) -> World:
    db = new_db()
    create_schema(db)
    made = World(db)
    made.people()
    return made


def env_of(world: World, tmp_path: Path) -> dict[str, str]:
    return {
        "TL_ENV": "dev",
        "TL_DB": str(world.db),
        "TL_SESSION_FILE": str(tmp_path / "session.json"),
    }


def run(root: typer.Typer, world: World, tmp_path: Path, *argv: str) -> Result:
    return CliRunner().invoke(root, list(argv), env=env_of(world, tmp_path))


def built(spec: ModuleSpec) -> typer.Typer:
    """A root with the database option of ``tl`` and the kit groups of ``spec``."""
    root = typer.Typer()

    @root.callback()
    def main_(ctx: typer.Context) -> None:
        ctx.obj = DB[0]

    kit_group.add_kit_groups(root, [spec])
    return root


DB: list[DbTarget] = []


def export(spec: ModuleSpec, world: World, tmp_path: Path, who: str) -> Result:
    DB[:] = [world.db]
    with installed(spec):
        return run(
            built(spec), world, tmp_path, "scaffold", "export", "--project", "P123", "--actor", who
        )


def test_a_cli_export_pages_every_visible_row_under_the_export_word(
    world: World, tmp_path: Path
) -> None:
    _copies(world, reads.MAX_LIMIT + 1)
    spec = changed(export="cli", export_word=WORD)
    done = export(spec, world, tmp_path, "user:sue")
    assert done.exit_code == 0, done.output
    keys = [row["key"] for row in csv.DictReader(io.StringIO(done.output))]
    assert len(keys) == len(set(keys)) == reads.MAX_LIMIT + 2
    refused = export(spec, world, tmp_path, "user:uma")  # views, but no controller's word
    assert refused.exit_code != 0 and f"{WORD} needs the controller access word" in refused.output
    assert "P123-SCF" not in refused.output


def _copies(world: World, count: int) -> None:
    """``count`` more scaffolds, copied from one registered one."""
    made = world.register()
    with open_uow(world.db) as uow:
        conn = uow.conn()
        rows = {
            table: dict(
                conn.execute(text(f"SELECT * FROM {table} WHERE id = :i"), {"i": made})
                .mappings()
                .one()
            )
            for table in ("cur_core_record", "cur_scaffold_scaffold")
        }
        for n in range(count):
            for table, row in rows.items():
                copy = {**row, "id": f"{n:026d}"}
                if "key" in copy:
                    copy["key"] = f"P123-SCF-X{n:04d}"
                names = ", ".join(copy)
                marks = ", ".join(f":{c}" for c in copy)
                conn.execute(text(f"INSERT INTO {table} ({names}) VALUES ({marks})"), copy)
        fill_subjects(conn, [f"{n:026d}" for n in range(count)])


def verbs(spec: ModuleSpec) -> list[str]:
    root = typer.Typer()
    kit_group.add_kit_groups(root, [spec])
    (group,) = root.registered_groups
    assert group.typer_instance is not None
    return [str(c.name) for c in group.typer_instance.registered_commands]


def test_only_none_has_no_export_verb() -> None:
    assert "export" in verbs(scaffold_spec()) and "export" in verbs(changed(export="cli"))
    assert "export" not in verbs(changed(export="none"))
    assert "show" in verbs(changed(export="none"))


def test_the_kit_groups_help_names_the_plurals_and_no_module() -> None:
    root = typer.Typer()
    kit_group.add_kit_groups(root, [scaffold_spec()])
    (group,) = root.registered_groups
    assert group.typer_instance is not None
    assert group.typer_instance.info.help == "The scaffolds."
    spec = scaffold_spec()
    assert spec.kit is not None
    towers = replace(spec.kit.records[0], name="Tower", slug="towers", plural="towers")
    two = replace(spec, kit=replace(spec.kit, records=(*spec.kit.records, towers)))
    root = typer.Typer()
    kit_group.add_kit_groups(root, [two])
    assert root.registered_groups[0].typer_instance is not None
    assert root.registered_groups[0].typer_instance.info.help == "The scaffolds, towers."


# --- a module's own group --------------------------------------------------------------------


def own_group(*commands: str, subgroups: tuple[str, ...] = ()) -> typer.Typer:
    made = typer.Typer(help="The module's own words.")
    for name in commands:
        made.command(name)(lambda: typer.echo("theirs"))
    for name in subgroups:
        sub = typer.Typer()
        sub.command("one")(lambda: None)
        made.add_typer(sub, name=name)
    return made


def with_group(monkeypatch: pytest.MonkeyPatch, group: typer.Typer) -> ModuleSpec:
    """Scaffold with a ``cli_groups`` hook that gives ``group``, named ``scaffold``."""
    module = types.ModuleType("tl_cli.k1_groups")
    module.scaffold_app = group  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "tl_cli.k1_groups", module)
    return replace(scaffold_spec(), cli_groups=("tl_cli.k1_groups:scaffold_app",))


def joined(spec: ModuleSpec, root: typer.Typer) -> typer.Typer:
    kit_group.add_kit_groups(root, [spec], _add_module_groups(root, [spec]))
    (info,) = [g for g in root.registered_groups if g.name == "scaffold"]
    assert info.typer_instance is not None
    return info.typer_instance


def names(group: typer.Typer) -> list[str]:
    return [str(c.name) for c in group.registered_commands]


def test_kit_verbs_join_the_modules_own_group_and_leave_its_object(
    monkeypatch: pytest.MonkeyPatch, world: World, tmp_path: Path
) -> None:
    theirs = own_group("audit", subgroups=("rules",))
    spec = with_group(monkeypatch, theirs)
    DB[:] = [world.db]
    root = typer.Typer()

    @root.callback()
    def main_(ctx: typer.Context) -> None:
        ctx.obj = DB[0]

    with installed(spec):
        group = joined(spec, root)
        assert names(group)[:2] == ["audit", "list"] and "register" in names(group)
        assert [g.name for g in group.registered_groups] == ["rules"]
        assert group.info.help == "The module's own words."
        assert names(theirs) == ["audit"] and group is not theirs
        assert run(root, world, tmp_path, "scaffold", "audit").output == "theirs\n"
        listed = run(root, world, tmp_path, "scaffold", "list", "--project", "P123")
        assert listed.exit_code == 0 and "no scaffolds" in listed.output


@pytest.mark.parametrize("theirs", [own_group("show"), own_group(subgroups=("list",))])
def test_a_clashing_name_adds_no_kit_verb(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, theirs: typer.Typer
) -> None:
    spec = with_group(monkeypatch, theirs)
    with caplog.at_level(logging.WARNING, logger="tl_cli"):
        group = joined(spec, typer.Typer())
    assert group is theirs and len(names(theirs)) <= 1
    assert "scaffold" in caplog.text and "cli_groups" in caplog.text


@pytest.mark.parametrize("holder", ["core", "another module"])
def test_a_group_that_is_not_the_modules_own_is_never_joined(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, holder: str
) -> None:
    """``tl scaffold`` is already there: the module's own hook is refused, so nothing joins."""
    spec = with_group(monkeypatch, own_group("audit"))
    root = typer.Typer()
    there = own_group("core-verb")
    root.add_typer(there, name="scaffold")
    own = _add_module_groups(root, [spec])  # refused: the name is taken
    if holder == "another module":
        own = {"other": [there]}
    with caplog.at_level(logging.WARNING, logger="tl_cli"):
        kit_group.add_kit_groups(root, [spec], own)
    (info,) = root.registered_groups
    assert info.typer_instance is there and names(there) == ["core-verb"]
    assert "cli_groups" in caplog.text


def test_tl_adds_a_modules_group_and_then_the_kit_verbs_to_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``_add_groups`` is what ``app`` is built with: both verb sets in the one group."""
    spec = with_group(monkeypatch, own_group("audit"))
    root = typer.Typer()
    _add_groups(root, iter([spec]))
    (info,) = root.registered_groups
    assert info.typer_instance is not None
    assert {"audit", "list", "show", "export", "register"} <= set(names(info.typer_instance))


# --- agents ----------------------------------------------------------------------------------


AGENT = "agent:reader"
READS = (("list",), ("show", "P123-SCF-0001"), ("export",))


def agent_reads(spec: ModuleSpec, world: World, tmp_path: Path) -> list[Result]:
    DB[:] = [world.db]
    args = ("--project", "P123", "--actor", AGENT)
    sign_in_agent(env_of(world, tmp_path), AGENT)
    with installed(spec):
        return [run(built(spec), world, tmp_path, "scaffold", *verb, *args) for verb in READS]


def test_an_agent_reads_only_a_register_that_says_so(world: World, tmp_path: Path) -> None:
    """The agent holds the view word, so only ``agent_read`` stands in its way."""
    world.register()
    with open_uow(world.db) as uow:
        accounts.create_account(
            uow,
            username="reader",
            display_name="Reader",
            kind="agent",
            roles=["user"],
            password=None,
            by="svc:test",
        )
    for done in agent_reads(changed(agent_read=False), world, tmp_path):
        assert done.exit_code != 0, done.output
        assert f"forbidden: {MSG_AGENT}" in done.output and "Scaffold A" not in done.output
    for done in agent_reads(changed(agent_read=True), world, tmp_path):
        assert done.exit_code == 0, done.output
        assert "Scaffold A" in done.output


def test_a_reference_filter_takes_a_typed_key(world: World, tmp_path: Path) -> None:
    served = world.record("awp.IWP", "IWP-1")
    world.register()
    world.register(world.request(for_record_id=served))
    by_served = FilterIR("for_key", "For", "ref", (Term("typed", "for_record_id", "eq"),))
    kit = scaffold_spec().kit
    assert kit is not None
    filters = kit.records[0].filters
    spec = changed(filters=(*filters, by_served))
    DB[:] = [world.db]
    found = {}
    for key in ("IWP-1", "IWP-9"):
        with installed(spec):
            args = ("list", "--project", "P123", "--actor", "user:uma", "--json")
            only = ("--filter", f"for_key={key}")
            done = run(built(spec), world, tmp_path, "scaffold", *args, *only)
        assert done.exit_code == 0, done.output
        found[key] = json.loads(done.output)["total"]
    assert found == {"IWP-1": 1, "IWP-9": 0}
