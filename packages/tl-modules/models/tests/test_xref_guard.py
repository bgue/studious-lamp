"""The write guard of the ``xref`` pset (P2-MOD2 S6; ADR-0033 decision 6, Sec7).

The guard is installed by the module spec (``pset_guards``) and called by ``SetPsetValues``. A
record may not point at a model or drawing the writer cannot read (one refusal for a hidden and a
missing document), nor at one stricter than the record, nor at an external one unless the record is
internal. Values the package bounds as conformance only are refused here. The five readers read the
same function of what the writer may read.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_core import confidentiality as cf
from tl_core.modules import use_modules
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import Command
from tl_core.services.errors import UnsupportedFieldError
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.services.records import create_module_record
from tl_mod_correspondence.testing import CorrWorld
from tl_mod_models import views, xref_guard
from tl_mod_models.errors import ModelsRuleError
from tl_mod_models.xref_guard import (
    MSG_XREF_FRAGMENT,
    MSG_XREF_KIND,
    MSG_XREF_LENGTH,
    MSG_XREF_PAGE,
    MSG_XREF_STRICTER,
    MSG_XREF_UNKNOWN,
    check_xref,
)
from tl_testkit.models.world import FIXTURES, SCOPE, World, restricted_model
from tl_testkit.subjects import fill_subjects

SIX = (
    "requisitions.LaborRequisition",
    "requisitions.MaterialRequisition",
    "requisitions.GeneralRequisition",
    "quality.PunchItem",
    "correspondence.TechnicalItem",
    "quality.Inspection",
)
MISSING = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"  # a well-formed id no record has
USER = cf.Viewer(actor="user:uma", level=0, account="user:uma")
CONTROLLER = cf.Viewer(actor="user:dora", level=1, account="user:dora")
AGENT = cf.Viewer(actor="agent:bot", level=0, account="")
ADMIN = cf.Viewer(actor="user:ada", level=1, account="user:ada")
READERS = {"user": USER, "controller": CONTROLLER, "agent": AGENT, "admin": ADMIN, "system": None}
MAY_READ_RESTRICTED = {"controller", "admin", "system"}


@pytest.fixture(autouse=True)
def fixture_schemas() -> Iterator[None]:
    with use_provider(DirectorySchemaProvider(FIXTURES)):
        yield


def make(world: World, record_type: str, key: str = "K-1") -> tuple[str, int]:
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


def command(stream_id: str, version: int, values: dict[str, Any], who: str = "dora") -> Any:
    return SetPsetValues(
        actor=f"user:{who}",
        source="test",
        scope=SCOPE,
        stream_id=stream_id,
        expected_version=version,
        pset="xref",
        layer="standard",
        values=values,
    )


def write(
    world: World, who: str, stream_id: str, version: int, values: dict[str, Any]
) -> tuple[int, Any]:
    """``SetPsetValues`` as ``who`` reads: the viewer the faces would set, one unit of work."""
    with open_uow(world.db) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), f"user:{who}")):
            result = handle_set_pset_values(uow, command(stream_id, version, values, who))
    return result.version, result.events[-1]


def refusal(
    world: World, who: str, stream_id: str, version: int, values: dict[str, Any]
) -> UnsupportedFieldError:
    before = world.count()
    with pytest.raises(UnsupportedFieldError) as caught:
        write(world, who, stream_id, version, values)
    assert world.count() == before  # a refusal appends nothing
    return caught.value


def model_values(model: str, **more: Any) -> dict[str, Any]:
    return {"kind": "model", "document_id": model, **more}


def fragment(document: str, kind: str = "m", rev: str = "~", params: str = "") -> str:
    return f"tlf:1/{kind}/{document}@{rev}{params}"


def xref_columns(world: World, stream_id: str) -> dict[str, Any]:
    raw = world.scalar("SELECT psets_json FROM cur_core_record WHERE id = :i", i=stream_id)
    return dict(json.loads(raw).get("xref", {}))


@pytest.fixture
def world(db: DbTarget) -> World:
    return World(db)


# --- the rule, on each of the six types -------------------------------------------------------


@pytest.mark.parametrize("record_type", SIX)
def test_a_stored_public_model_on_a_public_record_is_allowed(
    world: World, record_type: str
) -> None:
    stream_id, version = make(world, record_type)
    model = world.stored()
    version, event = write(world, "dora", stream_id, version, model_values(model))
    assert event.payload["conformance"] == "ok"
    assert xref_columns(world, stream_id)["document_id"] == model
    write(world, "dora", stream_id, version, {"document_id": None, "kind": None})  # a clear


@pytest.mark.parametrize("record_type", SIX)
def test_a_model_on_a_restricted_document_is_refused_for_an_internal_record(
    world: World, record_type: str
) -> None:
    stream_id, version = make(world, record_type)
    model, _ = restricted_model(world)
    error = refusal(world, "dora", stream_id, version, model_values(model))
    assert isinstance(error, ModelsRuleError) and str(error) == MSG_XREF_STRICTER


class _Raised:
    """Record class stand-in: the real class of everything else, ``classes[id]`` where named."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.classes: dict[str, str] = {}
        real = xref_guard._class_of

        def fake(uow: Any, record_id: str) -> str:
            return self.classes.get(record_id) or real(uow, record_id)

        monkeypatch.setattr(xref_guard, "_class_of", fake)


