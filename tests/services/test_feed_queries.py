"""Feed list queries against a real SQLite ledger (P0-I6-T02). Provided; do not edit."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import pytest
from sqlalchemy import event
from sqlalchemy.engine import Engine
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.feed.types import FeedItem
from tl_core.ledger import NewEvent
from tl_core.services.commands import CreateRecord
from tl_core.services.errors import PostNotFoundError
from tl_core.services.feed import PostToFeed, handle_post
from tl_core.services.feed_actions import (
    ReactToPost,
    RetractPost,
    handle_react_to_post,
    handle_retract_post,
)
from tl_core.services.feed_queries import get_post, list_feed
from tl_core.services.links import (
    AcceptLink,
    AddLink,
    DeclineLink,
    RetractLink,
    handle_accept_link,
    handle_add_link,
    handle_decline_link,
    handle_retract_link,
)
from tl_core.services.records import handle_create_record
from tl_core.util import new_ulid
from tl_mod_correspondence.testing import CorrWorld

P1 = "project:P123"
P2 = "project:P999"
K1, K2, K3 = "P123-REC-0001", "P123-REC-0002", "P123-REC-0003"


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


def record(db: DbTarget, key: str, scope: str = P1, actor: str = "user:jo") -> str:
    cmd = CreateRecord(
        actor=actor, source="t", scope=scope, record_type="core.Record", title=f"T {key}", key=key
    )
    with open_uow(db) as uow:
        return handle_create_record(uow, cmd).stream_id


def post(db: DbTarget, body: str, actor: str = "user:mlee", scope: str = P1, **kw: Any) -> str:
    with open_uow(db) as uow:
        cmd = PostToFeed(actor=actor, source="t", scope=scope, body=body, **kw)
        return handle_post(uow, cmd).stream_id


def feed(db: DbTarget, scope: str = P1, **kw: Any) -> Any:
    with open_uow(db, readonly=True) as uow:
        return list_feed(uow, scope, **kw)


def ids(page: Any) -> list[str]:
    return [item.id for item in page.items]


def test_the_project_feed_lists_posts_and_cards_newest_first(db: DbTarget) -> None:
    record(db, K1)
    first = post(db, "first")
    second = post(db, "second")
    page = feed(db)
    assert [i.item_type for i in page.items] == ["post", "post", "card"]
    assert ids(page)[:2] == [second, first]
    assert page.items[0].seq > page.items[1].seq > page.items[2].seq
    assert page.next_before is None and page.suggestions == {}


def test_item_type_filter(db: DbTarget) -> None:
    record(db, K1)
    pid = post(db, "hello")
    assert ids(feed(db, item_type="post")) == [pid]
    cards = feed(db, item_type="card")
    assert [i.item_type for i in cards.items] == ["card"]


def test_other_scopes_are_not_listed(db: DbTarget) -> None:
    post(db, "mine")
    post(db, "theirs", scope=P2)
    assert [i.summary for i in feed(db).items] == ["mine"]
    assert [i.summary for i in feed(db, P2).items] == ["theirs"]


def test_a_post_item_carries_tags_reactions_and_record_ids(db: DbTarget) -> None:
    rec = record(db, K1)
    pid = post(db, f"Spool #{K1} #hold @party:fab-a", importance="low")
    with open_uow(db) as uow:
        for actor in ("user:a", "user:b"):
            cmd = ReactToPost(actor=actor, source="t", scope=P1, post_id=pid, reaction="ack")
            handle_react_to_post(uow, cmd)
    item = feed(db, item_type="post").items[0]
    assert (item.id, item.item_type, item.scope, item.actor) == (pid, "post", P1, "user:mlee")
    assert item.summary == f"Spool #{K1} #hold @party:fab-a"
    assert item.importance == "high" and item.event_count == 1 and not item.retracted
    assert item.record_ids == (rec,)
    assert [(t.kind, t.text, t.start) for t in item.tags] == [
        ("record", K1, 6),
        ("signal", "hold", 21),
        ("mention", "party:fab-a", 27),
    ]
    assert item.tags[0].record_id == rec and item.tags[2].namespace == "party"
    assert item.reactions == {"ack": 2}


def test_a_card_item_carries_its_count_and_subjects(db: DbTarget) -> None:
    r1, r2 = record(db, K1), record(db, K2)
    (card,) = feed(db, item_type="card").items
    assert card.id.startswith("card:")
    assert (card.actor, card.importance, card.event_count) == ("user:jo", "low", 2)
    assert card.summary == "jo created 2 records"
    assert card.record_ids == (r1, r2) and card.tags == ()


def test_a_retracted_post_is_a_tombstone(db: DbTarget) -> None:
    rec = record(db, K1)
    pid = post(db, f"oops #{K1} #hold")
    with open_uow(db) as uow:
        handle_retract_post(
            uow, RetractPost(actor="user:mlee", source="t", scope=P1, post_id=pid, reason="x")
        )
    item = feed(db, item_type="post").items[0]
    assert item.retracted and item.summary == "[retracted]"
    assert item.record_ids == (rec,) and [t.kind for t in item.tags] == ["record"]
    assert ids(feed(db, tag="hold")) == []
    assert ids(feed(db, record_id=rec, item_type="post")) == [pid]


def test_the_record_feed_has_posts_and_cards_about_the_record(db: DbTarget) -> None:
    r1 = record(db, K1)
    r2 = record(db, K2, actor="user:al")
    about_1 = post(db, f"on #{K1}")
    post(db, f"on #{K2}")
    post(db, "on nothing")
    page = feed(db, record_id=r1)
    assert about_1 in ids(page)
    assert all(r1 in i.record_ids for i in page.items)
    assert [i.item_type for i in page.items].count("card") == 1
    assert r2 not in {rid for i in page.items for rid in i.record_ids}


def test_the_one_hop_toggle_adds_items_of_linked_records(db: DbTarget) -> None:
    r1, r2, r3 = record(db, K1), record(db, K2), record(db, K3)
    with open_uow(db) as uow:
        link = AddLink(actor="user:jo", source="t", scope=P1, from_id=r1, to_id=r2)
        handle_add_link(uow, link)
    on_2 = post(db, f"on #{K2}")
    on_3 = post(db, f"on #{K3}")
    plain = feed(db, record_id=r1, item_type="post")
    hop = feed(db, record_id=r1, include_linked=True, item_type="post")
    assert ids(plain) == []
    assert ids(hop) == [on_2]
    assert on_3 not in ids(feed(db, record_id=r1, include_linked=True))
    assert r3


def test_a_suggested_link_does_not_count_as_one_hop(db: DbTarget) -> None:
    r1 = record(db, K1)
    record(db, K2)
    post(db, f"on #{K1}")  # makes a suggested link post -> r1; the post is not a record
    on_2 = post(db, f"on #{K2}")
    assert on_2 not in ids(feed(db, record_id=r1, include_linked=True))


def test_hashtag_feeds(db: DbTarget) -> None:
    record(db, K1)
    held = post(db, f"stop #hold #{K1}")
    topic = post(db, "bevels #Bevel-Damage and #area:A12")
    mention = post(db, "ping @party:fab-a")
    assert ids(feed(db, tag="hold")) == [held]
    assert ids(feed(db, tag="#HOLD")) == [held]
    assert ids(feed(db, tag="bevel-damage")) == [topic]
    assert ids(feed(db, tag="area:a12")) == [topic]
    assert ids(feed(db, tag="@party:fab-a")) == [mention]
    assert ids(feed(db, tag="party:fab-a")) == []
    assert ids(feed(db, tag=K1.lower())) == []  # a record tag is found through its record
    assert ids(feed(db, tag="nothing")) == []


def test_pages_follow_before_seq(db: DbTarget) -> None:
    made = [post(db, f"post {n}") for n in range(5)]
    first = feed(db, limit=2)
    assert ids(first) == [made[4], made[3]] and first.next_before == first.items[-1].seq
    second = feed(db, limit=2, before_seq=first.next_before)
    assert ids(second) == [made[2], made[1]]
    last = feed(db, limit=2, before_seq=second.next_before)
    assert ids(last) == [made[0]] and last.next_before is None
    assert feed(db, limit=5).next_before is None


def test_labels_map_record_ids_to_keys(db: DbTarget) -> None:
    r1 = record(db, K1)
    page = feed(db)
    assert page.labels == {r1: K1}
    post(db, "no records")
    assert feed(db, item_type="post").labels == {}


def test_get_post(db: DbTarget) -> None:
    pid = post(db, "hello #bevel")
    with open_uow(db, readonly=True) as uow:
        item = get_post(uow, P1, pid)
        assert (item.id, item.summary, item.importance) == (pid, "hello #bevel", "normal")
        assert [t.kind for t in item.tags] == ["topic"]
        with pytest.raises(PostNotFoundError):
            get_post(uow, P1, "nope")
        with pytest.raises(PostNotFoundError):
            get_post(uow, P2, pid)
        card = feed(db, item_type="card")
        assert card.items == []


# --- a card tells each reader only what they may read (P2-READY S2) ------------------------------

TOUCHED = "Record.Updated"
CHANGE = {"changes": {"title": ["before", "after"]}}
NOBODY = cf.LOWEST
AGENT = cf.Viewer(actor="agent:triage")
BOB = cf.Viewer(actor="user:bob", account="user:bob")
AMY = cf.Viewer(actor="user:amy", account="user:amy")  # named on the privileged item
CTL = cf.Viewer(actor="user:ctl", level=1, account="user:ctl")
BOSS = cf.Viewer(actor="user:boss", level=1, account="user:boss")
#: The items of ``Items`` each reader may read.
MAY: list[tuple[cf.Viewer, set[str]]] = [
    (NOBODY, {"a", "b"}),
    (AGENT, {"a", "b"}),
    (BOB, {"a", "b"}),
    (AMY, {"a", "b", "priv"}),
    (CTL, {"a", "b", "sec"}),
    (BOSS, {"a", "b", "sec"}),
]


@dataclass(frozen=True)
class Items:
    world: CorrWorld
    ids: dict[str, str]  # a, b (internal), sec (restricted), priv (privileged, amy is named)

    def touch(self, *names: str) -> None:
        for name in names:
            self.world.forge_item_event(self.ids[name], TOUCHED, CHANGE)

    def file(self, name: str) -> None:
        """A raw ``File.Uploaded`` of a new file on the item."""
        file_id = new_ulid()
        payload = {"file_id": file_id, "record_id": self.ids[name], "sha256": "0" * 64}
        payload |= {"size": 1, "content_type": "text/plain", "filename": "a.txt"}
        with open_uow(self.world.db) as uow:
            uow.append(
                stream_id=file_id,
                stream_type="core.File",
                scope=P1,
                expected_version=0,
                events=[NewEvent(event_type="File.Uploaded", payload=payload)],
                actor="user:u",
                source="test",
                correlation_id="c",
            )

    def link(self, one: str, other: str) -> None:
        """A raw ``Link.Added``: the command asks for access words, which Postgres enforces."""
        with open_uow(self.world.db) as uow:
            payload = {"from_ref": self.ids[one], "to_ref": self.ids[other]}
            uow.append(
                stream_id=new_ulid(),
                stream_type="core.Link",
                scope=P1,
                expected_version=0,
                events=[
                    NewEvent(
                        event_type="Link.Added",
                        payload=payload | {"relation": "references", "source": "manual"},
                    )
                ],
                actor="user:u",
                source="test",
                correlation_id="c",
            )

    def cards(self, viewer: cf.Viewer, **kw: Any) -> list[FeedItem]:
        """The cards of touches the viewer gets."""
        with cf.use_viewer(viewer):
            page = feed(self.world.db, item_type="card", **kw)
        return [i for i in page.items if "updated" in i.summary]

    def event(self, seq: int) -> datetime:
        found = self.world.scalar("SELECT recorded_at FROM events WHERE seq = :s", s=seq)
        return found if isinstance(found, datetime) else datetime.fromisoformat(found)

    def seqs(self, name: str) -> list[int]:
        rows = self.world.rows(
            "SELECT seq FROM events WHERE stream_id = :s AND event_type = :t ORDER BY seq",
            s=self.ids[name],
            t=TOUCHED,
        )
        return [r["seq"] for r in rows]


@pytest.fixture
def items(db: DbTarget) -> Items:
    world = CorrWorld(db)
    classes = {"a": "internal", "b": "internal", "sec": "restricted", "priv": "privileged"}
    ids = {
        name: world.forge_item(f"P123-COR-000{n}", subject=f"Item {name}", confidentiality=cls)
        for n, (name, cls) in enumerate(classes.items(), 1)
    }
    world.forge_item_event(
        ids["priv"],
        "Correspondence.ClearanceGranted",
        {"account": "user:amy", "granted_on": "2026-10-19", "reason": "counsel"},
    )
    return Items(world, ids)


def test_each_reader_gets_the_count_ids_and_labels_of_what_they_may_read(items: Items) -> None:
    items.touch("a", "a", "b", "sec", "priv")
    numbers = {"a": "0001", "b": "0002", "sec": "0003", "priv": "0004"}
    for viewer, may in MAY:
        (card,) = items.cards(viewer)
        order = [name for name in ("a", "b", "sec", "priv") if name in may]
        assert card.record_ids == tuple(items.ids[n] for n in order), viewer.actor
        assert card.event_count == len(may), viewer.actor  # distinct records, not events
        assert card.summary == f"u updated {len(may)} records", viewer.actor
        with cf.use_viewer(viewer):
            labels = feed(items.world.db, item_type="card").labels
        hidden = set(items.ids) - may
        assert all(items.ids[n] not in labels for n in hidden), viewer.actor
        assert all(labels[items.ids[n]] == f"P123-COR-{numbers[n]}" for n in may), viewer.actor


def test_one_record_touched_twice_is_one_record(items: Items) -> None:
    items.touch("a", "a")
    (card,) = items.cards(BOB)
    assert (card.event_count, card.summary) == (1, "u updated a record")
    assert card.record_ids == (items.ids["a"],)


def test_a_card_of_hidden_events_only_is_absent(items: Items) -> None:
    items.touch("sec", "priv")
    assert items.cards(BOB) == [] and items.cards(AGENT) == []
    assert len(items.cards(CTL)) == 1 and len(items.cards(AMY)) == 1


def test_the_shown_time_and_seq_are_those_of_the_latest_readable_event(items: Items) -> None:
    items.touch("a", "b", "sec")  # a hidden event extends the card
    (first, second), (hidden,) = (items.seqs("a") + items.seqs("b")), items.seqs("sec")
    (card,) = items.cards(BOB)
    assert (card.seq, card.at) == (second, items.event(second))
    assert card.seq < hidden and first < card.seq
    (all_of_it,) = items.cards(CTL)
    assert (all_of_it.seq, all_of_it.at) == (hidden, items.event(hidden))


def test_a_link_event_is_hidden_when_either_end_is(items: Items) -> None:
    ids = items.ids
    items.link("a", "b")
    items.link("sec", "a")
    items.link("b", "sec")

    def links(viewer: cf.Viewer) -> FeedItem:
        with cf.use_viewer(viewer):
            page = feed(items.world.db, item_type="card")
        (card,) = [i for i in page.items if "link" in i.summary]
        return card

    assert (links(BOB).summary, links(BOB).event_count) == ("u added a link", 1)
    assert set(links(BOB).record_ids) == {ids["a"], ids["b"]}
    assert (links(CTL).summary, links(CTL).event_count) == ("u added 3 links", 3)
    assert set(links(CTL).record_ids) == {ids["a"], ids["b"], ids["sec"]}


def test_the_record_filter_matches_readable_events_only(items: Items) -> None:
    items.touch("a", "sec")
    assert items.cards(BOB, record_id=items.ids["sec"]) == []
    assert items.cards(BOB, record_id=items.ids["sec"], include_linked=True) == []
    assert [c.record_ids for c in items.cards(BOB, record_id=items.ids["a"])] == [(items.ids["a"],)]
    assert len(items.cards(CTL, record_id=items.ids["sec"])) == 1
    # a link with a hidden end is no event about the readable end either
    items.link("sec", "b")
    with cf.use_viewer(BOB):
        about_b = feed(items.world.db, item_type="card", record_id=items.ids["b"])
    assert not [i for i in about_b.items if "link" in i.summary]
    # the link exists now and b has a readable card: a hidden record still has no neighbours
    items.touch("b")
    assert [c.record_ids for c in items.cards(BOB, record_id=items.ids["b"])] == [(items.ids["b"],)]
    assert items.cards(BOB, record_id=items.ids["sec"], include_linked=True) == []


def test_two_files_on_one_record_count_two(items: Items) -> None:
    items.file("a")
    items.file("a")
    with cf.use_viewer(BOB):
        page = feed(items.world.db, item_type="card")
    (card,) = [i for i in page.items if "file" in i.summary]
    assert (card.event_count, card.record_ids) == (2, (items.ids["a"],))


def test_pages_follow_the_stored_seq_and_lose_nothing(items: Items) -> None:
    items.touch("a", "sec")
    post(items.world.db, "between")  # closes the card
    items.touch("sec")  # a card bob never gets
    post(items.world.db, "again")
    items.touch("b", "sec")
    with cf.use_viewer(BOB):
        everything = ids(feed(items.world.db, limit=100))
        walked: list[str] = []
        before: int | None = None
        while True:
            page = feed(items.world.db, limit=1, before_seq=before)
            walked += ids(page)
            before = page.next_before
            if before is None:
                break
            stored = items.world.scalar(
                "SELECT seq FROM cur_feed_items WHERE item_id = :i", i=page.items[-1].id
            )
            assert before == stored
    assert walked == everything and len(set(walked)) == len(walked)


def test_a_post_about_a_hidden_record_keeps_its_rule(items: Items) -> None:
    with cf.system_view():
        post(items.world.db, "both #P123-COR-0001 #P123-COR-0003")
    with cf.use_viewer(BOB):
        assert feed(items.world.db, item_type="post").items == []
    with cf.use_viewer(CTL):
        assert len(feed(items.world.db, item_type="post").items) == 1


def first_id(items: Items, name: str) -> str:
    """The card id made from the first touch of the item."""
    found = items.world.scalar("SELECT event_id FROM events WHERE seq = :s", s=items.seqs(name)[0])
    return f"card:{found}"


def test_a_card_id_never_holds_a_hidden_events_id(items: Items) -> None:
    items.touch("sec", "a")
    (bobs,) = items.cards(BOB)
    assert bobs.id == first_id(items, "a")
    (all_of_it,) = items.cards(CTL)
    assert all_of_it.id == first_id(items, "sec")
    items.touch("b")  # an extended card keeps the reader's id
    assert [c.id for c in items.cards(BOB)] == [bobs.id]


# --- a card names no hidden post --------------------------------------------------------------

BOTH = "see #P123-COR-0001 and #P123-COR-0003"  # a (open) and sec (restricted)


def suggested_from_post(items: Items, body: str) -> tuple[str, str]:
    """A post and its suggested link to item a: ``(post_id, link_id)``."""
    with cf.system_view():
        post_id = post(items.world.db, body)
    link_id = items.world.scalar(
        "SELECT link_id FROM cur_links WHERE from_id = :p AND to_id = :a",
        p=post_id,
        a=items.ids["a"],
    )
    return post_id, link_id


def act_on_link(items: Items, act: str, link_id: str) -> None:
    base: dict[str, Any] = {"actor": "user:mlee", "source": "t", "scope": P1, "link_id": link_id}
    with cf.system_view(), open_uow(items.world.db) as uow:
        if act == "accept":
            handle_accept_link(uow, AcceptLink(**base))
        elif act == "decline":
            handle_decline_link(uow, DeclineLink(**base))
        else:
            handle_retract_link(uow, RetractLink(**base, reason="x"))


def link_cards(items: Items, viewer: cf.Viewer, **kw: Any) -> tuple[list[FeedItem], dict[str, str]]:
    with cf.use_viewer(viewer):
        page = feed(items.world.db, item_type="card", **kw)
    return [i for i in page.items if "link" in i.summary], page.labels


def assert_names_no_post(items: Items, post_id: str, viewer: cf.Viewer) -> None:
    for kw in ({}, {"record_id": items.ids["a"]}):
        cards, labels = link_cards(items, viewer, **kw)
        assert all(post_id not in c.record_ids for c in cards), (viewer.actor, cards)
        assert post_id not in labels


@pytest.mark.parametrize("act", ["accept", "decline", "retract"])
def test_a_link_from_a_hidden_post_is_a_hidden_event(items: Items, act: str) -> None:
    post_id, link_id = suggested_from_post(items, BOTH)
    act_on_link(items, act, link_id)
    assert link_cards(items, BOB)[0] == []
    assert link_cards(items, BOB, record_id=items.ids["a"])[0] == []
    assert_names_no_post(items, post_id, BOB)
    (cleared,) = link_cards(items, CTL)[0]  # a suggestion itself makes no card
    assert cleared.record_ids == (items.ids["a"],)
    assert_names_no_post(items, post_id, CTL)  # a post is no record of a card


def test_a_direct_link_from_a_hidden_post_is_a_hidden_event(items: Items) -> None:
    with cf.system_view():
        post_id = post(items.world.db, "only #P123-COR-0003")
    items.ids["post"] = post_id
    items.link("post", "a")
    assert link_cards(items, BOB)[0] == []
    assert_names_no_post(items, post_id, BOB)
    (card,) = [c for c in link_cards(items, CTL)[0] if "added" in c.summary]
    assert card.record_ids == (items.ids["a"],)


def test_a_link_from_a_visible_post_names_the_record_alone(items: Items) -> None:
    post_id, link_id = suggested_from_post(items, "see #P123-COR-0001")
    act_on_link(items, "accept", link_id)
    cards, labels = link_cards(items, BOB)
    assert [(c.record_ids, c.event_count) for c in cards] == [((items.ids["a"],), 1)]
    assert post_id not in labels


# --- the readable events are computed once ------------------------------------------------------


@contextmanager
def statements() -> Iterator[list[str]]:
    seen: list[str] = []

    def note(conn: Any, cursor: Any, statement: str, *rest: Any) -> None:
        seen.append(statement)

    event.listen(Engine, "before_cursor_execute", note)
    try:
        yield seen
    finally:
        event.remove(Engine, "before_cursor_execute", note)


def test_the_hidden_events_are_materialized_in_every_feed_statement(items: Items) -> None:
    items.touch("a", "sec")
    with statements() as seen:
        items.cards(BOB, record_id=items.ids["a"])
    for name in ("_cf_ev", "_tl_ev"):
        # inlined, SQLite runs the join once per tag row: quadratic in the events of a card
        with_it = [s for s in seen if f"{name} AS " in s]
        assert with_it, name
        assert all(s.count(f"{name} AS ") == s.count(f"{name} AS MATERIALIZED (") for s in with_it)
    assert sum(s.count("_tl_ev AS MATERIALIZED (") for s in seen) == 2  # the filter and the count


def test_a_card_of_5000_events_counts_in_full_and_names_twenty(items: Items) -> None:
    # an event type no projector folds: the 5000 streams are no rows of any table
    kind, change = "ScopeItem.Revised", {"changes": {}, "feed_policy": "none"}
    # only a record is listed, so twenty more records share the card
    more = [items.world.forge_item(f"P123-COR-01{n:02d}", subject=f"More {n}") for n in range(20)]
    items.world.forge_item_event(items.ids["a"], kind, change)
    with open_uow(items.world.db) as uow:
        for _ in range(5000):
            uow.append(
                stream_id=new_ulid(),
                stream_type="correspondence.Correspondence",
                scope=P1,
                expected_version=0,
                events=[NewEvent(event_type=kind, payload=change)],
                actor="user:u",
                source="test",
                correlation_id="c",
            )
    items.world.forge_item_event(items.ids["sec"], kind, change)
    for record_id in more:
        items.world.forge_item_event(record_id, kind, change)
    for viewer, count in ((BOB, 5021), (CTL, 5022)):
        started = time.monotonic()
        with cf.use_viewer(viewer):
            page = feed(items.world.db, item_type="card")
            about = feed(items.world.db, item_type="card", record_id=items.ids["a"])
        assert time.monotonic() - started < 20  # generous: only a gross regression
        assert about.items
        (card,) = [i for i in page.items if "revised" in i.summary]
        assert card.event_count == count and card.summary == f"u revised {count} scope items"
        assert len(card.record_ids) == 20 and card.record_ids[0] == items.ids["a"]
