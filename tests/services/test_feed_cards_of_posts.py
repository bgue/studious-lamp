# ruff: noqa: F811 - the imported fixture `db` is every test's argument
"""Cards of links that start at posts: hidden, edited and linked to each other (P2-READY S2)."""

from __future__ import annotations

from test_edited_posts import edit, say
from test_hidden_post_links import (
    BLIND,
    CLEARED,
    SCOPE,
    db,  # the fixture
    item,
    open_record,
    raw_link,
    reading,
)
from tl_adapters.db import DbTarget, open_uow
from tl_core.feed.types import FeedItem
from tl_core.services.feed_queries import list_feed
from tl_core.util import new_ulid

__all__ = ["db"]  # the fixture, imported for pytest


def link(db: DbTarget, *ends: tuple[str, str]) -> None:
    """Links added in one go, so that their events fold into one card."""
    for from_id, to_id in ends:
        with open_uow(db) as uow:
            raw_link(uow, new_ulid(), from_id, to_id)


def link_card(db: DbTarget, name: str) -> FeedItem:
    with reading(db, name), open_uow(db, readonly=True) as uow:
        cards = [i for i in list_feed(uow, SCOPE, limit=50).items if "link" in i.summary]
    assert len(cards) == 1, name
    return cards[0]


def test_links_between_posts_alone_are_counted_per_reader(db: DbTarget) -> None:
    _, key = item(db, "restricted")
    one, two, secret = say(db, "one"), say(db, "two"), say(db, f"#{key}")
    link(db, (one, two), (one, secret))
    full = link_card(db, "ctl")
    assert full.event_count == 2 and full.record_ids == ()
    for name in BLIND:
        seen = link_card(db, name)
        assert seen.event_count == 1 and seen.record_ids == (), name
        assert seen.seq < full.seq and "2" not in seen.summary


def test_a_link_of_an_edited_post_counts_by_what_the_post_tags_today(db: DbTarget) -> None:
    (shown, shown_key), (hidden, hidden_key) = open_record(db, 1), item(db, "restricted")
    edited, still = say(db, f"#{hidden_key}"), say(db, f"#{hidden_key}")
    edit(db, edited, f"#{shown_key}")
    link(db, (edited, shown), (still, shown), (edited, hidden))
    for name in CLEARED:
        assert link_card(db, name).event_count == 3
        assert set(link_card(db, name).record_ids) == {shown, hidden}
    for name in BLIND:
        seen = link_card(db, name)
        assert (seen.event_count, seen.record_ids) == (1, (shown,)), name
