"""The built-in ``xref`` locator (ADR-0033 decision 9; P2-MOD2 S5).

A record that carries an ``xref`` answers where it sits, from its own promoted columns. The
locator never decides confidentiality (``visible_page`` does) and never shows an error text for a
bad column: a bad value is an empty page.
"""

from __future__ import annotations

from collections.abc import Iterator
from importlib.metadata import entry_points
from typing import Any

import pytest
from sqlalchemy import event
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.locators import (
    DrawingHit,
    LocatorPage,
    LocatorQuery,
    ModelHit,
    build_locator,
    locator_offered,
    visible_page,
)
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import Command
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.services.records import create_module_record
from tl_mod_models.xref_locator import XrefLocator, build_xref_locator
from tl_testkit.models.world import FIXTURES, SCOPE, World, without_xref_guard
from tl_testkit.subjects import fill_subjects

AGENT = cf.Viewer(actor="agent:bot", level=0, account="")
CONTROLLER = cf.Viewer(actor="user:dora", level=1, account="user:dora")
BOTH = frozenset({"model", "drawing"})
MISSING = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
GID = "2O2Fr$t4X7Zf8NOew3FLOH"


@pytest.fixture(autouse=True)
def schemas() -> Iterator[None]:
    with use_provider(DirectorySchemaProvider(FIXTURES)):
        yield


def raise_record(world: World, key: str = "K-1") -> tuple[str, int]:
    with open_uow(world.db) as uow:
        made = create_module_record(
            uow,
            Command(actor="user:dora", source="test", scope=SCOPE),
            record_type="quality.PunchItem",
            title=key,
            key=key,
        )
        fill_subjects(uow.conn(), [made.stream_id])
    return made.stream_id, made.version


def put_xref(world: World, record: tuple[str, int], **values: Any) -> str:
    stream_id, version = record
    with open_uow(world.db) as uow:
        handle_set_pset_values(
            uow,
            SetPsetValues(
                actor="user:dora",
                source="test",
                scope=SCOPE,
                stream_id=stream_id,
                expected_version=version,
                pset="xref",
                layer="standard",
                values=values,
            ),
        )
    return stream_id


def put_stale_xref(world: World, record: tuple[str, int], **values: Any) -> str:
    """A value the write guard refuses (a missing or stricter model, a fragment that disagrees
    with its columns), written where the guard is not installed: the reader side must still hold."""
    with without_xref_guard():
        return put_xref(world, record, **values)


def locate(
    world: World, record_id: str, viewer: cf.Viewer = CONTROLLER, kinds: frozenset[Any] = BOTH
) -> LocatorPage:
    with open_uow(world.db, readonly=True) as uow:
        locator = build_xref_locator(uow.conn())
        return locator.locate(LocatorQuery(record_id, kinds), viewer, limit=50, cursor=None)


def test_a_model_xref_gives_one_model_hit_built_from_the_columns(world: World) -> None:
    model = world.stored(title="Plant")
    record = put_xref(world, raise_record(world), kind="model", document_id=model)
    page = locate(world, record)
    assert page.hits == (
        ModelHit(
            document_id=world.open_doc,  # the class subject of a stored model is its document
            model_id=model,
            fragment=f"tlf:1/m/{model}@~",
            label="Location",
            confidence=None,
            matched_on="xref",
        ),
    )
    assert page.next_cursor is None and page.index_as_of is None


def test_the_class_subject_of_an_external_model_is_the_model_itself(world: World) -> None:
    model = world.register(title="Outside")
    revision = world.revision_of(model)
    record = put_xref(
        world, raise_record(world), kind="model", document_id=model, revision_id=revision
    )
    (hit,) = locate(world, record).hits
    assert isinstance(hit, ModelHit)
    assert (hit.document_id, hit.model_id) == (model, model)
    assert hit.fragment == f"tlf:1/m/{model}@{revision}"


