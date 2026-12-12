"""``ModuleSpec.pset_guards`` and its one call in ``_set_pset_values`` (P2-MOD2 S6).

A fixture module ``tl_mod_guardx`` guards ``valve_data`` of the engineering fixture package, so the
field and the call are proved with no real module in the way.
"""

from __future__ import annotations

import json
import sys
import types
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import modules
from tl_core.modules import ModuleHookError, ModuleLoadError, ModuleSpec, use_modules
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import CreateRecord, UpdateRecord
from tl_core.services.errors import (
    PsetValidationError,
    UnsupportedFieldError,
)
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.services.records import handle_create_record, handle_update_record

FIXTURES = Path(__file__).resolve().parents[3] / "schema" / "fixtures"
SCOPE = "project:P123"
REF = "tl_mod_guardx:check"
SECRET = "the-secret-cause"


class Refusal(UnsupportedFieldError):
    """The module's own refusal."""


def spec(name: str = "guardx", ref: str = REF, pset: str = "valve_data") -> ModuleSpec:
    return ModuleSpec(name=name, record_types=frozenset(), projectors=list, pset_guards={pset: ref})


class Probe:
    """What the fixture guard does this time, and what it saw."""

    def __init__(self) -> None:
        self.calls: list[tuple[Any, dict[str, Any], int]] = []
        self.raises: BaseException | None = None
        self.rows_at_call: int | None = None

    def check(self, uow: Any, cmd: Any, row: Any, merged: dict[str, Any]) -> None:
        count = uow.conn().execute(text("SELECT count(*) FROM events")).scalar_one()
        self.calls.append((cmd, merged, int(count)))
        if self.raises is not None:
            raise self.raises


@pytest.fixture
def probe(monkeypatch: pytest.MonkeyPatch) -> Probe:
    found = Probe()
    mod = types.ModuleType("tl_mod_guardx")
    mod.check = found.check  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "tl_mod_guardx", mod)
    return found


@pytest.fixture(autouse=True)
def fixture_schemas() -> Iterator[None]:
    with use_provider(DirectorySchemaProvider(FIXTURES)):
        yield


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


# --- the field ---------------------------------------------------------------------------------


def test_a_spec_without_the_field_is_unchanged() -> None:
    bare = ModuleSpec(name="plain", record_types=frozenset(), projectors=list)
    assert dict(bare.pset_guards) == {}


def test_a_spec_with_the_field_builds() -> None:
    assert dict(spec().pset_guards) == {"valve_data": REF}
    assert dict(spec("guardx", "tl_mod_guardx.sub.mod:Check").pset_guards)


@pytest.mark.parametrize(
    ("ref", "message"),
    [
        ("tl_mod_guardx", "malformed reference"),  # no ``:``
        ("tl_mod_guardx:", "malformed reference"),
        ("tl_mod_guardx:a b", "malformed reference"),
        (5, "text references"),
        (None, "text references"),
        ("os:path", "may not load from"),
        ("tl_mod_other:check", "may not load from"),  # another module's package
        ("tl_mod_guardxy:check", "may not load from"),  # a prefix of the name is not the package
        ("tl_api.routes.x:check", "may not load from"),  # no surface prefix for this kind
    ],
)
def test_a_bad_ref_is_a_load_error_with_a_fixed_text(ref: Any, message: str) -> None:
    with pytest.raises(ModuleLoadError, match=message) as caught:
        spec(ref=ref)
    assert "guardx:" not in str(caught.value)  # no ref in the text
    assert str(ref) not in str(caught.value) or ref is None


def test_an_in_tree_module_may_not_name_a_surface_package_either() -> None:
    with pytest.raises(ModuleLoadError, match="may not load from"):
        spec("documents", "tl_api.routes.documents:check")


