"""``module_spec`` and ``command_rows``: scaffold's spec, and what refuses to load."""

from __future__ import annotations

from dataclasses import fields, replace
from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_core.kit.engine import KitRow, command_rows
from tl_core.kit.hooks import CommandHooks, KitHooks
from tl_core.kit.module import module_spec
from tl_core.modules import ChildSource, ConfidentialSource, ModuleLoadError, ModuleSpec
from tl_core.services.errors import UnsupportedRecordTypeError
from tl_mod_scaffold import _kit, module
from tl_mod_scaffold.hooks import HOOKS
from tl_schema.kit.ir import Hidden, KitModule, RecordIR
from tl_testkit.scaffold.scaffold_world import World

KIT = _kit.KIT
REF = "tl_mod_scaffold.module:SCAFFOLD_COMMANDS"
ROWS = command_rows(KIT, _kit.MODELS, HOOKS)


def built(kit: KitModule = KIT, rows: tuple[KitRow, ...] = ROWS, **more: Any) -> ModuleSpec:
    return module_spec(kit, rows, commands=REF, hooks=HOOKS, **more)


def test_the_rows_are_in_order_with_the_word_and_the_mark() -> None:
    assert [r.model for r in ROWS] == list(_kit.MODELS)
    assert [r.access for r in ROWS] == [c.word for c in KIT.commands]
    assert {r.meta["delegation"] for r in ROWS} == {"excluded:reserved"}


def test_the_spec_is_the_modules_field_by_field() -> None:
    old = module.spec()
    new = built(read_routers=old.read_routers, reports=old.reports)
    skipped = {"projectors", "commands", "actions", "kit", "generic_guards"}
    for item in fields(ModuleSpec):
        if item.name in skipped:
            continue
        got, expected = getattr(new, item.name), getattr(old, item.name)
        if item.name in ("proposable", "confidential"):
            got, expected = tuple(got), tuple(expected)
        assert got == expected, item.name
    assert set(new.generic_guards) == set(old.generic_guards)
    assert new.kit is KIT and new.commands == REF
    assert set(new.actions) == {"scaffold.Scaffold"}


def test_the_projector_is_built_only_when_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    made: list[tuple[Any, Any]] = []

    class Spy:
        def __init__(self, kit: Any, hooks: Any) -> None:
            made.append((kit, hooks))

    monkeypatch.setattr("tl_core.kit.module.KitProjector", Spy)
    spec = built()
    assert made == []
    assert [type(p) for p in spec.projectors()] == [Spy]
    assert made == [(KIT, HOOKS)]


@pytest.mark.parametrize("removed", [True, False])
def test_the_guards_refuse_what_the_module_refuses(world: World, removed: bool) -> None:
    old, new = module.spec(), built()
    sid = world.register()
    if removed:
        world.call("uma", "RemoveScaffold", scaffold=sid)
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        for key in old.generic_guards:
            said: list[str | None] = []
            for spec in (old, new):
                try:
                    spec.generic_guards[key](conn, sid, None)
                    said.append(None)
                except UnsupportedRecordTypeError as error:
                    said.append(str(error))
            assert said[0] == said[1], key
            assert (said[1] is not None) == removed


def records(*changed: RecordIR) -> KitModule:
    new = {r.name: r for r in changed}
    return replace(KIT, records=tuple(new.get(r.name, r) for r in KIT.records))


@pytest.mark.parametrize(
    "change",
    [
        {"table": "cur_scaffold_other"},
        {"record_type": "scaffold.Other"},
        {"hidden": Hidden(kind="with_record", column="request_id")},
    ],
    ids=["table", "type", "column"],
)
def test_a_with_record_record_without_its_exact_row_refuses_to_load(
    change: dict[str, Any],
) -> None:
    with pytest.raises(ModuleLoadError, match="SUBJECT_LINKS"):
        built(records(replace(KIT.record("Scaffold"), **change)))


