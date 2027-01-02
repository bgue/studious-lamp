"""Read queries over the feed projection (brief 21.3): the feed lists and the result types.

Plain dataclasses only: clients (CLI, TUI, API) never write SQL. Every function reads in the
caller's transaction (usually a read-only unit of work).
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import String, bindparam, text
from sqlalchemy.engine import Connection
from sqlalchemy.sql.elements import BindParameter

from tl_core import confidentiality
from tl_core.feed.cards import POLICY_EVENT_TYPES, card_id_for, render_card_summary
from tl_core.feed.types import FeedItem, ParsedTag, TagKind
from tl_core.projection.feed import NAMED_TAG
from tl_core.services.errors import PostNotFoundError
from tl_core.unlisted import not_unlisted
from tl_core.uow import UnitOfWork

CARD_SUBJECTS_SHOWN = 20  # record ids a card item lists, in the order the events touched them


@dataclass(frozen=True)
class FeedSuggestion:
    """A pending suggestion beside a post: ``#hold`` on a post that references a record offers a
    constraint (brief 21.2). It is derived from the post's tags, never stored, and accepting it is
    not built in Phase 0 (the review queue arrives with the MCP workstream)."""

    item_id: str  # the post
    kind: Literal["constraint"]
    record_id: str
    record_key: str | None
    prompt: str  # "Create a constraint on P123-REC-0042?"


@dataclass(frozen=True)
class FeedPage:
    """One page of a feed, newest first.

    ``labels`` maps every record id the items mention (``FeedItem.record_ids``) to the record's key,
    else its title, so a client can show ``jsmith created 3 records (P1-REC-0001 ...)``.
    ``suggestions`` maps a post id to its suggestions (filled by ``feed_suggestions``, not by
    ``list_feed``). ``next_before`` is the ``before_seq`` for the next page, or None at the end.
    """

    items: list[FeedItem]
    labels: dict[str, str] = field(default_factory=dict[str, str])
    suggestions: dict[str, list[FeedSuggestion]] = field(
        default_factory=dict[str, list[FeedSuggestion]]
    )
    next_before: int | None = None


@dataclass(frozen=True)
class Completion:
    """A candidate for the composer after ``#`` or ``@``. ``text`` has no sigil."""

    text: str
    kind: TagKind
    detail: str  # the record title, "signal tag", "used 3 times", "person", "agent"


# Columns read for one feed row; every feed query selects exactly these, in this order.
_FEED_COLUMNS = (
    "SELECT i.item_id, i.item_type, i.scope, i.actor, i.occurred_at, i.seq, i.summary, "
    "i.importance, i.event_type, i.event_count, i.retracted, i.reactions_json, i.first_seq "
    "FROM cur_feed_items i"
)
# The records one link away: both directions, live link statuses only (suggested and retracted
# links do not count). A link with a post at one end drops out of the join.
_LINKED_IDS_SQL = text(
    "SELECT DISTINCT c.id FROM cur_links l JOIN cur_core_record c "
    "ON c.id = CASE WHEN l.from_id = :id THEN l.to_id ELSE l.from_id END "
    "WHERE (l.from_id = :id OR l.to_id = :id) AND l.status IN ('active', 'stale', 'broken')"
)
_TAGGED_SQL = text("SELECT record_id FROM cur_feed_tags WHERE item_id = :id AND kind = 'record'")
_TAGS_SQL = text(
    "SELECT item_id, kind, tag_text, namespace, record_id, start_pos, end_pos, seq "
    "FROM cur_feed_tags WHERE item_id IN :ids ORDER BY item_id, start_pos, seq, tag_row_id"
).bindparams(bindparam("ids", expanding=True))
# Per card, over its events the viewer may read (``{ctes}`` and ``{readable}`` leave the others
# out): how many records and events, the latest event, and the first records the events touched.
# The counting is the database's: an import puts thousands of events on one card. Only a record is
# listed: a post at one end of a link and an id of a payload that names a file or an event are
# counted in their event, and a card without a listed record still gives a row. ``records`` leaves
# out the ids only the payload or the stream of a scanned event gave (``NAMED_TAG``), so the words
# of a card count what they counted before those were tagged.
_CARD_SQL = (
    "WITH {ctes}_tl_ok AS (SELECT t.item_id, t.record_id, t.seq, t.start_pos, t.end_pos "
    "FROM cur_feed_tags t {readable}t.kind = 'record' AND t.item_id IN :ids), "
    "_tl_item AS (SELECT item_id, "
    "COUNT(DISTINCT CASE WHEN start_pos < :named THEN record_id END) AS records, "
    "COUNT(DISTINCT seq) AS events, MIN(seq) AS earliest, MAX(seq) AS latest, "
    "MAX(start_pos) AS scanned FROM _tl_ok GROUP BY item_id), "
    "_tl_record AS (SELECT item_id, record_id, ROW_NUMBER() OVER (PARTITION BY item_id "
    "ORDER BY MIN(seq), MIN(end_pos), record_id) AS n FROM _tl_ok WHERE EXISTS (SELECT 1 FROM "
    "cur_core_record c WHERE c.id = _tl_ok.record_id AND {listed}) "
    "GROUP BY item_id, record_id) "
    "SELECT i.item_id, r.record_id, i.records, i.events, i.earliest, i.latest, i.scanned "
    "FROM _tl_item i LEFT JOIN _tl_record r ON r.item_id = i.item_id AND r.n <= :shown "
    "ORDER BY i.item_id, r.n"
)
_EVENTS_SQL = text("SELECT seq, event_id, recorded_at FROM events WHERE seq IN :seqs").bindparams(
    bindparam("seqs", expanding=True)
)
#: Card event types counted by event; every other card counts distinct records.
_COUNTED_BY_EVENT = ("Link.", "File.")
_LABELS_SQL = text("SELECT id, key, title FROM cur_core_record WHERE id IN :ids").bindparams(
    bindparam("ids", expanding=True)
)
_POST_SQL = _FEED_COLUMNS + " WHERE i.item_id = :id AND i.item_type = 'post' AND i.scope = :scope"