def test_a_scope_and_a_location_text_are_in_the_hit(world: World) -> None:
    model = world.stored(title="Plant")
    scope = str(
        world.call(
            "dora",
            "AddScope",
            model_id=model,
            title="L2",
            storage="stored",
            document_id=world.open_doc,
        ).stream_id
    )
    record = put_xref(
        world,
        raise_record(world),
        kind="model",
        document_id=model,
        scope_id=scope,
        location_text="  Level\x07 2, east  ",
    )
    (hit,) = locate(world, record).hits
    assert hit.fragment == f"tlf:1/m/{model}@~?s={scope}"
    assert hit.label == "Level 2, east"  # plain text: control characters removed


def test_a_label_is_cut_at_120_and_a_blank_one_is_the_fixed_text(world: World) -> None:
    model = world.stored()
    record = put_xref(
        world, raise_record(world), kind="model", document_id=model, location_text="x" * 200
    )
    (hit,) = locate(world, record).hits
    assert hit.label == "x" * 120
    blank = put_xref(
        world, raise_record(world, "K-2"), kind="model", document_id=model, location_text="\x07\x08"
    )
    assert locate(world, blank).hits[0].label == "Location"


def test_a_drawing_xref_gives_one_drawing_hit(world: World) -> None:
    external = world.register(title="Drawing set")
    record = put_xref(world, raise_record(world), kind="drawing", document_id=external, page=3)
    assert locate(world, record).hits == (
        DrawingHit(
            document_id=external,
            fragment=f"tlf:1/d/{external}@~?p=3",
            label="Location",
            confidence=None,
            matched_on="xref",
        ),
    )


def test_the_stored_fragment_is_used_when_it_is_canonical_and_agrees_with_the_columns(
    world: World,
) -> None:
    model = world.stored()
    stored = f"tlf:1/m/{model}@~?e={GID}"
    record = put_xref(world, raise_record(world), kind="model", document_id=model, fragment=stored)
    assert locate(world, record).hits[0].fragment == stored
    external = world.register(title="Sheet")
    drawing = f"tlf:1/d/{external}@~?p=2&r=0.1,0.2,0.5,0.6"
    placed = put_xref(
        world, raise_record(world, "K-2"), kind="drawing", document_id=external, page=2,
        fragment=drawing,
    )  # fmt: skip
    assert locate(world, placed).hits[0].fragment == drawing


@pytest.mark.parametrize(
    "stored",
    [
        "not a fragment",  # does not parse
        "tlf:1/m/{other}@~",  # another document than the column names: the columns win
        "tlf:1/d/{model}@~?p=1",  # the other kind
        "tlf:1/m/{model}@{missing}",  # another revision
        "tlf:1/m/{model}@~?s={missing}",  # a scope the columns do not name
        "x" * 7000,  # oversize
    ],
)
def test_a_stored_fragment_that_does_not_agree_gives_the_fragment_of_the_columns(
    world: World, stored: str
) -> None:
    model, other = world.stored(), world.stored(title="Other")
    stored = stored.format(model=model, other=other, missing=MISSING)
    record = put_stale_xref(
        world, raise_record(world), kind="model", document_id=model, fragment=stored
    )
    (hit,) = locate(world, record).hits
    assert hit.fragment == f"tlf:1/m/{model}@~"


def test_a_drawing_page_the_fragment_and_the_columns_disagree_on_is_the_columns_page(
    world: World,
) -> None:
    external = world.register(title="Sheet")
    record = put_xref(
        world, raise_record(world), kind="drawing", document_id=external, page=4,
        fragment=f"tlf:1/d/{external}@~?p=9",
    )  # fmt: skip
    assert locate(world, record).hits[0].fragment == f"tlf:1/d/{external}@~?p=4"


def test_a_record_without_a_kind_or_an_xref_gives_an_empty_page(world: World) -> None:
    model = world.stored()
    first = put_stale_xref(world, raise_record(world), document_id=model)  # no kind
    second = raise_record(world, "K-2")[0]  # no xref at all
    for record in (first, second):
        assert locate(world, record) == LocatorPage(hits=(), index_as_of=None, next_cursor=None)


def test_a_record_the_connection_does_not_hold_gives_an_empty_page(world: World) -> None:
    put_xref(world, raise_record(world), kind="model", document_id=world.stored())
    assert locate(world, MISSING).hits == ()


