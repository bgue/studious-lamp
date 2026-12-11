"""P2-MOD2 S2: the fake locator over a small world (the demo project's anchor records)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from sqlalchemy import Connection, text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core.confidentiality import LOWEST
from tl_core.ledger import Event
from tl_core.locators import (
    DrawingHit,
    FakeLocator,
    Kind,
    LocatorPage,
    LocatorQuery,
    ModelHit,
    build_locator,
)
from tl_core.locators import fake_data as data
from tl_core.locators.fragment import DrawingFragment, ModelFragment, parse_fragment
from tl_core.modules import ConfidentialSource, ModuleSpec, use_modules
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import Command
from tl_core.services.records import create_module_record

FIXTURES = Path(__file__).resolve().parents[4] / "schema" / "fixtures"
ITEM = "vault.Item"
BOTH: frozenset[Kind] = frozenset({"model", "drawing"})


class _Projector:
    name = "vault"
    handles = frozenset({"Vault.Never"})

    def ddl(self, dialect: str) -> list[str]:
        return ["CREATE TABLE IF NOT EXISTS cur_vault_item (id TEXT PRIMARY KEY, klass TEXT)"]

    def apply(self, conn: Connection, event: Event) -> None:
        return None

    def reset(self, conn: Connection) -> None:
        return None


@pytest.fixture(autouse=True)
def world_modules() -> Iterator[None]:
    source = ConfidentialSource(
        record_types=frozenset({ITEM}),
        table="cur_vault_item",
        id_column="id",
        class_column="klass",
        null_class=None,
    )
    spec = ModuleSpec(
        name="vault",
        record_types=frozenset({ITEM}),
        projectors=lambda: [_Projector()],
        confidential=(source,),
    )
    with use_provider(DirectorySchemaProvider(FIXTURES)), use_modules([spec]):
        yield


def make_world(db: DbTarget, keys: dict[str, str]) -> dict[str, str]:
    """Records by number (key); the value is the class. Returns the ids by number."""
    ids: dict[str, str] = {}
    for key, klass in keys.items():
        with open_uow(db) as uow:
            made = create_module_record(
                uow,
                Command(actor="user:u", source="test", scope="project:P200"),
                record_type=ITEM,
                title=f"T-{key}",
                key=key,
                composed_key=True,
            )
            uow.conn().execute(
                text("INSERT INTO cur_vault_item (id, klass) VALUES (:i, :k)"),
                {"i": made.stream_id, "k": klass},
            )
        ids[key] = made.stream_id
    return ids


DEMO = {
    "200-V-1027": "internal",
    "300-T-101": "internal",
    "NOHITS-1": "internal",
    data.REVISED_PID: "internal",
    f"{data.REVISED_PID}@A": "internal",
    data.RESTRICTED_PID: "restricted",
    data.MODEL_DOCUMENT: "internal",
    data.MODEL_RECORD: "internal",
}


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


def raw(db: DbTarget, record_id: str, *, limit: int = 50, cursor: str | None = None) -> LocatorPage:
    with open_uow(db, readonly=True) as uow:
        fake = FakeLocator.from_connection(uow.conn())
        return fake.locate(LocatorQuery(record_id, BOTH), LOWEST, limit=limit, cursor=cursor)


def test_the_demo_record_gives_the_listed_hits(db: DbTarget) -> None:
    ids = make_world(db, DEMO)
    page = raw(db, ids["200-V-1027"])
    assert page.next_cursor is None and page.index_as_of == data.INDEX_AS_OF
    drawings = [h for h in page.hits if isinstance(h, DrawingHit)]
    models = [h for h in page.hits if isinstance(h, ModelHit)]
    assert len(drawings) == 3 and len(models) == 1
    frags = [parse_fragment(h.fragment) for h in drawings]
    assert all(isinstance(f, DrawingFragment) for f in frags)
    assert any(isinstance(f, DrawingFragment) and f.region and f.page == 1 for f in frags)
    # the superseded revision names its revision record
    old = next(h for h in drawings if "superseded" in h.label)
    assert parse_fragment(old.fragment).rev == ids[f"{data.REVISED_PID}@A"]  # type: ignore[union-attr]
    current = next(h for h in drawings if h.document_id == ids[data.REVISED_PID] and h is not old)
    assert parse_fragment(current.fragment).rev == "~"  # type: ignore[union-attr]
    # the model hit has a selection and names the model document and the model record
    m = models[0]
    frag = parse_fragment(m.fragment)
    assert isinstance(frag, ModelFragment) and frag.elements
    assert (m.document_id, m.model_id) == (ids[data.MODEL_DOCUMENT], ids[data.MODEL_RECORD])


def test_the_restricted_document_hit_is_in_the_raw_page(db: DbTarget) -> None:
    ids = make_world(db, DEMO)
    page = raw(db, ids["200-V-1027"])  # the fake ignores the viewer: it is the lowest here
    assert ids[data.RESTRICTED_PID] in {h.document_id for h in page.hits}


def test_a_second_record_has_a_model_hit_with_a_box(db: DbTarget) -> None:
    ids = make_world(db, DEMO)
    page = raw(db, ids["300-T-101"])
    model = next(h for h in page.hits if isinstance(h, ModelHit))
    frag = parse_fragment(model.fragment)
    assert isinstance(frag, ModelFragment) and frag.box and len(frag.elements) == 2


def test_an_unknown_record_and_one_without_data_are_empty(db: DbTarget) -> None:
    ids = make_world(db, DEMO)
    empty = LocatorPage(hits=(), index_as_of=data.INDEX_AS_OF, next_cursor=None)
    assert raw(db, ids["NOHITS-1"]) == empty
    assert raw(db, "01ARZ3NDEKTSV4RRFFQ69G5FAV") == empty


def test_two_calls_give_equal_pages_and_paging_visits_each_hit_once(db: DbTarget) -> None:
    ids = make_world(db, DEMO)
    rid = ids["200-V-1027"]
    assert raw(db, rid) == raw(db, rid)
    seen: list[object] = []
    cursor = None
    for _ in range(10):
        page = raw(db, rid, limit=1, cursor=cursor)
        seen.extend(page.hits)
        cursor = page.next_cursor
        if cursor is None:
            break
    assert seen == list(raw(db, rid).hits)


def test_a_hit_on_a_document_the_world_lacks_is_not_made(db: DbTarget) -> None:
    ids = make_world(db, {"200-V-1027": "internal", data.REVISED_PID: "internal"})
    page = raw(db, ids["200-V-1027"])
    assert [h.label for h in page.hits] == ["P&ID 4702 sheet 1 rev B: V-1027"]


def test_kinds_are_honoured(db: DbTarget) -> None:
    ids = make_world(db, DEMO)
    with open_uow(db, readonly=True) as uow:
        fake = FakeLocator.from_connection(uow.conn())
        only = fake.locate(
            LocatorQuery(ids["200-V-1027"], frozenset[Kind]({"model"})),
            LOWEST,
            limit=50,
            cursor=None,
        )
    assert [type(h) for h in only.hits] == [ModelHit]


def test_from_hits_answers_by_record_id() -> None:
    hit = DrawingHit("D1", f"tlf:1/d/{'0' * 26}@~", "x", 0.5, "tag")
    fake = FakeLocator.from_hits({"R1": [hit]}, index_as_of=None)
    page = fake.locate(LocatorQuery("R1", BOTH), LOWEST, limit=5, cursor=None)
    assert page == LocatorPage((hit,), None, None)
    assert fake.locate(LocatorQuery("R2", BOTH), LOWEST, limit=5, cursor=None).hits == ()


def test_a_cursor_that_is_not_the_fakes_is_refused() -> None:
    fake = FakeLocator.from_hits({})
    for bad in ("x", "o", "o-1", "5"):
        with pytest.raises(ValueError, match="cursor"):
            fake.locate(LocatorQuery("R1", BOTH), LOWEST, limit=5, cursor=bad)


def test_the_fake_is_built_through_the_registry(
    db: DbTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    ids = make_world(db, DEMO)
    monkeypatch.setenv("TL_LOCATOR", "fake")
    with open_uow(db, readonly=True) as uow:
        locator = build_locator(uow.conn())
        page = locator.locate(LocatorQuery(ids["300-T-101"], BOTH), LOWEST, limit=50, cursor=None)
    assert len(page.hits) == 2