def _unique(values: Iterable[str | None]) -> tuple[str, ...]:
    """The non-null values without repeats, in first-seen order."""
    seen: dict[str, None] = {}
    for value in values:
        if value is not None:
            seen.setdefault(value, None)
    return tuple(seen)


def _about_ids(conn: Connection, record_id: str, include_linked: bool) -> list[str]:
    """The record itself, plus with ``include_linked`` the records one link away from it.

    For a record, or a feed item about a record, that the viewer may not read the answer is empty,
    so it reads like an unknown id (ADR-0016)."""
    tagged = conn.execute(_TAGGED_SQL, {"id": record_id}).scalars().all()
    if confidentiality.hidden_among(conn, [record_id, *tagged]):
        return []
    found = [record_id]
    if include_linked:
        rows = conn.execute(_LINKED_IDS_SQL, {"id": record_id}).all()
        found.extend(row.id for row in rows)
    return list(dict.fromkeys(found))


def _about_clause() -> tuple[str, dict[str, Any]]:
    """Items with a record tag of ``:record_ids`` on an event the viewer may read."""
    events, params = confidentiality.hidden_item_events()
    if events is None:
        clause = (
            "i.item_id IN (SELECT t.item_id FROM cur_feed_tags t "
            "WHERE t.kind = 'record' AND t.record_id IN :record_ids)"
        )
        return clause, {}
    clause = (
        f"i.item_id IN (WITH _tl_ev AS MATERIALIZED ({events}) "
        "SELECT t.item_id FROM cur_feed_tags t "
        "LEFT JOIN _tl_ev e ON e.item_id = t.item_id AND e.seq = t.seq "
        "WHERE t.kind = 'record' AND t.record_id IN :record_ids AND e.item_id IS NULL)"
    )
    return clause, params


def _moment(value: Any) -> datetime:
    at = value if isinstance(value, datetime) else datetime.fromisoformat(value)
    return at.astimezone(UTC) if at.tzinfo is not None else at.replace(tzinfo=UTC)


@dataclass
class _Readable:
    """What of one card's record events the viewer may read."""

    records: int
    events: int
    earliest: int  # seq
    latest: int  # seq
    scanned: bool  # an event of a scanned stream is among them
    record_ids: list[str] = field(default_factory=list[str])  # at most CARD_SUBJECTS_SHOWN