def test_before_any_xref_was_written_the_columns_do_not_exist_and_the_page_is_empty(
    world: World,
) -> None:
    record = raise_record(world)[0]
    assert locate(world, record).hits == ()


@pytest.mark.parametrize(
    "values",
    [
        {"document_id": "D" * 129},  # oversize id
        {"revision_id": "R" * 129},
        {"scope_id": "S" * 129},
        {"document_id": "not-a-record-id"},  # cannot be written as a fragment
        {"page": 0},
        {"page": 10000},
    ],
)
def test_a_bad_or_oversize_column_is_an_empty_page_never_an_error(
    world: World, values: dict[str, Any]
) -> None:
    model = world.stored()
    base: dict[str, Any] = {"kind": "model", "document_id": model}
    record = put_stale_xref(world, raise_record(world), **{**base, **values})
    assert locate(world, record) == LocatorPage(hits=(), index_as_of=None, next_cursor=None)


def test_a_kind_the_query_does_not_ask_for_is_not_answered(world: World) -> None:
    record = put_xref(world, raise_record(world), kind="model", document_id=world.stored())
    assert locate(world, record, kinds=frozenset({"drawing"})).hits == ()
    assert len(locate(world, record, kinds=frozenset({"model"})).hits) == 1


def test_the_locator_never_decides_confidentiality_visible_page_does(world: World) -> None:
    secret = world.stored(doc=world.secret_doc, title="Secret")
    record = put_stale_xref(world, raise_record(world), kind="model", document_id=secret)
    asked = locate(world, record, viewer=AGENT)  # the locator ignores the viewer
    assert asked.hits[0].document_id == world.secret_doc
    with open_uow(world.db, readonly=True) as uow:
        shown = visible_page(
            uow.conn(), XrefLocator(uow.conn()), AGENT, record, ["model"], 20, None
        )
        allowed = visible_page(
            uow.conn(), XrefLocator(uow.conn()), CONTROLLER, record, ["model"], 20, None
        )
    assert shown.hits == ()
    assert len(allowed.hits) == 1


def test_an_xref_naming_no_model_row_is_a_hit_on_an_unknown_document(world: World) -> None:
    record = put_stale_xref(world, raise_record(world), kind="model", document_id=MISSING)
    (hit,) = locate(world, record).hits
    assert isinstance(hit, ModelHit) and hit.document_id == MISSING == hit.model_id
    with open_uow(world.db, readonly=True) as uow:  # visible_page drops it as unknown
        page = visible_page(
            uow.conn(), build_xref_locator(uow.conn()), CONTROLLER, record, [], 20, None
        )
    assert page.hits == ()


def test_the_factory_is_found_by_its_entry_point(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    points = {e.name: e.value for e in entry_points(group="throughline.locators")}
    assert points["xref"] == "tl_mod_models.xref_locator:build_xref_locator"
    monkeypatch.setenv("TL_LOCATOR", "xref")
    assert locator_offered()
    model = world.stored()
    record = put_xref(world, raise_record(world), kind="model", document_id=model)
    with open_uow(world.db, readonly=True) as uow:
        locator = build_locator(uow.conn())
        assert isinstance(locator, XrefLocator)
        page = visible_page(uow.conn(), locator, CONTROLLER, record, [], 20, None)
    assert [h.fragment for h in page.hits] == [f"tlf:1/m/{model}@~"]


def test_the_locator_reads_one_record_and_writes_nothing(world: World) -> None:
    record = put_xref(world, raise_record(world), kind="model", document_id=world.stored())
    before = world.count("events")
    seen: list[str] = []
    with open_uow(world.db, readonly=True) as uow:

        @event.listens_for(uow.conn(), "before_cursor_execute")
        def _(conn: Any, cursor: Any, statement: str, *rest: Any) -> None:
            seen.append(statement)

        XrefLocator(uow.conn()).locate(
            LocatorQuery(record, frozenset({"model", "drawing"})), CONTROLLER, limit=50, cursor=None
        )
    assert world.count("events") == before
    assert not [s for s in seen if s.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))]
    assert world.scalar("SELECT count(*) FROM cur_core_record WHERE id = :i", i=record) == 1