def test_a_mapping_is_required_and_a_pset_name_is_text() -> None:
    with pytest.raises(ModuleLoadError, match="must be a mapping"):
        ModuleSpec(
            name="guardx",
            record_types=frozenset(),
            projectors=list,
            pset_guards=[REF],  # type: ignore[arg-type]
        )
    with pytest.raises(ModuleLoadError, match="by text"):
        ModuleSpec(
            name="guardx",
            record_types=frozenset(),
            projectors=list,
            pset_guards={3: REF},  # type: ignore[dict-item]
        )


class _Entry:
    def __init__(self, name: str, made: ModuleSpec) -> None:
        self.name = name
        self._made = made

    def load(self) -> Callable[[], ModuleSpec]:
        return lambda: self._made


def test_two_installed_modules_naming_one_pset_is_a_load_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    one, two = spec("guardx"), spec("guardy", "tl_mod_guardy:check")
    monkeypatch.setattr(
        modules, "entry_points", lambda group: [_Entry("guardx", one), _Entry("guardy", two)]
    )
    with pytest.raises(ModuleLoadError, match="valve_data"):
        modules._discover()
    other = spec("guardy", "tl_mod_guardy:check", pset="other_set")
    monkeypatch.setattr(
        modules, "entry_points", lambda group: [_Entry("guardx", one), _Entry("guardy", other)]
    )
    assert [s.name for s in modules._discover()] == ["guardx", "guardy"]


def test_the_guard_resolves_lazily_and_two_named_specs_do_not_resolve(probe: Probe) -> None:
    with use_modules([spec()]):
        assert modules.resolve_pset_guard("valve_data") == probe.check
        assert modules.resolve_pset_guard("safety_data") is None
    with use_modules([spec(), spec("guardy", "tl_mod_guardy:check")]):
        with pytest.raises(ModuleHookError):
            modules.resolve_pset_guard("valve_data")
    with use_modules([spec(ref="tl_mod_nope:check", name="nope")]):
        with pytest.raises(ModuleHookError) as caught:
            modules.resolve_pset_guard("valve_data")
    assert "tl_mod_nope" not in str(caught.value)


# --- the call ----------------------------------------------------------------------------------


def create(db: DbTarget) -> tuple[str, int]:
    with open_uow(db) as uow:
        made = handle_create_record(
            uow,
            CreateRecord(
                actor="user:u",
                source="test",
                scope=SCOPE,
                record_type="core.Record",
                title="Valve",
                key="V-1",
            ),
        )
    return made.stream_id, made.version


def write(
    db: DbTarget, stream_id: str, version: int, values: dict[str, Any], pset: str = "valve_data"
) -> int:
    with open_uow(db) as uow:
        result = handle_set_pset_values(
            uow,
            SetPsetValues(
                actor="user:u",
                source="test",
                scope=SCOPE,
                stream_id=stream_id,
                expected_version=version,
                pset=pset,
                layer="standard",
                values=values,
            ),
        )
    return result.version


def events(db: DbTarget) -> int:
    with open_uow(db, readonly=True) as uow:
        return int(uow.conn().execute(text("SELECT count(*) FROM events")).scalar_one())


def body_material(db: DbTarget, stream_id: str) -> Any:
    with open_uow(db, readonly=True) as uow:
        raw = (
            uow.conn()
            .execute(text("SELECT psets_json FROM cur_core_record WHERE id = :i"), {"i": stream_id})
            .scalar_one()
        )
    return json.loads(raw).get("valve_data", {}).get("body_material")


def test_the_guard_sees_the_psets_as_they_will_be_and_runs_before_the_append(
    db: DbTarget, probe: Probe
) -> None:
    stream_id, version = create(db)
    before = events(db)
    with use_modules([spec()]):
        write(db, stream_id, version, {"body_material": "A105"})
    assert events(db) == before + 1
    ((cmd, merged, rows),) = probe.calls
    assert cmd.pset == "valve_data" and cmd.stream_id == stream_id
    assert merged["valve_data"]["body_material"] == "A105"
    assert rows == before  # the append had not happened when the guard ran