@pytest.fixture
def classed(monkeypatch: pytest.MonkeyPatch) -> _Raised:
    return _Raised(monkeypatch)


@pytest.mark.parametrize("record_type", SIX)
def test_the_same_class_on_a_controller_record_is_allowed(
    world: World, record_type: str, classed: _Raised
) -> None:
    stream_id, version = make(world, record_type)
    model, _ = restricted_model(world)
    classed.classes[stream_id] = "restricted"  # the record is as strict as the model
    _, event = write(world, "dora", stream_id, version, model_values(model))
    assert event.payload["conformance"] == "ok"
    assert xref_columns(world, stream_id)["document_id"] == model


@pytest.mark.parametrize("record_type", SIX)
def test_an_external_model_is_refused_for_a_record_that_is_not_internal(
    world: World, record_type: str, classed: _Raised
) -> None:
    stream_id, version = make(world, record_type)
    external = world.register()
    classed.classes[stream_id] = "restricted"
    error = refusal(world, "dora", stream_id, version, model_values(external))
    assert str(error) == MSG_XREF_STRICTER
    classed.classes.clear()  # the same model on an internal record is allowed
    write(world, "dora", stream_id, version, model_values(external))


@pytest.mark.parametrize("record_type", SIX)
def test_an_unknown_class_word_is_refused(world: World, record_type: str, classed: _Raised) -> None:
    stream_id, version = make(world, record_type)
    model = world.stored()
    classed.classes[model] = "secret"
    assert str(refusal(world, "dora", stream_id, version, model_values(model))) == MSG_XREF_STRICTER


@pytest.mark.parametrize("record_type", SIX)
def test_a_scope_of_another_model_is_refused(world: World, record_type: str) -> None:
    stream_id, version = make(world, record_type)
    mine, other = world.stored(title="Mine"), world.stored(title="Other")
    scope = str(world.call("dora", "AddScope", model_id=other, title="S", storage="stored",
                           document_id=world.document("DOC-0020")).stream_id)  # fmt: skip
    error = refusal(world, "dora", stream_id, version, model_values(mine, scope_id=scope))
    assert str(error) == MSG_XREF_UNKNOWN
    version, _ = write(world, "dora", stream_id, version, model_values(other, scope_id=scope))
    assert xref_columns(world, stream_id)["document_id"] == other


def test_an_external_model_that_is_not_internal_is_refused(world: World) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    external = world.register()
    with open_uow(world.db) as uow:  # forced: no command writes a class on an external model
        uow.conn().execute(
            text("UPDATE cur_models_model SET confidentiality = 'restricted' WHERE id = :i"),
            {"i": external},
        )
    assert str(refusal(world, "dora", stream_id, version, model_values(external))) == (
        MSG_XREF_STRICTER
    )


def test_a_stored_drawing_is_its_document_and_an_external_drawing_is_a_models_row(
    world: World,
) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    version, _ = write(
        world, "dora", stream_id, version, {"kind": "drawing", "document_id": world.open_doc}
    )
    external = world.register(title="Plan")
    version, _ = write(
        world, "dora", stream_id, version, {"kind": "drawing", "document_id": external, "page": 2}
    )
    # a controller reads the restricted drawing, and it is stricter than the internal record
    error = refusal(
        world, "dora", stream_id, version, {"kind": "drawing", "document_id": world.secret_doc}
    )
    assert str(error) == MSG_XREF_STRICTER
    # a model is not a drawing's document, and a document is not a model
    gone = refusal(world, "dora", stream_id, version, model_values(world.open_doc, page=None))
    assert str(gone) == MSG_XREF_UNKNOWN


