"""FeedProjector: posts, event cards and tags into ``cur_feed_items`` and ``cur_feed_tags``.

Brief 21.1, FANOUT decision D1. Two jobs, both deterministic (rows depend only on the event and on
rows this projector already wrote; no clock, no outside reads):

* ``Feed.Posted|Edited|Retracted|Reacted`` maintain one row per post. A retracted post keeps its
  row as a tombstone: the body is dropped and so are its non-record tags, so it leaves hashtag
  feeds but stays in the feed of the records it referenced.
* Every other event (the projector sets ``handles_all``) goes through the card rules in
  ``tl_core.feed.cards``. They decide, per scope, whether the event extends the open card, starts
  a new one, closes it, or is ignored. A card's subject records are rows of ``cur_feed_tags``,
  one per (card, record, event).

A scope has at most one open card, and it is the scope's newest card: the projector closes a card
before it opens the next, and runs under the ledger's single-writer lock. The table has no unique
key on ``open_scope`` (decision D-S65 of P0-I8 workstream D): on Postgres it made a rebuild, which
is one transaction, quadratic in the number of cards. The property test in
``tests/property/test_feed_projection.py`` pins the rule. Databases created before D-S65 keep the
old unique index until it is dropped (a migration).

It must see every event, in ``seq`` order, for its cards to equal those of a rebuild; ``rebuild``
replays the whole ledger, so they do. Beside its own tables it reads only which records a file,
link, enrichment value or action invocation belongs to, which never changes once written, so
rebuilding it alone is safe. The card of an event of a scanned stream names what the event's own
payload names (``_card_tags``), so the class filter hides the event on the card as ``/events`` does.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any

from sqlalchemy import Connection, text
from tl_schema.ddl_loader import statements

from tl_core.confidentiality import SCANNED_STREAM_TYPES, named_record_ids
from tl_core.feed.cards import (
    OpenCard,
    card_id_for,
    disposition,
    policy_of,
    policy_text,
    render_card_summary,
    subjects_of,
    to_us,
)
from tl_core.feed.tags import effective_importance, tag_key, tags_from_payload
from tl_core.feed.types import (
    FEED_EDITED,
    FEED_POSTED,
    FEED_REACTED,
    FEED_RETRACTED,
    ParsedTag,
)
from tl_core.ledger import Event, iso_utc

_INSERT_ITEM_SQL = text(
    "INSERT INTO cur_feed_items (item_id, item_type, scope, actor, occurred_at, seq, summary, "
    "importance, base_importance, event_type, event_count, first_us, first_seq, open_scope, "
    "retracted, retract_reason, edit_count, reactions_json, version) VALUES (:item_id, "
    ":item_type, :scope, :actor, :occurred_at, :seq, :summary, :importance, :base_importance, "
    ":event_type, :event_count, :first_us, :first_seq, :open_scope, :retracted, "
    ":retract_reason, :edit_count, :reactions_json, :version)"
)
# Events whose payload may name no record: the row their stream id points at names it. Those rows'
# records are fixed when the row is made, by an earlier event, so a rebuild reads the same ones.
_STREAM_RECORDS_SQL: dict[str, Any] = {
    "File": text("SELECT record_id FROM cur_files WHERE file_id = :id"),
    "Enrichment": text("SELECT target_id FROM cur_enrichment_value WHERE value_id = :id"),
    "Action": text(
        "SELECT record_id FROM cur_action_invocation_target WHERE invocation_id = :id "
        "ORDER BY record_id"
    ),
    "Link": text("SELECT from_id, to_id FROM cur_links WHERE link_id = :id"),
}
#: ``start_pos`` of a card's record tag (a post's is a place in its body): a tag of an event the
#: class rules judge one by one, by what it names (``SCANNED_STREAM_TYPES``), is ``SCANNED`` when
#: the subject rules give the record and ``NAMED`` when only the stream or the payload does. Any
#: other card tag is 0. The reader counts and words the card by these (``services.feed_queries``).
SCANNED_TAG = 1
NAMED_TAG = 2
_INSERT_TAG_SQL = text(
    "INSERT INTO cur_feed_tags (tag_row_id, item_id, scope, kind, tag_text, tag_key, namespace, "
    "record_id, start_pos, end_pos, seq) VALUES (:tag_row_id, :item_id, :scope, :kind, "
    ":tag_text, :tag_key, :namespace, :record_id, :start_pos, :end_pos, :seq)"
)
# The open card of a scope is its newest card (a card opens only after the previous one closed), so
# the lookup reads the newest card by (scope, first_seq) and looks at its ``open_scope``. It does
# not search for ``open_scope = :scope``: on Postgres every closed card leaves a dead entry under
# that one key until its transaction ends, and a rebuild is one transaction, so a lookup and a
# unique check there grow with the number of cards (P0-I8 D13: 418 s of a 570 s rebuild).
# ``first_seq < :seq`` is always true for the cards that exist when the event is applied; it lets
# the index scan start at the event instead of walking the rows a rebuild's reset deleted in the
# same transaction (they stay in the index until it ends).
_OPEN_CARD_SQL = text(
    "SELECT item_id, actor, event_type, first_us, event_count, open_scope FROM cur_feed_items "
    "WHERE scope = :scope AND first_seq IS NOT NULL AND first_seq < :seq "
    "ORDER BY first_seq DESC LIMIT 1"
)
_CLOSE_CARD_SQL = text("UPDATE cur_feed_items SET open_scope = NULL WHERE item_id = :item_id")
_EXTEND_CARD_SQL = text(
    "UPDATE cur_feed_items SET event_count = :event_count, occurred_at = :occurred_at, "
    "seq = :seq, summary = :summary WHERE item_id = :item_id"
)
_POST_SQL = text(
    "SELECT base_importance, reactions_json, retracted FROM cur_feed_items "
    "WHERE item_id = :item_id AND item_type = 'post'"
)
_EDIT_SQL = text(
    "UPDATE cur_feed_items SET summary = :summary, importance = :importance, "
    "edit_count = edit_count + 1, version = :version WHERE item_id = :item_id"
)
_RETRACT_SQL = text(
    "UPDATE cur_feed_items SET summary = '', retracted = :retracted, "
    "retract_reason = :reason, version = :version WHERE item_id = :item_id"
)
_REACT_SQL = text(
    "UPDATE cur_feed_items SET reactions_json = :reactions_json, version = :version "
    "WHERE item_id = :item_id"
)
_DELETE_TAGS_SQL = text("DELETE FROM cur_feed_tags WHERE item_id = :item_id")
_DELETE_NON_RECORD_TAGS_SQL = text(
    "DELETE FROM cur_feed_tags WHERE item_id = :item_id AND kind <> 'record'"
)


def _tag_params(
    item_id: str,
    scope: str,
    *,
    kind: str,
    tag_text: str,
    key: str,
    namespace: str | None,
    record_id: str | None,
    start: int,
    end: int,
    seq: int,
    row: int | None = None,
) -> dict[str, Any]:
    return {
        "tag_row_id": f"{item_id}|{kind}|{key}|{start if row is None else row}",
        "item_id": item_id,
        "scope": scope,
        "kind": kind,
        "tag_text": tag_text,
        "tag_key": key,
        "namespace": namespace,
        "record_id": record_id,
        "start_pos": start,
        "end_pos": end,
        "seq": seq,
    }


def _post_tag_rows(item_id: str, event: Event, tags: Iterable[ParsedTag]) -> list[dict[str, Any]]:
    return [
        _tag_params(
            item_id,
            event.scope,
            kind=tag.kind,
            tag_text=tag.text,
            key=tag_key(tag),
            namespace=tag.namespace,
            record_id=tag.record_id,
            start=tag.start,
            end=tag.end,
            seq=event.seq,
        )
        for tag in tags
    ]


class FeedProjector:
    name = "feed"
    handles: frozenset[str] = frozenset()
    handles_all = True  # cards are made of every event type (see tl_core.feed.cards)

    def ddl(self, dialect: str) -> list[str]:
        if dialect == "sqlite" or dialect == "postgres":
            return statements("cur_feed_items", dialect) + statements("cur_feed_tags", dialect)
        raise ValueError(f"unsupported dialect: {dialect}")

    def reset(self, conn: Connection) -> None:
        conn.execute(text("DELETE FROM cur_feed_tags"))
        conn.execute(text("DELETE FROM cur_feed_items"))

    def apply(self, conn: Connection, event: Event) -> None:
        if event.event_type == FEED_POSTED:
            self._posted(conn, event)
        elif event.event_type == FEED_EDITED:
            self._edited(conn, event)
        elif event.event_type == FEED_RETRACTED:
            self._retracted(conn, event)
        elif event.event_type == FEED_REACTED:
            self._reacted(conn, event)
        self._cards(conn, event)

    # --- posts ------------------------------------------------------------------------------

    def _posted(self, conn: Connection, event: Event) -> None:
        payload = event.payload
        post_id: str = payload["post_id"]
        tags = tags_from_payload(payload.get("tags") or [])
        declared = payload.get("importance") or "normal"
        conn.execute(
            _INSERT_ITEM_SQL,
            {
                "item_id": post_id,
                "item_type": "post",
                "scope": event.scope,
                "actor": event.actor,
                "occurred_at": iso_utc(event.recorded_at),
                "seq": event.seq,
                "summary": payload["body"],
                "importance": effective_importance(declared, tags),
                "base_importance": declared,
                "event_type": None,
                "event_count": 1,
                "first_us": None,
                "first_seq": None,
                "open_scope": None,
                "retracted": False,
                "retract_reason": None,
                "edit_count": 0,
                "reactions_json": "{}",
                "version": event.stream_version,
            },
        )
        for row in _post_tag_rows(post_id, event, tags):
            conn.execute(_INSERT_TAG_SQL, row)

    def _post_row(self, conn: Connection, event: Event) -> Any:
        row = conn.execute(_POST_SQL, {"item_id": event.payload["post_id"]}).first()
        if row is None:
            raise LookupError(f"no cur_feed_items post for {event.payload['post_id']}")
        return row

    def _edited(self, conn: Connection, event: Event) -> None:
        payload = event.payload
        post_id: str = payload["post_id"]
        row = self._post_row(conn, event)
        tags = tags_from_payload(payload.get("tags") or [])
        conn.execute(
            _EDIT_SQL,
            {
                "item_id": post_id,
                "summary": payload["body"],
                "importance": effective_importance(row.base_importance, tags),
                "version": event.stream_version,
            },
        )
        conn.execute(_DELETE_TAGS_SQL, {"item_id": post_id})
        for tag_row in _post_tag_rows(post_id, event, tags):
            conn.execute(_INSERT_TAG_SQL, tag_row)

    def _retracted(self, conn: Connection, event: Event) -> None:
        post_id: str = event.payload["post_id"]
        self._post_row(conn, event)
        conn.execute(
            _RETRACT_SQL,
            {
                "item_id": post_id,
                "retracted": True,
                "reason": event.payload.get("reason"),
                "version": event.stream_version,
            },
        )
        conn.execute(_DELETE_NON_RECORD_TAGS_SQL, {"item_id": post_id})

    def _reacted(self, conn: Connection, event: Event) -> None:
        payload = event.payload
        row = self._post_row(conn, event)
        reactions: dict[str, list[str]] = json.loads(row.reactions_json)
        actors = set(reactions.get(payload["reaction"], []))
        if payload["on"]:
            actors.add(event.actor)
        else:
            actors.discard(event.actor)
        if actors:
            reactions[payload["reaction"]] = sorted(actors)
        else:
            reactions.pop(payload["reaction"], None)
        conn.execute(
            _REACT_SQL,
            {
                "item_id": payload["post_id"],
                "reactions_json": json.dumps(reactions, sort_keys=True, separators=(",", ":")),
                "version": event.stream_version,
            },
        )

    # --- cards ------------------------------------------------------------------------------

    @staticmethod
    def _subjects(conn: Connection, event: Event) -> list[str]:
        """The records the card of ``event`` is about: ``subjects_of``, and for a file, link,
        enrichment or action event whose payload names none, the records of the row its stream is
        (``File.Processed`` carries the file, ``Enrichment.Accepted`` the value, ``Action.Running``
        the invocation, ``Link.Retracted`` nothing), so that the card is hidden with them
        (ADR-0016; the P1-I6 security re-check, P2-READY S2)."""
        found = subjects_of(event)
        query = _STREAM_RECORDS_SQL.get(event.event_type.partition(".")[0])
        if found or query is None:
            return found
        rows = conn.execute(query, {"id": event.stream_id}).all()
        return list(dict.fromkeys(str(value) for row in rows for value in row if value))

    def _card_tags(self, conn: Connection, event: Event) -> list[tuple[str, int, int]]:
        """``(id, mark, place)`` per record tag ``event`` adds to its card, without repeats.

        The event of a scanned stream is hidden from a reader when any record it names is
        (``/events``), so its card names them all: the subjects, then the stream's own record, then
        every id of the payload (sorted; ids that are no record are left out when read). Only the
        event is read, so a rebuild of any projectors gives the same rows."""
        subjects = self._subjects(conn, event)
        if event.stream_type not in SCANNED_STREAM_TYPES:
            return [(record_id, 0, 0) for record_id in subjects]
        named = sorted(named_record_ids(event.stream_type, event.payload))
        ids = dict.fromkeys([*subjects, event.stream_id, *named])
        return [
            (record_id, SCANNED_TAG if record_id in subjects else NAMED_TAG, place)
            for place, record_id in enumerate(ids)
        ]

    def _cards(self, conn: Connection, event: Event) -> None:
        found = conn.execute(_OPEN_CARD_SQL, {"scope": event.scope, "seq": event.seq}).first()
        open_card = (
            OpenCard(
                found.item_id, found.actor, found.event_type, found.first_us, found.event_count
            )
            if found is not None and found.open_scope is not None
            else None
        )
        action = disposition(open_card, event)
        if action == "ignore":
            return
        if action == "close":
            if open_card is not None:
                conn.execute(_CLOSE_CARD_SQL, {"item_id": open_card.item_id})
            return
        if action == "extend" and open_card is not None:
            count = open_card.event_count + 1
            conn.execute(
                _EXTEND_CARD_SQL,
                {
                    "item_id": open_card.item_id,
                    "event_count": count,
                    "occurred_at": iso_utc(event.recorded_at),
                    "seq": event.seq,
                    "summary": render_card_summary(event.actor, event.event_type, count),
                },
            )
            card_id = open_card.item_id
        else:
            if open_card is not None:
                conn.execute(_CLOSE_CARD_SQL, {"item_id": open_card.item_id})
            card_id = card_id_for(event.event_id)
            by_policy = (
                policy_of(event) is not None
            )  # a domain's card: its own line, closed at once
            conn.execute(
                _INSERT_ITEM_SQL,
                {
                    "item_id": card_id,
                    "item_type": "card",
                    "scope": event.scope,
                    "actor": event.actor,
                    "occurred_at": iso_utc(event.recorded_at),
                    "seq": event.seq,
                    "summary": policy_text(event)
                    if by_policy
                    else render_card_summary(event.actor, event.event_type, 1),
                    "importance": "low",
                    "base_importance": "low",
                    "event_type": event.event_type,
                    "event_count": 1,
                    "first_us": to_us(event.recorded_at),
                    "first_seq": event.seq,
                    "open_scope": None if by_policy else event.scope,
                    "retracted": False,
                    "retract_reason": None,
                    "edit_count": 0,
                    "reactions_json": "{}",
                    "version": None,
                },
            )
        for record_id, mark, place in self._card_tags(conn, event):
            params = _tag_params(
                card_id,
                event.scope,
                kind="record",
                tag_text=record_id,
                key=record_id,
                namespace=None,
                record_id=record_id,
                start=mark,
                end=place,  # the order of the ids of one event
                seq=event.seq,
                row=event.seq,  # one row per card, record and event: readers count per event
            )
            conn.execute(_INSERT_TAG_SQL, params)