def test_a_refusal_appends_nothing_and_a_write_that_fails_validation_never_reaches_it(
    db: DbTarget, probe: Probe
) -> None:
    stream_id, version = create(db)
    before = events(db)
    probe.raises = Refusal("not this one")
    with use_modules([spec()]):
        with pytest.raises(Refusal, match="not this one"):
            write(db, stream_id, version, {"body_material": "A105"})
        assert events(db) == before and body_material(db, stream_id) is None
        assert len(probe.calls) == 1
        with pytest.raises(PsetValidationError):
            write(db, stream_id, version, {"no_such_key": 1})
        assert len(probe.calls) == 1  # validation failed first: the guard was not called
    assert events(db) == before


def test_an_unguarded_pset_is_untouched(db: DbTarget, probe: Probe) -> None:
    stream_id, version = create(db)
    probe.raises = Refusal("never")
    with use_modules([spec(pset="document_data")]):
        write(db, stream_id, version, {"body_material": "A105"})
    assert probe.calls == []
    assert body_material(db, stream_id) == "A105"


@pytest.mark.parametrize("error", [RuntimeError(SECRET), KeyError(SECRET), ValueError(SECRET)])
def test_a_guard_that_raises_something_else_refuses_with_no_cause_text(
    db: DbTarget, probe: Probe, error: BaseException
) -> None:
    stream_id, version = create(db)
    before = events(db)
    probe.raises = error
    with use_modules([spec()]):
        with pytest.raises(UnsupportedFieldError) as caught:
            write(db, stream_id, version, {"body_material": "A105"})
    assert str(caught.value) == "the values for valve_data are refused"
    assert SECRET not in str(caught.value) and caught.value.__cause__ is None
    assert events(db) == before


def test_an_unresolvable_ref_refuses(db: DbTarget) -> None:
    stream_id, version = create(db)
    before = events(db)
    with use_modules([spec(ref="tl_mod_guardx:missing")]):
        with pytest.raises(UnsupportedFieldError, match="are refused"):
            write(db, stream_id, version, {"body_material": "A105"})
    with use_modules([spec(), spec("guardy", "tl_mod_guardy:check")]):  # two guards for one set
        with pytest.raises(UnsupportedFieldError, match="are refused"):
            write(db, stream_id, version, {"body_material": "A105"})
    assert events(db) == before


def test_a_clear_skips_the_guard_and_is_ledgered(db: DbTarget, probe: Probe) -> None:
    stream_id, version = create(db)
    version = write(db, stream_id, version, {"body_material": "A105"})
    probe.raises = Refusal("would refuse")
    before = events(db)
    with use_modules([spec()]):
        write(db, stream_id, version, {"body_material": None})
        assert probe.calls == []
        assert events(db) == before + 1
        assert body_material(db, stream_id) is None
        # one None among values is a write: the guard decides
        with pytest.raises(Refusal):
            write(db, stream_id, version + 1, {"body_material": None, "size_in": 2})
    assert len(probe.calls) == 1


def test_the_guard_and_the_write_share_the_transaction(db: DbTarget, probe: Probe) -> None:
    stream_id, version = create(db)
    before = events(db)
    cmd = SetPsetValues(
        actor="user:u",
        source="test",
        scope=SCOPE,
        stream_id=stream_id,
        expected_version=version,
        pset="valve_data",
        layer="standard",
        values={"body_material": "A105"},
    )
    with use_modules([spec()]):
        with pytest.raises(RuntimeError, match="after the guard"):
            with open_uow(db) as uow:
                handle_set_pset_values(uow, cmd)
                assert len(probe.calls) == 1  # the guard ran inside this unit of work
                raise RuntimeError("after the guard")
    assert events(db) == before and body_material(db, stream_id) is None


# --- the other write paths: a core.Record holds no guarded pset (P2-MOD2 S8) -----------


def create_with(db: DbTarget, psets: dict[str, Any], key: str = "V-2") -> tuple[str, int]:
    with open_uow(db) as uow:
        made = handle_create_record(
            uow,
            CreateRecord(
                actor="user:u",
                source="test",
                scope=SCOPE,
                record_type="core.Record",
                title="Valve",
                key=key,
                psets=psets,
            ),
        )
    return made.stream_id, made.version