def test_a_set_with_no_document_references_nothing(world: World) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    write(
        world, "dora", stream_id, version, {"location_text": "North wall"}
    )  # no document: no check


# --- twin (F2): hidden equals missing ---------------------------------------------------------


def test_a_hidden_document_and_a_missing_one_give_equal_refusals(world: World) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    model, _ = restricted_model(world)
    hidden = refusal(world, "uma", stream_id, version, model_values(model))
    after_hidden = world.count()
    missing = refusal(world, "uma", stream_id, version, model_values(MISSING))
    assert world.count() == after_hidden  # no event, same ledger length
    assert (type(hidden), str(hidden), hidden.args) == (type(missing), str(missing), missing.args)
    assert str(hidden) == MSG_XREF_UNKNOWN
    assert model not in str(hidden) and MISSING not in str(missing)
    # the same for a drawing: a restricted document and an id no record has
    for document in (world.secret_doc, MISSING):
        again = refusal(
            world, "uma", stream_id, version, {"kind": "drawing", "document_id": document}
        )
        assert (type(again), str(again)) == (type(hidden), str(hidden))
    # a scope the writer cannot read is the same refusal
    open_model = world.stored()
    hidden_scope = str(
        world.call(
            "dora", "AddScope", model_id=open_model, title="S", storage="stored",
            document_id=world.secret_doc,
        ).stream_id
    )  # fmt: skip
    for scope in (hidden_scope, MISSING):
        scoped = refusal(world, "uma", stream_id, version, model_values(open_model, scope_id=scope))
        assert (type(scoped), str(scoped)) == (type(hidden), str(hidden))


def test_the_stricter_refusal_is_reproduced_for_a_writer_who_reads_both(world: World) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    model, _ = restricted_model(world)
    stricter = refusal(world, "dora", stream_id, version, model_values(model))
    assert isinstance(stricter, ModelsRuleError)
    assert str(stricter) == MSG_XREF_STRICTER != MSG_XREF_UNKNOWN


# --- five readers as writers ------------------------------------------------------------------


@pytest.mark.parametrize("reader", sorted(READERS))
def test_the_matrix_is_one_function_of_what_the_writer_reads(world: World, reader: str) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    public = world.stored()
    secret, _ = restricted_model(world)
    viewer = READERS[reader]

    def check(values: dict[str, Any]) -> str:
        cmd = command(stream_id, version, values)
        merged = {"xref": values}
        with open_uow(world.db, readonly=True) as uow:
            if viewer is None:
                with cf.system_view():
                    return outcome(uow, cmd, merged)
            with cf.use_viewer(viewer):
                return outcome(uow, cmd, merged)

    def outcome(uow: Any, cmd: Any, merged: dict[str, Any]) -> str:
        try:
            check_xref(uow, cmd, SimpleNamespace(id=stream_id), merged)
        except UnsupportedFieldError as error:
            return str(error)
        return "allowed"

    assert check(model_values(public)) == "allowed"
    assert check(model_values(MISSING)) == MSG_XREF_UNKNOWN
    reads = reader in MAY_READ_RESTRICTED
    assert check(model_values(secret)) == (MSG_XREF_STRICTER if reads else MSG_XREF_UNKNOWN)


# --- a scope stricter than the record (security finding F1) ------------------------------------


def _strict_scope(world: World) -> tuple[str, str]:
    """An internal stored model and a scope of it on the restricted document."""
    model = world.stored(title="Plant")
    scope = str(
        world.call(
            "dora", "AddScope", model_id=model, title="S", storage="stored",
            document_id=world.secret_doc,
        ).stream_id
    )  # fmt: skip
    return model, scope


