"""S4: the registers and commands the screens look up, and what a register refuses to be."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace

import pytest
from tl_core.kit import registry
from tl_core.modules import ModuleLoadError, ModuleSpec, use_modules
from tl_mod_scaffold import _kit
from tl_schema.kit.ir import CommandIR, KitModule, RecordIR, Term

KIT = _kit.KIT
SCAFFOLD = KIT.record("Scaffold")


def _spec(name: str, kit: KitModule | None) -> ModuleSpec:
    return ModuleSpec(name=name, record_types=frozenset(), projectors=list, kit=kit)


@contextmanager
def _installed(*specs: ModuleSpec) -> Generator[None]:
    with use_modules(specs):
        yield


def _kit_of(name: str, *records: RecordIR, commands: tuple[CommandIR, ...] = ()) -> KitModule:
    return KitModule(name=name, projector=name, records=records, events=(), commands=commands)


def test_the_registers_are_the_records_with_a_slug_by_module_then_declaration() -> None:
    second = replace(SCAFFOLD, name="Other", slug="others")
    with _installed(
        _spec("zulu", _kit_of("zulu", second)),
        _spec("plain", None),
        _spec("alpha", KIT),
    ):
        assert [r.record.slug for r in registry.registers()] == ["scaffolds", "others"]
        found = registry.find_register("scaffolds")
        assert found is not None and found.kit is KIT and found.record is SCAFFOLD
        assert registry.find_register("nothing") is None
        assert [c.name for c in found.creates] == ["RegisterScaffold"]
        assert len(found.acts) == len(KIT.commands) - 1
    with _installed(_spec("plain", None)):
        assert registry.registers() == ()
        assert registry.find_register("scaffolds") is None


def test_a_command_is_found_with_its_register() -> None:
    with _installed(_spec("alpha", KIT)):
        found = registry.find_command("DesignScaffold")
        assert found is not None
        register, command = found
        assert register is not None and register.record is SCAFFOLD
        assert command is KIT.command("DesignScaffold")
        assert registry.find_command("NoSuchCommand") is None
    unlisted = _kit_of("alpha", replace(SCAFFOLD, slug=""), commands=KIT.commands)
    with _installed(_spec("alpha", unlisted)):
        found = registry.find_command("DesignScaffold")
        assert found is not None and found[0] is None


def test_two_modules_with_one_slug_are_refused_by_name() -> None:
    with _installed(_spec("alpha", KIT), _spec("bravo", _kit_of("bravo", SCAFFOLD))):
        with pytest.raises(ModuleLoadError) as refused:
            registry.registers()
    assert "alpha" in str(refused.value) and "bravo" in str(refused.value)


def _refused(record: RecordIR) -> None:
    with _installed(_spec("alpha", _kit_of("alpha", record))):
        with pytest.raises(ModuleLoadError):
            registry.registers()


def test_no_filter_or_order_may_name_a_reference_column() -> None:
    base = SCAFFOLD.lists[0]
    term = Term(source="typed", column="request_id", op="not_null")
    state = SCAFFOLD.filters[0]
    _refused(replace(SCAFFOLD, lists=(replace(base, order=(("request_key", "asc"),)),)))
    _refused(replace(SCAFFOLD, lists=(replace(base, where=(term,)),)))
    _refused(replace(SCAFFOLD, filters=(replace(state, terms=(replace(term, op="eq"),)),)))
    child = SCAFFOLD.children[0]
    ref = replace(child.columns[1], name="who", source="ref_key", column="inspector")
    _refused(replace(SCAFFOLD, children=(replace(child, columns=(ref,), order=("inspector",)),)))


@pytest.mark.parametrize("bad", ["x; DROP TABLE y", "X", "1x", "a.b", "a b", "", "a\n"])
def test_a_name_that_would_go_into_sql_is_checked(bad: str) -> None:
    column = SCAFFOLD.columns[0]
    child = SCAFFOLD.children[0]
    base = SCAFFOLD.lists[0]
    _refused(replace(SCAFFOLD, table=bad))
    _refused(replace(SCAFFOLD, columns=(replace(column, column=bad), *SCAFFOLD.columns[1:])))
    _refused(
        replace(
            SCAFFOLD,
            lists=(replace(base, where=(Term(source="typed", column=bad, op="null"),)),),
        )
    )
    _refused(replace(SCAFFOLD, children=(replace(child, table=bad),)))
    _refused(replace(SCAFFOLD, children=(replace(child, parent_column=bad),)))
    _refused(replace(SCAFFOLD, children=(replace(child, order=(bad,)),)))
    _refused(replace(SCAFFOLD, children=(replace(child, columns=(replace(column, column=bad),)),)))