def _readable_cards(conn: Connection, card_ids: Sequence[str]) -> dict[str, _Readable]:
    """Per card with record tags; a card without them is absent."""
    if not card_ids:
        return {}
    events, params = confidentiality.hidden_item_events()
    ctes, readable = "", "WHERE "
    if events is not None:
        ctes = f"_tl_ev AS MATERIALIZED ({events} AND h.item_id IN :ids), "
        readable = (
            "LEFT JOIN _tl_ev e ON e.item_id = t.item_id AND e.seq = t.seq "
            "WHERE e.item_id IS NULL AND "
        )
    listed, unlisted = not_unlisted("c.type")
    sql = _CARD_SQL.replace("{ctes}", ctes).replace("{readable}", readable)
    sql = sql.replace("{listed}", listed)
    statement = text(sql).bindparams(bindparam("ids", expanding=True))
    values = {**params, **unlisted, "ids": list(card_ids), "shown": CARD_SUBJECTS_SHOWN}
    values["named"] = NAMED_TAG
    found: dict[str, _Readable] = {}
    for row in conn.execute(statement, values):
        if row.item_id not in found:
            found[row.item_id] = _Readable(
                row.records, row.events, row.earliest, row.latest, row.scanned > 0
            )
        if row.record_id is not None:
            found[row.item_id].record_ids.append(row.record_id)
    return found


def _feed_item(row: Any, tag_rows: Sequence[Any]) -> FeedItem:
    """One feed item from a ``cur_feed_items`` row and, for a post, its ``cur_feed_tags`` rows
    (in order)."""
    is_post = row.item_type == "post"
    record_ids = _unique(t.record_id for t in tag_rows if t.kind == "record")
    tags = (
        tuple(
            ParsedTag(
                text=t.tag_text,
                kind=t.kind,
                start=t.start_pos,
                end=t.end_pos,
                namespace=t.namespace,
                record_id=t.record_id,
            )
            for t in tag_rows
        )
        if is_post
        else ()
    )
    retracted = bool(row.retracted)
    reactions = {
        name: len(actors) for name, actors in json.loads(row.reactions_json).items() if actors
    }
    return FeedItem(
        id=row.item_id,
        item_type=row.item_type,
        scope=row.scope,
        actor=row.actor,
        at=_moment(row.occurred_at),
        seq=row.seq,
        summary="[retracted]" if retracted else row.summary,
        importance=row.importance,
        record_ids=record_ids,
        tags=tags,
        event_count=row.event_count,
        retracted=retracted,
        reactions=reactions,
    )


def _as_read(item: FeedItem, row: Any, card: _Readable, events: dict[int, Any]) -> FeedItem:
    """A card with record tags as this viewer reads it: identified, counted, named, dated and
    worded from the events they may read. A domain's card (its own line, one event) keeps that
    line. ``events`` holds the ledger rows the stored values do not answer for."""
    latest = events.get(card.latest) if card.latest < row.seq else None
    # the stored id holds the first event's id: when that event is not readable, name the first
    # one that is
    first = events.get(card.earliest) if card.earliest > row.first_seq else None
    item = replace(
        item,
        id=item.id if first is None else card_id_for(first.event_id),
        record_ids=tuple(card.record_ids),
        seq=min(card.latest, item.seq),
        at=item.at if latest is None else _moment(latest.recorded_at),
    )
    if row.event_type in POLICY_EVENT_TYPES and row.event_count == 1:
        return item
    by_event = row.event_type.startswith(_COUNTED_BY_EVENT) or not card.records
    words = card.events if by_event else card.records
    return replace(
        item,
        # a card with an event of a scanned stream counts what ``/events`` gives this reader
        event_count=card.events if card.scanned else words,
        summary=render_card_summary(row.actor, row.event_type, words),
    )


def _feed_items(conn: Connection, rows: Sequence[Any]) -> list[FeedItem]:
    """Build the items of ``rows``: the tags of all posts in one query, the cards counted in one."""
    if not rows:
        return []
    by_item: dict[str, list[Any]] = {}
    post_ids = [row.item_id for row in rows if row.item_type == "post"]
    if post_ids:
        for tag_row in conn.execute(_TAGS_SQL, {"ids": post_ids}).all():
            by_item.setdefault(tag_row.item_id, []).append(tag_row)
    cards = _readable_cards(conn, [row.item_id for row in rows if row.item_type == "card"])
    wanted: set[int] = set()  # events whose time or id a card takes
    for row in rows:
        card = cards.get(row.item_id)
        if card is None:
            continue
        if card.latest < row.seq:
            wanted.add(card.latest)
        if card.earliest > row.first_seq:
            wanted.add(card.earliest)
    events: dict[int, Any] = {}
    if wanted:
        events = {e.seq: e for e in conn.execute(_EVENTS_SQL, {"seqs": sorted(wanted)})}
    items: list[FeedItem] = []
    for row in rows:
        item = _feed_item(row, by_item.get(row.item_id, []))
        card = cards.get(row.item_id)
        items.append(item if card is None else _as_read(item, row, card, events))
    return items


