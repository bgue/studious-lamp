"""P2-MOD2 S2: ``visible_page``, the route-side filter, as five readers (ADR-0016, ADR-0023).

The world is a fake module whose items have a class column: ``open`` (internal), ``shut``
(restricted), a record that is read (``rec``), a hidden record, and a model on each. A locator
that ignores the viewer returns hits on all of them; the page must hold what the reader may read.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Connection, text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.ledger import Event
from tl_core.locators import (
    BadCursor,
    DrawingHit,
    FakeLocator,
    Hit,
    LocatorPage,
    LocatorQuery,
    LocatorUnavailable,
    ModelHit,
    visible_page,
)
from tl_core.locators import visible as vis
from tl_core.modules import ConfidentialSource, ModuleSpec, use_modules
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import Command
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.records import create_module_record

FIXTURES = Path(__file__).resolve().parents[4] / "schema" / "fixtures"
ITEM = "vault.Item"
BOTH: list[Any] = ["drawing", "model"]

USER = cf.Viewer(actor="user:ann", level=0, account="user:ann")
CONTROLLER = cf.Viewer(actor="user:ctl", level=1, account="user:ctl")
AGENT = cf.Viewer(actor="agent:x", level=0, account="")
ADMIN = cf.Viewer(actor="user:boss", level=1, account="user:boss")
SYSTEM = cf.Viewer(actor="system", level=1, account="", system=True)
READERS = {"user": USER, "controller": CONTROLLER, "agent": AGENT, "admin": ADMIN, "system": SYSTEM}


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


@dataclass
class World:
    db: DbTarget
    ids: dict[str, str]

    def add(self, name: str, klass: str) -> str:
        with open_uow(self.db) as uow:
            made = create_module_record(
                uow,
                Command(actor="user:u", source="test", scope="project:P200"),
                record_type=ITEM,
                title=f"SECRET-{name}",
                key=f"K-{name}",
            )
            uow.conn().execute(
                text("INSERT INTO cur_vault_item (id, klass) VALUES (:i, :k)"),
                {"i": made.stream_id, "k": klass},
            )
        self.ids[name] = made.stream_id
        return made.stream_id

    def page(
        self,
        locator: Any,
        viewer: cf.Viewer,
        record: str = "rec",
        *,
        kinds: Sequence[Any] = BOTH,
        limit: int = 20,
        cursor: str | None = None,
    ) -> LocatorPage:
        rid = self.ids.get(record, record)
        with open_uow(self.db, readonly=True) as uow:
            return visible_page(uow.conn(), locator, viewer, rid, kinds, limit, cursor)


@pytest.fixture
def world(new_db: Callable[[], DbTarget]) -> World:
    db = new_db()
    create_schema(db)
    w = World(db, {})
    for name, klass in (
        ("rec", "internal"),  # the record asked about
        ("hidden-rec", "restricted"),  # a record a plain reader may not read
        ("open", "internal"),  # a readable document
        ("shut", "restricted"),  # a restricted document
        ("open-model", "internal"),
        ("shut-model", "restricted"),
        ("gone", "Confidential"),  # a class nobody knows: hidden from everyone
    ):
        w.add(name, klass)
    return w


def frag(doc: str, n: int = 1) -> str:
    return f"tlf:1/d/{doc}@~?p={n}"


def mfrag(doc: str, n: int = 1) -> str:
    gid = f"0{n:021d}"
    return f"tlf:1/m/{doc}@~?e={gid}"


def dhit(doc: str, n: int = 1, *, conf: float | None = None) -> DrawingHit:
    return DrawingHit(
        doc, frag(doc, n), f"hit {n}", round(1 - n / 1000, 3) if conf is None else conf, "tag"
    )


def mhit(doc: str, model: str, n: int = 1) -> ModelHit:
    return ModelHit(doc, model, mfrag(doc, n), f"model hit {n}", round(0.5 - n / 1000, 3), "guid")


def labels(page: LocatorPage) -> list[str]:
    return [h.label for h in page.hits]


Pages = Sequence[Sequence[Hit]]


class Scripted:
    """A locator of fixed raw pages; its cursor is ``p<n>``; ``endless`` never ends."""

    def __init__(self, pages: Pages, *, endless: bool = False) -> None:
        self.pages, self.endless, self.calls = pages, endless, 0
        self.seen_limits: list[int] = []

    def locate(
        self, query: LocatorQuery, viewer: cf.Viewer, *, limit: int, cursor: str | None
    ) -> LocatorPage:
        self.calls += 1
        self.seen_limits.append(limit)
        n = int(cursor[1:]) if cursor else 0
        hits = tuple(self.pages[n]) if n < len(self.pages) else ()
        more = self.endless or n + 1 < len(self.pages)
        return LocatorPage(hits, "as-of", f"p{n + 1}" if more else None)


def mixed_hits(w: World) -> list[Hit]:
    i = w.ids
    return [
        dhit(i["open"], 1),
        dhit(i["shut"], 2),
        mhit(i["open-model"], i["open-model"], 3),
        mhit(i["shut-model"], i["shut-model"], 4),
        dhit(i["gone"], 5),
        dhit("01ARZ3NDEKTSV4RRFFQ69G5FAV", 6),  # names no record at all
    ]


# --- five readers ---------------------------------------------------------------------------------


def test_five_readers_see_only_what_they_may_read(world: World) -> None:
    locator = FakeLocator.from_hits({world.ids["rec"]: mixed_hits(world)})
    expect = {
        "user": ["hit 1", "model hit 3"],
        "agent": ["hit 1", "model hit 3"],
        "controller": ["hit 1", "hit 2", "model hit 3", "model hit 4"],
        "admin": ["hit 1", "hit 2", "model hit 3", "model hit 4"],
        # the system reads even the class nobody knows; a hit that names no record is never shown
        "system": ["hit 1", "hit 2", "hit 5", "model hit 3", "model hit 4"],
    }
    for name, viewer in READERS.items():
        page = world.page(locator, viewer)
        assert labels(page) == expect[name], name
        assert page.next_cursor is None
        assert world.page(locator, viewer) == page  # the same call twice, the same page
    # the raw page does hold the restricted hits: the filter is what keeps them back
    raw = locator.locate(
        LocatorQuery(world.ids["rec"], frozenset(BOTH)), cf.LOWEST, limit=50, cursor=None
    )
    assert len(raw.hits) == 6


def test_a_hit_whose_fragment_names_another_document_is_judged_by_both(world: World) -> None:
    i = world.ids
    sly = DrawingHit(i["open"], frag(i["shut"]), "sly", 0.9, "tag")  # open id, restricted fragment
    sly_model = ModelHit(i["open"], i["shut-model"], mfrag(i["open"]), "sly m", 0.8, "guid")
    locator = FakeLocator.from_hits({i["rec"]: [sly, sly_model, dhit(i["open"], 3)]})
    assert labels(world.page(locator, USER)) == ["hit 3"]
    assert labels(world.page(locator, CONTROLLER)) == ["hit 3", "sly", "sly m"]


def test_kinds_narrow_the_answer(world: World) -> None:
    locator = FakeLocator.from_hits({world.ids["rec"]: mixed_hits(world)})
    assert labels(world.page(locator, CONTROLLER, kinds=["model"])) == [
        "model hit 3",
        "model hit 4",
    ]
    assert labels(world.page(locator, USER, kinds=["drawing"])) == ["hit 1"]
    assert labels(world.page(locator, USER, kinds=[])) == ["hit 1", "model hit 3"]  # default: both


def test_a_locator_that_ignores_the_viewer_is_still_safe(world: World) -> None:
    seen: list[cf.Viewer] = []

    class Careless:
        def locate(
            self, query: LocatorQuery, viewer: cf.Viewer, *, limit: int, cursor: str | None
        ) -> LocatorPage:
            seen.append(viewer)
            return LocatorPage(tuple(mixed_hits(world)), None, None)

    assert labels(world.page(Careless(), USER)) == ["hit 1", "model hit 3"]
    assert seen == [USER]  # the viewer is passed down


# --- twins ----------------------------------------------------------------------------------------


def test_no_hits_and_all_hits_hidden_are_one_answer(world: World) -> None:
    i = world.ids
    nothing = FakeLocator.from_hits({}, index_as_of="2026-01-01")
    hidden = FakeLocator.from_hits(
        {
            i["rec"]: [
                dhit(i["shut"], 1),
                mhit(i["shut-model"], i["shut-model"], 2),
                dhit(i["gone"], 3),
            ]
        },
        index_as_of="2026-02-02",  # even a different stamp must not tell them apart
    )
    for viewer in (USER, AGENT):
        a, b = world.page(nothing, viewer), world.page(hidden, viewer)
        assert a == b and repr(a) == repr(b)
        assert a == LocatorPage(hits=(), index_as_of=None, next_cursor=None)


def test_a_hidden_record_and_a_missing_one_raise_the_same_error(world: World) -> None:
    locator = FakeLocator.from_hits({})
    missing = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
    errors = []
    for rid in (world.ids["hidden-rec"], missing):
        with pytest.raises(RecordNotFoundError) as caught:
            world.page(locator, USER, rid)
        errors.append((type(caught.value), str(caught.value).replace(rid, "<id>")))
    assert errors[0] == errors[1] == (RecordNotFoundError, "no record '<id>'")
    # the same record is found by a reader who may read it
    assert world.page(locator, CONTROLLER, world.ids["hidden-rec"]).hits == ()


def test_the_record_is_checked_before_the_locator_is_asked(world: World) -> None:
    locator = Scripted([[dhit(world.ids["open"])]])
    with pytest.raises(RecordNotFoundError):
        world.page(locator, USER, "hidden-rec")
    with pytest.raises(RecordNotFoundError):
        world.page(locator, USER, "01ARZ3NDEKTSV4RRFFQ69G5FAV")
    assert locator.calls == 0


# --- order of operations --------------------------------------------------------------------------


def test_hidden_hits_ahead_do_not_use_up_the_limit(world: World) -> None:
    i = world.ids
    hidden = [dhit(i["shut"], n) for n in (1, 2, 3)]  # the highest confidence: first
    seen = [dhit(i["open"], 4), dhit(i["open"], 5)]
    locator = FakeLocator.from_hits({i["rec"]: [*hidden, *seen]})
    page = world.page(locator, USER, limit=2)
    assert labels(page) == ["hit 4", "hit 5"] and page.next_cursor is None  # no further visible
    more = FakeLocator.from_hits({i["rec"]: [*hidden, *seen, dhit(i["open"], 6)]})
    page = world.page(more, USER, limit=2)
    assert labels(page) == ["hit 4", "hit 5"] and page.next_cursor is not None
    assert labels(world.page(more, USER, limit=2, cursor=page.next_cursor)) == ["hit 6"]


def test_following_the_cursor_visits_every_visible_hit_once_and_no_hidden_one(
    world: World,
) -> None:
    i = world.ids
    hits: list[Hit] = []
    for n in range(1, 24):  # one raw page of 23, every third one hidden
        hits.append(dhit(i["shut"] if n % 3 == 0 else i["open"], n))
    locator = FakeLocator.from_hits({i["rec"]: hits})
    got: list[str] = []
    cursor = None
    for _ in range(30):
        page = world.page(locator, USER, limit=4, cursor=cursor)
        got.extend(labels(page))
        cursor = page.next_cursor
        if cursor is None:
            break
    assert got == [f"hit {n}" for n in range(1, 24) if n % 3]
    assert world.page(locator, CONTROLLER, limit=50).hits  # a reader of all gets all 23
    assert len(world.page(locator, CONTROLLER, limit=50).hits) == 23


def test_following_the_cursor_across_raw_pages(world: World) -> None:
    i = world.ids
    pages: list[list[Hit]] = [
        [dhit(i["shut"] if (n + p) % 2 else i["open"], p * 10 + n) for n in range(1, 8)]
        for p in range(4)
    ]
    locator = Scripted(pages)
    want = [h.label for pg in pages for h in pg if h.document_id == i["open"]]
    got: list[str] = []
    cursor = None
    for _ in range(40):
        page = world.page(locator, USER, limit=3, cursor=cursor)
        got.extend(labels(page))
        cursor = page.next_cursor
        if cursor is None:
            break
    assert sorted(got) == sorted(want) and len(got) == len(set(got))
    assert all(n == vis.RAW_LIMIT for n in locator.seen_limits)  # a raw page, whatever the limit


def test_a_full_page_has_a_cursor_only_when_a_further_visible_hit_exists_behind_it(
    world: World,
) -> None:
    i = world.ids
    full = [dhit(i["open"], 1), dhit(i["open"], 2)]
    only_hidden_behind = Scripted([full, [dhit(i["shut"], 3)], [dhit(i["gone"], 4)]])
    page = world.page(only_hidden_behind, USER, limit=2)
    assert labels(page) == ["hit 1", "hit 2"] and page.next_cursor is None
    visible_behind = Scripted([full, [dhit(i["shut"], 3)], [dhit(i["open"], 4)]])
    page = world.page(visible_behind, USER, limit=2)
    assert labels(page) == ["hit 1", "hit 2"] and page.next_cursor is not None
    assert labels(world.page(visible_behind, USER, limit=2, cursor=page.next_cursor)) == ["hit 4"]


def test_the_hits_are_in_one_order_confidence_then_drawings_before_models(world: World) -> None:
    i = world.ids
    m = ModelHit(i["open"], i["open-model"], mfrag(i["open"], 9), "m high", 0.9, "guid")
    d_none = DrawingHit(i["open"], frag(i["open"], 8), "d none", None, "tag")
    d_tie = DrawingHit(i["open"], frag(i["open"], 3), "d tie", 0.9, "tag")
    m_tie = DrawingHit(i["open"], frag(i["open"], 2), "d tie 2", 0.9, "tag")
    low = DrawingHit(i["open"], frag(i["open"], 1), "d low", 0.2, "tag")
    raw = [d_none, low, m, d_tie, m_tie]
    want = ["d tie 2", "d tie", "m high", "d low", "d none"]
    for shuffled in (raw, raw[::-1], raw[2:] + raw[:2]):
        locator = FakeLocator.from_hits({i["rec"]: shuffled})
        assert labels(world.page(locator, USER)) == want


def test_no_type_the_page_uses_has_a_total_or_a_count() -> None:
    for cls in (LocatorPage, LocatorQuery, DrawingHit, ModelHit):
        assert not {f.name for f in fields(cls)} & {"total", "count"}
        assert not {n for n in dir(cls) if "total" in n or "count" in n}


# --- the work bound -------------------------------------------------------------------------------


def test_eleven_raw_pages_of_hidden_hits_are_an_empty_page_with_no_cursor(world: World) -> None:
    i = world.ids
    pages = [[dhit(i["shut"], p * 10 + n) for n in range(1, 4)] for p in range(11)]
    locator = Scripted(pages)
    page = world.page(locator, USER)
    nothing = world.page(FakeLocator.from_hits({}), USER)
    assert page == nothing and repr(page) == repr(nothing)
    assert page.next_cursor is None and locator.calls == vis.WORK_BOUND  # not 11
    # a reader who may read them gets them
    assert len(world.page(Scripted(pages), CONTROLLER, limit=50).hits) >= 30


def test_a_visible_hit_in_the_first_of_eleven_pages_gives_a_short_page_and_a_cursor(
    world: World,
) -> None:
    i = world.ids
    pages: list[Sequence[Hit]] = [[dhit(i["open"], 1)]]
    pages += [[dhit(i["shut"], 10 + p)] for p in range(10)]  # eleven raw pages in all
    locator = Scripted(pages)
    page = world.page(locator, USER)
    assert labels(page) == ["hit 1"] and page.next_cursor is not None
    assert locator.calls == vis.WORK_BOUND
    nxt = world.page(locator, USER, cursor=page.next_cursor)  # the pull goes on from page 10
    assert nxt.hits == () and nxt.next_cursor is None


def test_a_page_with_no_visible_hit_never_has_a_cursor_whatever_the_raw_cursor(
    world: World,
) -> None:
    i = world.ids
    always_more = Scripted([[dhit(i["shut"], 1)]], endless=True)
    page = world.page(always_more, USER)
    assert page == LocatorPage((), None, None) and always_more.calls == vis.WORK_BOUND
    empty_but_more = Scripted([[]], endless=True)
    assert world.page(empty_but_more, USER) == LocatorPage((), None, None)
    # and a cursor into the empty tail is not kept either
    some = Scripted([[dhit(i["open"], 1)]] + [[] for _ in range(20)], endless=True)
    first = world.page(some, USER)
    assert first.next_cursor is not None  # the bound stopped it with a hit on the page
    assert world.page(some, USER, cursor=first.next_cursor) == LocatorPage((), None, None)


# --- the cursor, failures -------------------------------------------------------------------------


def a_cursor(world: World) -> tuple[Any, str]:
    i = world.ids
    locator = FakeLocator.from_hits({i["rec"]: [dhit(i["open"], n) for n in range(1, 6)]})
    page = world.page(locator, USER, limit=2)
    assert page.next_cursor is not None
    return locator, page.next_cursor


def test_the_cursor_is_opaque_and_carries_version_kinds_raw_cursor_and_position(
    world: World,
) -> None:
    import base64

    _, cursor = a_cursor(world)
    body = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
    assert body["v"] == 1 and body["k"] == "drawing,model" and body["r"] is None and body["p"] == 2


def test_a_tampered_truncated_or_foreign_cursor_is_a_bad_cursor(world: World) -> None:
    import base64

    locator, cursor = a_cursor(world)
    assert labels(world.page(locator, USER, limit=2, cursor=cursor)) == ["hit 3", "hit 4"]
    body = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))

    def pack(**over: object) -> str:
        return base64.urlsafe_b64encode(json.dumps({**body, **over}).encode()).decode()

    flipped = cursor[:-3] + ("A" if cursor[-3] != "A" else "B") + cursor[-2:]
    bad = [
        flipped,
        cursor[:-5],
        cursor[: len(cursor) // 2],
        "",
        "!!!",
        "e30",  # {}
        "W10",  # []
        pack(p=1),  # position changed, checksum not
        pack(v=2),
        pack(k="model"),
        pack(p=-1),
        pack(p=True),
        pack(p=vis.RAW_LIMIT + 1),
        pack(r=5),
        "A" * 5000,
        "é" * 8,
    ]
    for value in bad:
        with pytest.raises(BadCursor):
            world.page(locator, USER, limit=2, cursor=value)
    # kinds differ; and another record's cursor is not this record's
    with pytest.raises(BadCursor):
        world.page(locator, USER, kinds=["model"], limit=2, cursor=cursor)
    with pytest.raises(BadCursor):
        world.page(locator, USER, "open", limit=2, cursor=cursor)
    # the same kinds in another order are the same kinds
    assert world.page(locator, USER, kinds=["model", "drawing"], limit=2, cursor=cursor).hits


def test_a_locator_that_raises_is_unavailable_and_says_nothing_of_why(world: World) -> None:
    class Broken:
        def locate(self, *a: Any, **k: Any) -> LocatorPage:
            raise RuntimeError("password=hunter2 at db.internal")

    with pytest.raises(LocatorUnavailable) as caught:
        world.page(Broken(), USER)
    err = caught.value
    assert str(err) == "locator unavailable" and err.retry_after == vis.RETRY_AFTER
    assert err.__cause__ is None and err.__suppress_context__
    assert "hunter2" not in repr(err) and "hunter2" not in str(err.args)


def test_a_locator_unavailable_passes_through_unchanged(world: World) -> None:
    class Down:
        def locate(self, *a: Any, **k: Any) -> LocatorPage:
            raise LocatorUnavailable(retry_after=7)

    with pytest.raises(LocatorUnavailable) as caught:
        world.page(Down(), USER)
    assert caught.value.retry_after == 7


def test_a_locator_that_returns_nonsense_is_unavailable(world: World) -> None:
    class Nonsense:
        def __init__(self, answer: Any) -> None:
            self.answer = answer

        def locate(self, *a: Any, **k: Any) -> Any:
            return self.answer

    big = tuple(dhit(world.ids["open"], n) for n in range(1, vis.RAW_LIMIT + 2))
    for answer in (None, "x", LocatorPage(big, None, None), SimpleNamespace(hits=())):
        with pytest.raises(LocatorUnavailable):
            world.page(Nonsense(answer), USER)
    odd = LocatorPage(("not a hit",), None, None)  # type: ignore[arg-type]
    with pytest.raises(LocatorUnavailable):
        world.page(Nonsense(odd), USER)


def test_limit_is_1_to_50(world: World) -> None:
    locator = FakeLocator.from_hits({})
    for bad in (0, -1, 51, True):
        with pytest.raises(ValueError, match="limit"):
            world.page(locator, USER, limit=bad)
    assert world.page(locator, USER, limit=1).hits == ()
    assert world.page(locator, USER, limit=50).hits == ()
    with pytest.raises(ValueError, match="kinds"):
        world.page(locator, USER, kinds=["video"])


# --- the measure ----------------------------------------------------------------------------------


def test_measure_a_page_when_100_hits_are_hidden(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    """No assertion on the time (the report records it); the page itself is asserted."""
    i = world.ids
    hits: list[Hit] = [*(dhit(i["shut"], n) for n in range(1, 101)), dhit(i["open"], 101)]
    locator = FakeLocator.from_hits({i["rec"]: hits})
    started = time.perf_counter()
    page = world.page(locator, USER)
    elapsed = time.perf_counter() - started
    assert labels(page) == ["hit 101"]
    with capsys.disabled():
        print(f"MEASURE page with 100 hidden hits: {elapsed * 1000:.1f} ms")


from types import SimpleNamespace  # noqa: E402