def update_psets(db: DbTarget, stream_id: str, version: int, psets: dict[str, Any]) -> int:
    with open_uow(db) as uow:
        made = handle_update_record(
            uow,
            UpdateRecord(
                actor="user:u",
                source="test",
                scope=SCOPE,
                stream_id=stream_id,
                expected_version=version,
                changes={"psets": psets},
            ),
        )
    return made.version


def test_a_guarded_pset_on_a_core_record_is_refused_with_the_write_guards_text(
    db: DbTarget, probe: Probe
) -> None:
    stream_id, version = create(db)
    probe.raises = RuntimeError(SECRET)  # the text of the write guard's own fail-closed refusal
    with use_modules([spec()]):
        with pytest.raises(UnsupportedFieldError) as via_set:
            write(db, stream_id, version, {"body_material": "A105"})
        before = events(db)
        with pytest.raises(UnsupportedFieldError) as on_create:
            create_with(db, {"valve_data": {"body_material": "A105"}})
        with pytest.raises(UnsupportedFieldError) as on_update:
            update_psets(db, stream_id, version, {"valve_data": {"body_material": "A105"}})
    assert str(on_create.value) == str(on_update.value) == str(via_set.value)
    assert str(on_create.value) == "the values for valve_data are refused"
    assert on_create.value.__cause__ is None and on_update.value.__cause__ is None
    assert events(db) == before  # nothing appended, not even a key allocation
    assert body_material(db, stream_id) is None


def test_the_core_record_refusal_does_not_call_the_guard(db: DbTarget, probe: Probe) -> None:
    stream_id, version = create(db)
    with use_modules([spec()]):
        with pytest.raises(UnsupportedFieldError):
            create_with(db, {"valve_data": {"body_material": "A105"}})
        with pytest.raises(UnsupportedFieldError):
            update_psets(db, stream_id, version, {"valve_data": {"body_material": "A105"}})
    assert probe.calls == []  # it reads nothing: a hidden target cannot differ from a missing one


def test_with_no_guard_installed_a_core_record_keeps_its_behaviour(db: DbTarget) -> None:
    stream_id, version = create_with(db, {"valve_data": {"body_material": "A105"}})
    assert body_material(db, stream_id) == "A105"
    update_psets(db, stream_id, version, {"valve_data": {"body_material": "A106"}})
    assert body_material(db, stream_id) == "A106"


def test_a_core_record_takes_an_unguarded_pset_beside_a_guarded_module(
    db: DbTarget, probe: Probe
) -> None:
    probe.raises = Refusal("never")
    with use_modules([spec(pset="document_data")]):
        stream_id, _ = create_with(db, {"valve_data": {"body_material": "A105"}})
    assert body_material(db, stream_id) == "A105" and probe.calls == []


def test_an_unchanged_root_and_a_clear_pass_on_update(db: DbTarget) -> None:
    stream_id, version = create_with(db, {"valve_data": {"body_material": "A105"}})  # no guard yet
    with use_modules([spec()]):
        version = update_psets(
            db, stream_id, version, {"valve_data": {"body_material": "A105"}, "other": {"a": 1}}
        )
        update_psets(db, stream_id, version, {"valve_data": {"body_material": None}})
    assert body_material(db, stream_id) is None


def test_an_unresolvable_guard_fails_closed_on_the_create_and_update_paths(db: DbTarget) -> None:
    stream_id, version = create(db)
    before = events(db)
    for broken in (
        [spec(ref="tl_mod_guardx:missing")],
        [spec(), spec("guardy", "tl_mod_guardy:check")],  # two guards for one set
    ):
        with use_modules(broken):
            with pytest.raises(UnsupportedFieldError, match="are refused"):
                create_with(db, {"valve_data": {"body_material": "A105"}})
            with pytest.raises(UnsupportedFieldError, match="are refused"):
                update_psets(db, stream_id, version, {"valve_data": {"body_material": "A105"}})
    assert events(db) == before