def _labels(conn: Connection, record_ids: Sequence[str]) -> dict[str, str]:
    """Each record id's key, else its title."""
    if not record_ids:
        return {}
    rows = conn.execute(_LABELS_SQL, {"ids": list(record_ids)}).all()
    return {row.id: row.key or row.title for row in rows}


def list_feed(
    uow: UnitOfWork,
    scope: str,
    *,
    record_id: str | None = None,
    include_linked: bool = False,
    tag: str | None = None,
    item_type: Literal["post", "card"] | None = None,
    limit: int = 50,
    before_seq: int | None = None,
) -> FeedPage:
    """Feed items of ``scope``, newest first (``occurred_at`` then ``seq``, both descending).

    Filters (all optional, combined with AND):

    * ``item_type``: only posts or only cards.
    * ``record_id``: items about that record (a post that tags it, a card whose events touched it).
      With ``include_linked``, also items about records one link away: links in status active,
      stale or broken, either direction, to a record (suggested and retracted links do not count).
    * ``tag``: a hashtag (``hold``, ``#hold``, ``area:A12``; case-insensitive; matches signal, code
      and topic tags, never mentions) or, with a leading ``@``, a mention (``@party:fab-a``).
    * ``before_seq``: only items with a smaller ``seq`` (the previous page's ``next_before``).

    A card is shown as this viewer reads it: ``id``, ``event_count``, ``record_ids``,
    ``summary``, ``at`` and ``seq`` come from the events whose records they may read. The order,
    the cut and ``next_before`` follow the stored values.

    Retracted posts are listed as tombstones (``retracted`` true, summary ``[retracted]``), except
    in a ``tag`` feed (their non-record tags are gone). ``labels`` maps each record id of the items
    to its key, else its title. ``suggestions`` stays empty (see ``feed_suggestions``).
    ``next_before`` is the last item's ``seq`` when more items follow, else None.
    """
    conn = uow.conn()
    clauses = ["i.scope = :scope"]
    params: dict[str, Any] = {"scope": scope, "limit": limit + 1}
    visible, visible_params = confidentiality.not_hidden_item("i.item_id")
    clauses.append(visible)  # a card or post about a record the viewer may not read is hidden
    params.update(visible_params)
    bindings: list[BindParameter[Any]] = []
    if item_type is not None:
        clauses.append("i.item_type = :item_type")
        params["item_type"] = item_type
    if before_seq is not None:
        clauses.append("i.seq < :before_seq")
        params["before_seq"] = before_seq
    if record_id is not None:
        params["record_ids"] = _about_ids(conn, record_id, include_linked)
        bindings.append(bindparam("record_ids", expanding=True, type_=String))  # may be empty
        about_clause, about_params = _about_clause()
        clauses.append(about_clause)
        params.update(about_params)
    if tag is not None:
        # A mention is looked up as "@..."; any other tag matches signal, code and topic tags.
        key = tag[1:] if tag[:1] in ("#", "@") else tag
        params["tag_key"] = key.lower()
        kinds = (
            "t.kind = 'mention'" if tag.startswith("@") else "t.kind IN ('signal', 'code', 'topic')"
        )
        clauses.append(
            "i.item_id IN (SELECT t.item_id FROM cur_feed_tags t "
            f"WHERE t.tag_key = :tag_key AND {kinds})"
        )
    sql = f"{_FEED_COLUMNS} WHERE {' AND '.join(clauses)} ORDER BY i.occurred_at DESC, i.seq DESC"
    sql += " LIMIT :limit"
    rows = conn.execute(text(sql).bindparams(*bindings), params).all()
    more = len(rows) > limit
    items = _feed_items(conn, rows[:limit] if more else rows)
    about = list(dict.fromkeys(rid for item in items for rid in item.record_ids))
    return FeedPage(
        items=items,
        labels=_labels(conn, about),
        # the stored seq: the list is ordered and cut by stored values
        next_before=rows[limit - 1].seq if more and items else None,
    )


def get_post(uow: UnitOfWork, scope: str, post_id: str) -> FeedItem:
    """One post as a ``FeedItem`` (with its tags and reaction counts).

    Raises ``PostNotFoundError`` when no post has this id in ``scope``.
    """
    conn = uow.conn()
    visible, visible_params = confidentiality.not_hidden_item("i.item_id")
    rows = conn.execute(
        text(f"{_POST_SQL} AND {visible}"), {"id": post_id, "scope": scope, **visible_params}
    ).all()
    if not rows:
        raise PostNotFoundError(f"no post {post_id!r} in scope {scope!r}")
    return _feed_items(conn, rows)[0]