@pytest.mark.parametrize("record_type", SIX)
def test_a_scope_stricter_than_the_record_is_refused_though_its_model_is_not(
    world: World, record_type: str, classed: _Raised
) -> None:
    stream_id, version = make(world, record_type)
    model, scope = _strict_scope(world)
    stricter = refusal(world, "dora", stream_id, version, model_values(model, scope_id=scope))
    assert isinstance(stricter, ModelsRuleError) and str(stricter) == MSG_XREF_STRICTER
    assert "scope_id" not in xref_columns(world, stream_id)
    version, _ = write(world, "dora", stream_id, version, model_values(model))  # model alone: fine
    assert xref_columns(world, stream_id)["document_id"] == model
    classed.classes[stream_id] = "restricted"  # a record as strict as the scope may name it
    write(world, "dora", stream_id, version, model_values(model, scope_id=scope))
    assert xref_columns(world, stream_id)["scope_id"] == scope


@pytest.mark.parametrize("reader", sorted(READERS))
def test_the_scope_matrix_is_one_function_of_what_the_writer_reads(
    world: World, reader: str
) -> None:
    stream_id, _ = make(world, "quality.PunchItem")
    model, scope = _strict_scope(world)
    viewer = READERS[reader]
    values = model_values(model, scope_id=scope)
    cmd = command(stream_id, 1, values)

    def outcome(uow: Any) -> str:
        try:
            check_xref(uow, cmd, SimpleNamespace(id=stream_id), {"xref": values})
        except UnsupportedFieldError as error:
            return str(error)
        return "allowed"

    with open_uow(world.db, readonly=True) as uow:
        if viewer is None:
            with cf.system_view():
                got = outcome(uow)
        else:
            with cf.use_viewer(viewer):
                got = outcome(uow)
    assert got == (MSG_XREF_STRICTER if reader in MAY_READ_RESTRICTED else MSG_XREF_UNKNOWN)


# --- consistency (one case per rule) -----------------------------------------------------------


def test_each_consistency_rule_refuses_with_its_fixed_text(world: World) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    model = world.stored()
    scope = str(world.call("dora", "AddScope", model_id=model, title="S", storage="stored",
                           document_id=world.document("DOC-0021")).stream_id)  # fmt: skip
    revision = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P8"
    cases: list[tuple[dict[str, Any], str]] = [
        ({"kind": "sphere", "document_id": model}, MSG_XREF_KIND),
        ({"document_id": model}, MSG_XREF_KIND),
        (model_values(model, page=3), MSG_XREF_PAGE),
        ({"kind": "drawing", "document_id": world.open_doc, "page": 0}, MSG_XREF_PAGE),
        ({"kind": "drawing", "document_id": world.open_doc, "page": 10000}, MSG_XREF_PAGE),
        (model_values(model, fragment="x" * 6001), MSG_XREF_LENGTH),
        (model_values(model, location_text="y" * 201), MSG_XREF_LENGTH),
        (model_values(model, fragment="not a fragment"), MSG_XREF_FRAGMENT),
        (model_values(model, fragment=fragment(model) + "?"), MSG_XREF_FRAGMENT),  # not canonical
        (model_values(model, fragment=fragment(world.open_doc, "d")), MSG_XREF_FRAGMENT),  # letter
        (model_values(model, fragment=fragment(MISSING)), MSG_XREF_FRAGMENT),  # another document
        (model_values(model, revision_id=revision, fragment=fragment(model)), MSG_XREF_FRAGMENT),
        (model_values(model, scope_id=scope, fragment=fragment(model)), MSG_XREF_FRAGMENT),
        (
            model_values(model, scope_id=scope, fragment=fragment(model, params=f"?s={MISSING}")),
            MSG_XREF_FRAGMENT,
        ),  # fmt: skip
    ]
    for values, message in cases:
        assert str(refusal(world, "dora", stream_id, version, values)) == message, values


def test_the_consistent_forms_are_allowed_and_the_bounds_themselves_hold(world: World) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    model = world.stored()
    scope = str(world.call("dora", "AddScope", model_id=model, title="S", storage="stored",
                           document_id=world.document("DOC-0022")).stream_id)  # fmt: skip
    revision = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P8"
    good = [
        model_values(model, fragment=fragment(model), location_text="y" * 200),
        model_values(model, scope_id=scope, fragment=fragment(model, params=f"?s={scope}")),
        model_values(model, revision_id=revision, fragment=fragment(model, rev=revision)),
        {"kind": "drawing", "document_id": world.open_doc, "page": 1},
        {
            "kind": "drawing",
            "document_id": world.open_doc,
            "page": 9999,
            "fragment": fragment(world.open_doc, "d", params="?p=9999"),
        },  # fmt: skip
    ]
    for index, values in enumerate(good):  # one record each: the psets of a write are merged
        stream_id, version = make(world, "quality.PunchItem", f"K-{index + 2}")
        version, event = write(world, "dora", stream_id, version, values)
        assert event.payload["conformance"] == "ok", values


