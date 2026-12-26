"""``ModuleSpec.detail_sections`` and its one call in ``read_register`` (P2-REGISTER T05).

A hook placed in ``tl_mod_scaffold`` stands for a module's, on the scaffold register.
"""

from __future__ import annotations

import logging
import sys
import types
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import replace
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core import modules
from tl_core.kit import reads
from tl_core.kit.registry import find_register
from tl_core.modules import ModuleLoadError, ModuleSpec, load_modules, use_modules
from tl_testkit.scaffold.scaffold_world import SCOPE, World
from tl_testkit.subjects import fill_subjects

TYPE = "scaffold.Scaffold"
NAME = "tl_mod_scaffold.fake_sections"
REF = f"{NAME}:hook"
HIGH = cf.Viewer(actor="user:dora", level=1, account="user:dora")


class Probe:
    def __init__(self) -> None:
        self.calls: list[tuple[cf.Viewer, str, dict[str, Any]]] = []

    def hook(self, conn: Any, scope: str, row: Mapping[str, Any]) -> list[reads.KitSection]:
        self.calls.append((cf.current_viewer(), scope, dict(row)))
        return [reads.KitSection("x", "Extra", "", ("A",), (("1",),))]


@pytest.fixture
def probe(monkeypatch: pytest.MonkeyPatch) -> Probe:
    found = Probe()
    fake = types.ModuleType(NAME)
    fake.hook = found.hook  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, NAME, fake)
    return found


@pytest.fixture
def world(new_db: Callable[[], DbTarget]) -> World:
    db = new_db()
    create_schema(db)
    made = World(db)
    made.people()
    return made


@contextmanager
def hooked(ref: str) -> Iterator[None]:
    specs = [
        replace(s, detail_sections={TYPE: ref}) if s.name == "scaffold" else s
        for s in load_modules()
    ]
    with use_modules(specs):
        yield


def read(
    world: World, key: str, viewer: cf.Viewer = cf.LOWEST, **more: Any
) -> reads.KitDetail | None:
    register = find_register("scaffolds")
    assert register is not None
    with open_uow(world.db, readonly=True) as uow:
        return reads.read_register(
            uow.conn(), register.kit, register.record, SCOPE, key, viewer=viewer, **more
        )


def key_of(world: World, record: str) -> str:
    with open_uow(world.db, readonly=True) as uow:
        found = uow.conn().exec_driver_sql(f"SELECT key FROM cur_core_record WHERE id = '{record}'")
        return str(found.scalar_one())


def test_the_hook_runs_as_the_viewer_argument_not_the_context_viewer(
    world: World, probe: Probe
) -> None:
    made = world.register()
    key = key_of(world, made)
    with hooked(REF), cf.use_viewer(HIGH):
        found = read(world, key)
        assert cf.current_viewer() == HIGH
    assert found is not None
    assert [s.heading for s in found.sections] == ["Extra"]
    ((viewer, scope, row),) = probe.calls
    assert (viewer, scope, row["id"]) == (cf.LOWEST, SCOPE, made)


def test_a_record_that_is_not_read_calls_no_hook(world: World, probe: Probe) -> None:
    key = key_of(world, world.register())
    with hooked(REF):
        assert read(world, "NOPE") is None
        withheld = world.hidden_record()
        with open_uow(world.db) as uow:
            uow.conn().exec_driver_sql(
                f"UPDATE cur_scaffold_scaffold SET for_record_id = '{withheld}'"
            )
            fill_subjects(uow.conn())
        assert read(world, key) is None
    assert probe.calls == []


def test_a_module_without_the_field_has_no_section(world: World) -> None:
    key = key_of(world, world.register())
    found = read(world, key)
    assert found is not None and found.sections == ()


@pytest.mark.parametrize("ref", [f"{NAME}:absent", "tl_mod_scaffold.no_such_module:hook"])
def test_a_ref_that_does_not_resolve_gives_no_section_and_the_fixed_warning(
    world: World, probe: Probe, ref: str, caplog: pytest.LogCaptureFixture
) -> None:
    key = key_of(world, world.register())
    with hooked(ref), caplog.at_level(logging.WARNING, logger="tl_core.modules"):
        found = read(world, key)
    assert found is not None and found.sections == ()
    said = [r.getMessage() for r in caplog.records if r.name == "tl_core.modules"]
    assert said == ["module 'scaffold': hook 'detail_sections' cannot be resolved"]


@pytest.mark.parametrize(
    "sections",
    [
        {"sectx.Thing": "os:getcwd"},
        {"sectx.Thing": "tl_mod_sectx"},
        {"other.Thing": "tl_mod_sectx:hook"},
        ["tl_mod_sectx:hook"],
    ],
)
def test_a_bad_ref_or_type_is_refused_at_build(sections: Any) -> None:
    with pytest.raises(ModuleLoadError):
        ModuleSpec(
            name="sectx",
            record_types=frozenset({"sectx.Thing"}),
            projectors=list,
            detail_sections=sections,
        )


def test_a_good_ref_builds_and_resolves_to_nothing_until_installed() -> None:
    made = ModuleSpec(
        name="sectx",
        record_types=frozenset({"sectx.Thing"}),
        projectors=list,
        detail_sections={"sectx.Thing": "tl_mod_sectx:hook"},
    )
    assert dict(made.detail_sections) == {"sectx.Thing": "tl_mod_sectx:hook"}
    assert modules.resolve_detail_sections("sectx.Thing") is None


def test_a_read_without_sections_calls_no_hook(world: World, probe: Probe) -> None:
    key = key_of(world, world.register())
    with hooked(REF):
        found = read(world, key, sections=False)
    assert found is not None and found.sections == ()
    assert probe.calls == []


def test_a_system_viewer_runs_the_hook_in_the_system_view(world: World, probe: Probe) -> None:
    key = key_of(world, world.register())
    with cf.system_view():
        system = cf.current_viewer()
    with hooked(REF):
        found = read(world, key, system)
    assert found is not None and [s.heading for s in found.sections] == ["Extra"]
    assert [viewer for viewer, _, _ in probe.calls] == [system]


def test_an_error_in_a_hook_is_an_error_of_the_read(
    world: World, probe: Probe, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(conn: Any, scope: str, row: Mapping[str, Any]) -> list[reads.KitSection]:
        raise RuntimeError("the hook broke")

    monkeypatch.setattr(sys.modules[NAME], "hook", broken)
    key = key_of(world, world.register())
    with hooked(REF), pytest.raises(RuntimeError, match="the hook broke"):
        read(world, key)


@pytest.mark.parametrize(
    ("heading", "note", "columns", "rows"),
    [
        ("H", "", ("A", "B"), (("1",),)),
        ("H", "", ("A",), (("1", "2"),)),
        ("H\x1b", "", ("A",), ()),
        ("H", "n\n", ("A",), ()),
        ("H", "", ("A\u202e",), ()),
        ("H", "", ("A",), (("ok",), ("\x00",))),
    ],
)
def test_a_section_of_uneven_rows_or_control_characters_is_refused(
    heading: str, note: str, columns: tuple[str, ...], rows: tuple[tuple[str, ...], ...]
) -> None:
    with pytest.raises(ValueError):
        reads.KitSection("x", heading, note, columns, rows)