def test_an_own_class_record_hides_itself_and_its_children() -> None:
    scaffold = replace(KIT.record("Scaffold"), hidden=Hidden(kind="own_class", column="load_class"))
    inspection = replace(
        KIT.record("ScaffoldInspection"),
        hidden=Hidden(kind="with_record", column="scaffold_id", root="Scaffold"),
    )
    assert tuple(built(records(scaffold, inspection)).confidential) == (
        ConfidentialSource(
            record_types=frozenset({"scaffold.Scaffold"}),
            table="cur_scaffold_scaffold",
            id_column="id",
            class_column="load_class",
            null_class="internal",
            children=(
                ChildSource(
                    frozenset({"scaffold.ScaffoldInspection"}),
                    "cur_scaffold_scaffold_inspection",
                    "id",
                    "scaffold_id",
                ),
            ),
        ),
    )


def test_a_root_without_a_class_refuses_to_load() -> None:
    inspection = replace(
        KIT.record("ScaffoldInspection"),
        hidden=Hidden(kind="with_record", column="scaffold_id", root="Scaffold"),
    )
    with pytest.raises(ModuleLoadError, match="no class"):
        built(records(inspection))


def proposing(delegation: str, word: str = "scaffold.design") -> tuple[KitModule, Any]:
    command = replace(
        KIT.command("DesignScaffold"),
        propose_tool="propose_design",
        delegation=delegation,
        word=word,
    )
    kit = replace(
        KIT, commands=tuple(command if c.name == command.name else c for c in KIT.commands)
    )
    return kit, command_rows(kit, _kit.MODELS, HOOKS)


def test_a_proposal_tool_takes_the_table_word_of_an_eligible_command() -> None:
    kit, rows = proposing("eligible", "scaffold.tag.green")
    (made,) = built(kit, rows).proposable
    assert (made.tool, made.model, made.access) == (
        "propose_design",
        _kit.DesignScaffold,
        "controller",
    )
    assert made.handler is rows[1].handler


@pytest.mark.parametrize(
    ("delegation", "word"),
    [("excluded:reserved", "scaffold.design"), ("eligible", "company")],
)
def test_a_proposal_tool_on_an_excluded_command_refuses_to_load(delegation: str, word: str) -> None:
    kit, rows = proposing(delegation, word)
    with pytest.raises(ModuleLoadError, match="proposed"):
        built(kit, rows)


def with_hooks(name: str, hooks: CommandHooks) -> KitHooks:
    return replace(HOOKS, commands={**HOOKS.commands, name: hooks})


def noop(*args: Any) -> None:
    return None


@pytest.mark.parametrize(
    ("hooks", "match"),
    [
        (with_hooks("ReleaseScaffold", CommandHooks()), "missing"),
        (with_hooks("DesignScaffold", CommandHooks(check=noop)), "not declared"),
        (with_hooks("NoSuchCommand", CommandHooks(after=noop)), "not declared"),
        (replace(HOOKS, handlers={"DesignScaffold": noop}), "not declared"),
        (replace(HOOKS, events={"Scaffold.Designed": noop}), "not declared"),
    ],
    ids=["missing", "extra", "unknown", "handler", "apply"],
)
def test_hooks_and_declaration_must_match(hooks: KitHooks, match: str) -> None:
    with pytest.raises(ModuleLoadError, match=match):
        command_rows(KIT, _kit.MODELS, hooks)


def test_a_custom_command_and_event_need_their_functions() -> None:
    custom = replace(KIT.command("DesignScaffold"), kind="custom")
    kit = replace(KIT, commands=(custom,))
    with pytest.raises(ModuleLoadError, match="missing"):
        command_rows(kit, (_kit.DesignScaffold,))
    (row,) = command_rows(kit, (_kit.DesignScaffold,), KitHooks(handlers={custom.name: noop}))
    assert row.handler is noop
    event = replace(KIT.events[1], custom=True, ops=())
    with pytest.raises(ModuleLoadError, match="missing"):
        command_rows(replace(KIT, events=(event,), commands=()), ())


@pytest.mark.parametrize(
    "models",
    [_kit.MODELS[:-1], (*_kit.MODELS, _kit.MODELS[0]), (*_kit.MODELS[:-1], _kit.MODELS[0])],
    ids=["one short", "one twice", "one swapped"],
)
def test_models_and_commands_match_one_to_one(models: tuple[Any, ...]) -> None:
    with pytest.raises(ModuleLoadError, match="do not match"):
        command_rows(KIT, models, HOOKS)