def test_a_clear_of_a_field_is_allowed(world: World) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    model = world.stored()
    version, _ = write(world, "dora", stream_id, version, model_values(model, location_text="x"))
    version, cleared = write(world, "dora", stream_id, version, {"location_text": None})
    assert cleared.payload["values"] == {"location_text": None}
    assert xref_columns(world, stream_id)["document_id"] == model


# --- where S1 pinned the bounds as conformance only --------------------------------------------


@pytest.mark.parametrize(
    "bad",
    [
        {"kind": "sphere"},
        {"page": 0},
        {"page": 10000},
        {"fragment": "x" * 6001},
        {"location_text": "y" * 201},
    ],  # fmt: skip
)
def test_a_value_out_of_bounds_is_refused_where_the_module_is_installed(
    world: World, bad: dict[str, Any]
) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    values = {"kind": "drawing", "document_id": world.open_doc, **bad}
    assert isinstance(refusal(world, "dora", stream_id, version, values), ModelsRuleError)


def test_a_model_with_a_page_is_refused(world: World) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    error = refusal(world, "dora", stream_id, version, model_values(world.stored(), page=3))
    assert str(error) == MSG_XREF_PAGE


def test_the_guard_is_not_there_without_the_module(world: World) -> None:
    """The core-only counterpart: with no Models module installed the write is stored as before."""
    from tl_core.modules import load_modules

    stream_id, version = make(world, "quality.PunchItem")
    others = [spec for spec in load_modules() if spec.name != "models"]
    with use_modules(others):
        _, event = write(world, "dora", stream_id, version, model_values("DOC-1", page=0))
    assert event.payload["conformance"] == "nonconformant"


# --- atomic ------------------------------------------------------------------------------------


def test_the_guard_and_the_write_share_the_transaction(world: World) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    model = world.stored()
    before = world.count()
    with pytest.raises(RuntimeError, match="after the guard"):
        with open_uow(world.db) as uow:
            with cf.use_viewer(cf.viewer_for_actor(uow.conn(), "user:dora")):
                handle_set_pset_values(uow, command(stream_id, version, model_values(model)))
            raise RuntimeError("after the guard")
    assert world.count() == before
    assert "document_id" not in xref_columns(world, stream_id)


def test_a_failing_guard_leaves_nothing(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    stream_id, version = make(world, "quality.PunchItem")
    model = world.stored()

    def explode(*_: Any) -> str:
        raise RuntimeError("secret cause")

    monkeypatch.setattr(xref_guard, "_class_of", explode)
    error = refusal(world, "dora", stream_id, version, model_values(model))
    assert "secret cause" not in str(error)
    assert "document_id" not in xref_columns(world, stream_id)


# --- the testkit function ----------------------------------------------------------------------


def test_the_restricted_model_is_read_by_a_controller_and_not_by_a_user(world: World) -> None:
    model, document = restricted_model(world)
    assert document != world.open_doc
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        assert views.get_model(conn, SCOPE, model, viewer=USER) is None
        assert views.get_model(conn, SCOPE, model, viewer=AGENT) is None
        found = views.get_model(conn, SCOPE, model, viewer=CONTROLLER)
        assert found is not None and found.document_id == document and found.storage == "stored"
        public = world.stored()
    with open_uow(world.db, readonly=True) as uow:
        assert views.get_model(uow.conn(), SCOPE, public, viewer=USER) is not None


def test_a_real_restricted_record_takes_a_restricted_model_and_hides_from_a_user(
    world: World,
) -> None:
    """No stand-in: a restricted RFI (its own class) and a model on a restricted document."""
    corr = CorrWorld(world.db)
    raised = corr.raise_technical()
    made = corr.set_class(raised.stream_id, "restricted")
    model, _ = restricted_model(world)
    public = world.stored(title="Public")
    version, event = write(world, "dora", raised.stream_id, made.version, model_values(model))
    assert event.payload["conformance"] == "ok"
    assert xref_columns(world, raised.stream_id)["document_id"] == model
    write(world, "dora", raised.stream_id, version, model_values(public))  # a laxer model is fine
