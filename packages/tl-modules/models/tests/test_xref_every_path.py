"""The ``xref`` rule on every path that can put a value into the pset (P2-MOD2 S8, Sec review F1).

``SetPsetValues`` ran the guard since S6. ``CreateRecord`` and ``UpdateRecord`` wrote ``psets``
straight into the event. After S8 a ``core.Record`` never holds a guarded pset (it refuses with the
refusal ``SetPsetValues`` gives), a module type that allows ``UpdateRecord`` runs the same guard
before the append, and the locator answers for the six types the pset applies to and no other.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_core import confidentiality as cf
from tl_core.locators import LocatorQuery
from tl_core.modules import load_modules, use_modules
from tl_core.projection.promoted import table_columns
from tl_core.schema_provider import DirectorySchemaProvider, get_provider, use_provider
from tl_core.services.commands import Command, CreateRecord, UpdateRecord
from tl_core.services.errors import UnsupportedFieldError, UnsupportedRecordTypeError
from tl_core.services.records import (
    create_module_record,
    handle_create_record,
    handle_update_record,
)
from tl_mod_correspondence.testing import CorrWorld
from tl_mod_models import xref_guard
from tl_mod_models.errors import ModelsRuleError
from tl_mod_models.xref_guard import MSG_XREF_STRICTER, MSG_XREF_UNKNOWN
from tl_mod_models.xref_locator import XREF_TYPES, build_xref_locator
from tl_testkit.models.world import (
    FIXTURES,
    LOCATOR,
    OTHER_SCOPE,
    SCOPE,
    World,
    restricted_model,
    without_xref_guard,
)
from tl_testkit.subjects import fill_subjects

SIX = (  # the ``applies_to`` list of the ``xref`` pset
    "requisitions.LaborRequisition",
    "requisitions.MaterialRequisition",
    "requisitions.GeneralRequisition",
    "quality.PunchItem",
    "correspondence.TechnicalItem",
    "quality.Inspection",
)
REFUSED = "the values for xref are refused"
MISSING = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
READERS = {"user": "uma", "controller": "dora", "agent": "bot", "admin": "ada", "system": "dora"}
MAY_READ_RESTRICTED = {"controller", "admin", "system"}


@pytest.fixture(autouse=True)
def fixture_schemas() -> Iterator[None]:
    with use_provider(DirectorySchemaProvider(FIXTURES)):
        yield


@pytest.fixture
def world(db: DbTarget) -> World:
    return World(db)


def make(world: World, record_type: str, key: str = "K-1") -> tuple[str, int]:
    """A record of a module type (as ``make`` of ``test_xref_guard.py``)."""
    if record_type == "correspondence.TechnicalItem":  # a real RFI: it carries its class
        raised = CorrWorld(world.db).raise_technical()
        return raised.stream_id, raised.version
    with open_uow(world.db) as uow:
        made = create_module_record(
            uow,
            Command(actor="user:dora", source="test", scope=SCOPE),
            record_type=record_type,
            title=key,
            key=key,
        )
        fill_subjects(uow.conn(), [made.stream_id])
    return made.stream_id, made.version


def actor_of(who: str) -> str:
    return f"agent:{who}" if who == "bot" else f"user:{who}"


@contextmanager
def reading(world: World, reader: str) -> Iterator[Any]:
    """One unit of work as ``reader`` reads (the system reader sees everything)."""
    who = READERS.get(reader, reader)
    with open_uow(world.db) as uow:
        if reader == "system":
            with cf.system_view():
                yield uow
        else:
            with cf.use_viewer(cf.viewer_for_actor(uow.conn(), actor_of(who))):
                yield uow


def create(
    world: World, psets: dict[str, Any], key: str = "R-NEW", reader: str = "controller"
) -> Any:
    cmd = CreateRecord(
        actor=actor_of(READERS.get(reader, reader)),
        source="test",
        scope=SCOPE,
        record_type="core.Record",
        title=key,
        key=key,
        psets=psets,
    )
    with reading(world, reader) as uow:
        return handle_create_record(uow, cmd)


def plain(world: World, key: str = "R-1", psets: dict[str, Any] | None = None) -> tuple[str, int]:
    made = create(world, psets or {}, key)
    return made.stream_id, made.version


def stale_record(world: World, xref: dict[str, Any], key: str = "R-STALE") -> tuple[str, int]:
    """A ``core.Record`` that holds an ``xref`` already: written where the guard is not installed
    (an older deployment, an import): the state the rules must not make worse."""
    with without_xref_guard():
        return plain(world, key, {"xref": xref})


def update(
    world: World,
    stream_id: str,
    version: int,
    psets: dict[str, Any],
    reader: str = "controller",
    **more: Any,
) -> Any:
    cmd = UpdateRecord(
        actor=actor_of(READERS.get(reader, reader)),
        source="test",
        scope=SCOPE,
        stream_id=stream_id,
        expected_version=version,
        changes={"psets": psets, **more},
    )
    with reading(world, reader) as uow:
        return handle_update_record(uow, cmd)


def model_xref(model: str, **more: Any) -> dict[str, Any]:
    return {"kind": "model", "document_id": model, **more}


def psets_of(world: World, stream_id: str) -> dict[str, Any]:
    raw = world.scalar("SELECT psets_json FROM cur_core_record WHERE id = :i", i=stream_id)
    return dict(json.loads(raw))


def xref_column(world: World, stream_id: str) -> Any:
    """The promoted ``document_id`` column of the record (``None`` when empty or absent)."""
    with open_uow(world.db, readonly=True) as uow:
        if "pset__xref__document_id" not in table_columns(uow.conn(), "cur_core_record"):
            return None
    return world.scalar(
        "SELECT pset__xref__document_id FROM cur_core_record WHERE id = :i", i=stream_id
    )


def refused(call: Any, world: World, exc: type[Exception] = UnsupportedFieldError) -> Exception:
    before = world.count()
    with pytest.raises(exc) as caught:
        call()
    assert world.count() == before  # nothing was appended, not even a numbering event
    return caught.value


def other_project_model(world: World) -> str:
    return str(
        world.call(
            "dora", "RegisterModel", scope=OTHER_SCOPE, title="Elsewhere", storage="external",
            locator=LOCATOR,
        ).stream_id
    )  # fmt: skip


# --- CreateRecord on core.Record ----------------------------------------------------------------


def test_create_refuses_a_restricted_model_for_an_internal_record(world: World) -> None:
    model, _ = restricted_model(world)
    error = refused(lambda: create(world, {"xref": model_xref(model)}), world)
    assert str(error) == REFUSED and model not in str(error)
    assert world.scalar("SELECT count(*) FROM cur_core_record WHERE key = 'R-NEW'") == 0


def test_create_refuses_an_external_model_whatever_the_record_class(world: World) -> None:
    external = world.register()
    error = refused(lambda: create(world, {"xref": model_xref(external)}), world)
    assert str(error) == REFUSED


def test_create_refuses_a_model_of_another_project(world: World) -> None:
    """The Sec scenario: the cross-project value never reaches the ledger, so the external notice
    that value would have needed is never missing."""
    elsewhere = other_project_model(world)
    error = refused(lambda: create(world, {"xref": model_xref(elsewhere)}), world)
    assert str(error) == REFUSED
    assert world.scalar("SELECT count(*) FROM cur_core_record WHERE key = 'R-NEW'") == 0


def test_create_refuses_a_document_that_does_not_exist(world: World) -> None:
    error = refused(lambda: create(world, {"xref": model_xref(MISSING)}), world)
    assert str(error) == REFUSED


def test_create_refuses_even_a_well_formed_public_value(world: World) -> None:
    """A ``core.Record`` never holds ``xref``: it applies to six module types only."""
    public = world.stored()
    error = refused(lambda: create(world, {"xref": model_xref(public)}), world)
    assert str(error) == REFUSED
    drawing = {"kind": "drawing", "document_id": world.open_doc, "page": 2}
    assert str(refused(lambda: create(world, {"xref": drawing}), world)) == REFUSED


def test_create_with_other_psets_is_as_before(world: World) -> None:
    stream_id, _ = plain(world, "R-OK", {"other_set": {"a": 1}})
    assert psets_of(world, stream_id) == {"other_set": {"a": 1}}
    stream_id, _ = plain(world, "R-CLEAR", {"xref": {"kind": None, "document_id": None}})
    assert xref_column(world, stream_id) is None  # a clear sets nothing


def test_hidden_and_missing_models_give_the_same_refusal_on_create(world: World) -> None:
    """F2: the refusal reads no model, so a hidden one cannot be told from a missing one."""
    model, _ = restricted_model(world)
    hidden = refused(lambda: create(world, {"xref": model_xref(model)}, reader="user"), world)
    missing = refused(lambda: create(world, {"xref": model_xref(MISSING)}, reader="user"), world)
    assert (type(hidden), str(hidden), hidden.args) == (type(missing), str(missing), missing.args)


@pytest.mark.parametrize("reader", sorted(READERS))
def test_create_is_the_same_for_all_five_writers(world: World, reader: str) -> None:
    public = world.stored()
    secret, _ = restricted_model(world)
    texts = set()
    for value in (public, secret, MISSING):
        error = refused(
            lambda value=value: create(world, {"xref": model_xref(value)}, reader=reader), world
        )
        texts.add((type(error), str(error)))
    assert texts == {(UnsupportedFieldError, REFUSED)}  # an agent is not special, nobody reads


# --- CreateRecord on a module type --------------------------------------------------------------


@pytest.mark.parametrize("record_type", SIX)
def test_create_on_a_module_type_takes_no_psets_at_all(world: World, record_type: str) -> None:
    """The six types are created by their module's command: ``CreateRecord`` refuses them, with a
    good public value as with a bad one, so no ``psets`` of a module type enter by this door."""
    public = world.stored()
    secret, _ = restricted_model(world)
    for value in (public, secret, MISSING):
        cmd = CreateRecord(
            actor="user:dora",
            source="test",
            scope=SCOPE,
            record_type=record_type,
            title="T",
            key="M-1",
            psets={"xref": model_xref(value)},
        )
        with open_uow(world.db) as uow:
            with pytest.raises(UnsupportedRecordTypeError):
                handle_create_record(uow, cmd)
    assert world.scalar("SELECT count(*) FROM cur_core_record WHERE key = 'M-1'") == 0


# --- UpdateRecord on core.Record ----------------------------------------------------------------


def test_update_refuses_each_case_on_a_core_record(world: World, monkeypatch: Any) -> None:
    stream_id, version = plain(world)
    model, _ = restricted_model(world)
    external = world.register()
    elsewhere = other_project_model(world)
    public = world.stored()
    real = xref_guard._class_of
    monkeypatch.setattr(
        xref_guard,
        "_class_of",
        lambda uow, rid: "restricted" if rid == stream_id else real(uow, rid),
    )  # the record is restricted: the refusal does not read it, so the class cannot matter
    for value in (model, external, elsewhere, MISSING, public):
        error = refused(
            lambda value=value: update(world, stream_id, version, {"xref": model_xref(value)}),
            world,
        )
        assert str(error) == REFUSED and not isinstance(error, ModelsRuleError)
    assert "xref" not in psets_of(world, stream_id)
    assert xref_column(world, stream_id) is None


def test_update_passes_an_unchanged_stale_root_and_other_roots(world: World) -> None:
    stale = model_xref(MISSING)
    stream_id, version = stale_record(world, stale)
    assert psets_of(world, stream_id)["xref"] == stale
    result = update(world, stream_id, version, {"xref": stale, "other_set": {"a": 1}})
    assert psets_of(world, stream_id) == {"xref": stale, "other_set": {"a": 1}}
    update(world, stream_id, result.version, {"xref": stale, "other_set": {"a": 2}}, title="T2")
    assert psets_of(world, stream_id)["xref"] == stale  # not made worse, not removed


def test_update_refuses_a_changed_stale_root(world: World) -> None:
    stale = model_xref(MISSING)
    stream_id, version = stale_record(world, stale)
    public = world.stored()
    refused(lambda: update(world, stream_id, version, {"xref": model_xref(public)}), world)
    refused(lambda: update(world, stream_id, version, {"xref": {**stale, "page": 3}}), world)
    assert psets_of(world, stream_id)["xref"] == stale


def test_update_allows_a_clear_and_the_removal_of_the_root(world: World) -> None:
    stale = model_xref(MISSING)
    stream_id, version = stale_record(world, stale, "R-S1")
    update(world, stream_id, version, {"xref": {"kind": None, "document_id": None}})
    assert xref_column(world, stream_id) is None
    other, other_version = stale_record(world, stale, "R-S2")
    update(world, other, other_version, {})
    assert "xref" not in psets_of(world, other)


def test_update_changes_another_root_on_a_record_with_no_xref(world: World) -> None:
    stream_id, version = plain(world)
    update(world, stream_id, version, {"other_set": {"a": 1}})
    assert psets_of(world, stream_id) == {"other_set": {"a": 1}}


@pytest.mark.parametrize("reader", sorted(READERS))
def test_update_is_the_same_for_all_five_writers(world: World, reader: str) -> None:
    stream_id, version = plain(world)
    secret, _ = restricted_model(world)
    public = world.stored()
    for value in (public, secret, MISSING):
        error = refused(
            lambda value=value: update(
                world, stream_id, version, {"xref": model_xref(value)}, reader=reader
            ),
            world,
        )
        assert (type(error), str(error)) == (UnsupportedFieldError, REFUSED)


# --- UpdateRecord on a module type ---------------------------------------------------------------


@pytest.mark.parametrize("record_type", SIX)
def test_update_is_not_a_generic_command_of_the_six_types(world: World, record_type: str) -> None:
    """The unreachable claim: no module lists ``UpdateRecord`` for its ``xref`` type, so the
    existing refusal stands before any pset is looked at."""
    stream_id, version = make(world, record_type)
    secret, _ = restricted_model(world)
    for value in (world.stored(), secret, MISSING):
        error = refused(
            lambda value=value: update(world, stream_id, version, {"xref": model_xref(value)}),
            world,
            UnsupportedRecordTypeError,
        )
        assert "UpdateRecord cannot change a" in str(error)
    assert xref_column(world, stream_id) is None


def allow_update(*module_names: str) -> Any:
    """The installed modules where the named ones also list ``UpdateRecord`` for their types: the
    state the guard call is for (a module that opens ``UpdateRecord`` for a type with ``xref``)."""
    specs = []
    for spec in load_modules():
        if spec.name in module_names:
            opened = {t: frozenset({*c, "UpdateRecord"}) for t, c in spec.generic_commands.items()}
            spec = replace(spec, generic_commands=opened)
        specs.append(spec)
    return use_modules(specs)


@pytest.fixture
def opened() -> Iterator[None]:
    with allow_update("quality", "requisitions", "correspondence"):
        yield


@pytest.mark.parametrize("record_type", SIX)
def test_where_update_is_allowed_the_guard_refuses_what_set_pset_values_refuses(
    world: World, record_type: str, opened: None
) -> None:
    stream_id, version = make(world, record_type)
    secret, _ = restricted_model(world)
    stricter = refused(
        lambda: update(world, stream_id, version, {"xref": model_xref(secret)}), world
    )
    assert isinstance(stricter, ModelsRuleError) and str(stricter) == MSG_XREF_STRICTER
    missing = refused(
        lambda: update(world, stream_id, version, {"xref": model_xref(MISSING)}), world
    )
    assert str(missing) == MSG_XREF_UNKNOWN
    assert xref_column(world, stream_id) is None
    public = world.stored()
    update(world, stream_id, version, {"xref": model_xref(public)})
    assert psets_of(world, stream_id)["xref"] == model_xref(public)


def test_where_update_is_allowed_hidden_equals_missing(world: World, opened: None) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    secret, _ = restricted_model(world)
    hidden = refused(
        lambda: update(world, stream_id, version, {"xref": model_xref(secret)}, reader="user"),
        world,
    )
    missing = refused(
        lambda: update(world, stream_id, version, {"xref": model_xref(MISSING)}, reader="user"),
        world,
    )
    assert (type(hidden), str(hidden), hidden.args) == (type(missing), str(missing), missing.args)
    assert str(hidden) == MSG_XREF_UNKNOWN


def test_where_update_is_allowed_an_external_model_is_refused_for_a_stricter_record(
    world: World, opened: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    external = world.register()
    real = xref_guard._class_of
    monkeypatch.setattr(
        xref_guard,
        "_class_of",
        lambda uow, rid: "restricted" if rid == stream_id else real(uow, rid),
    )
    error = refused(
        lambda: update(world, stream_id, version, {"xref": model_xref(external)}), world
    )
    assert str(error) == MSG_XREF_STRICTER
    monkeypatch.undo()
    update(world, stream_id, version, {"xref": model_xref(external)})  # internal: allowed


@pytest.mark.parametrize("reader", sorted(READERS))
def test_where_update_is_allowed_the_matrix_is_one_function_of_what_the_writer_reads(
    world: World, reader: str, opened: None
) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    public = world.stored()
    secret, _ = restricted_model(world)

    def outcome(value: str) -> str:
        try:
            update(world, stream_id, version, {"xref": model_xref(value)}, reader=reader)
        except UnsupportedFieldError as error:
            return str(error)
        return "allowed"

    assert outcome(MISSING) == MSG_XREF_UNKNOWN
    reads = reader in MAY_READ_RESTRICTED
    assert outcome(secret) == (MSG_XREF_STRICTER if reads else MSG_XREF_UNKNOWN)
    assert outcome(public) == "allowed"


def test_where_update_is_allowed_an_unchanged_root_and_a_clear_skip_the_guard(
    world: World, opened: None
) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    stale = model_xref(MISSING)
    with without_xref_guard():
        update(world, stream_id, version, {"xref": stale})
    assert psets_of(world, stream_id)["xref"] == stale
    result = update(world, stream_id, version + 1, {"xref": stale, "other_set": {"a": 1}})
    update(world, stream_id, result.version, {"xref": {"kind": None, "document_id": None}})
    assert xref_column(world, stream_id) is None


def test_where_update_is_allowed_the_guard_runs_before_the_append(
    world: World, opened: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    public = world.stored()
    seen: list[int] = []
    real = xref_guard.check_xref

    def spy(uow: Any, cmd: Any, row: Any, merged: Any) -> None:
        seen.append(int(uow.conn().execute(text("SELECT count(*) FROM events")).scalar_one()))
        assert merged["xref"]["document_id"] == public  # the psets as they will be
        assert cmd.pset == "xref" and row.id == stream_id
        real(uow, cmd, row, merged)

    monkeypatch.setattr("tl_mod_models.module.check_xref", spy, raising=False)
    monkeypatch.setattr(xref_guard, "check_xref", spy)
    before = world.count()
    update(world, stream_id, version, {"xref": model_xref(public)})
    assert seen == [before]


def test_where_update_is_allowed_a_failing_guard_lets_nothing_through(
    world: World, opened: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    public = world.stored()

    def explode(*_: Any) -> str:
        raise RuntimeError("secret cause")

    monkeypatch.setattr(xref_guard, "_class_of", explode)
    error = refused(lambda: update(world, stream_id, version, {"xref": model_xref(public)}), world)
    assert "secret cause" not in str(error) and str(error) == REFUSED
    assert xref_column(world, stream_id) is None


# --- the locator ---------------------------------------------------------------------------------


def locate(world: World, record_id: str) -> Any:
    with open_uow(world.db, readonly=True) as uow:
        locator = build_xref_locator(uow.conn())
        viewer = cf.Viewer(actor="user:dora", level=1, account="user:dora")
        return locator.locate(
            LocatorQuery(record_id, frozenset({"model", "drawing"})), viewer, limit=50, cursor=None
        )


def test_the_type_constant_is_the_applies_to_list_of_the_loaded_package() -> None:
    schema = get_provider().effective(SCOPE)
    found = schema.find_pset("xref")
    assert found is not None
    assert XREF_TYPES == frozenset(found.applies_to) == frozenset(SIX)


@pytest.mark.parametrize("record_type", SIX)
def test_each_of_the_six_types_still_gives_its_hit(world: World, record_type: str) -> None:
    from tl_core.services.psets import SetPsetValues, handle_set_pset_values

    stream_id, version = make(world, record_type)
    model = world.stored()
    with reading(world, "controller") as uow:
        handle_set_pset_values(
            uow,
            SetPsetValues(
                actor="user:dora", source="test", scope=SCOPE, stream_id=stream_id,
                expected_version=version, pset="xref", layer="standard",
                values=model_xref(model),
            ),
        )  # fmt: skip
    page = locate(world, stream_id)
    assert [hit.model_id for hit in page.hits] == [model]  # type: ignore[attr-defined]


def test_a_record_of_another_type_with_the_columns_filled_gives_no_hit(world: World) -> None:
    from tl_core.services.psets import SetPsetValues, handle_set_pset_values

    punch, version = make(world, "quality.PunchItem")
    model = world.stored()
    with reading(world, "controller") as uow:  # makes the columns exist, on a real holder
        handle_set_pset_values(
            uow,
            SetPsetValues(
                actor="user:dora", source="test", scope=SCOPE, stream_id=punch,
                expected_version=version, pset="xref", layer="standard",
                values=model_xref(model),
            ),
        )  # fmt: skip
    assert locate(world, punch).hits
    stale = model_xref(model)
    other, _ = stale_record(world, stale)  # a core.Record, written with no guard installed
    assert xref_column(world, other) == model  # the projector filled the columns
    assert locate(world, other).hits == ()
    assert locate(world, other) == locate(world, MISSING)  # the answer of no xref at all
