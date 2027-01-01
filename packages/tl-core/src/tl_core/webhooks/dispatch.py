"""The dispatcher: fans committed outbox rows out to subscriptions as deliveries (brief 18.4).

``outbox_events`` holds one row per event. The dispatcher reads rows after its cursor in ``seq``
order, applies each active subscription's filter, builds the signed-body text once (payload mode,
confidentiality policy) and inserts one ``wh_delivery`` row per match. Everything for one pass
happens in one transaction, so a crash repeats the pass and the unique ``(subscription, dedupe
key)``
index makes the repeat harmless.

Which events a subscription receives: those committed inside one of its active windows (opened by
creation or an enable, closed by a disable; ``active_windows``); within its scope (a project
subscription sees its own project, a company subscription sees every scope); that pass
``WebhookFilter.matches_row`` and, if set, the ``record_selector`` evaluated against the subject
record's **current** state at dispatch time; that are before its ``expires_at``.

Postgres sequences can become visible out of order (L-P0-I4-A2). Workstream A serialises appends so
commit order equals ``seq`` order; ``lag_window`` is a second line of defence: each pass also re-
reads
that many rows before the cursor, and the unique index drops the ones already dispatched.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, text

from tl_core import confidentiality
from tl_core.auth.projector import ACCOUNT_STREAM_TYPE
from tl_core.changefeed.filters import SHADOW_PROPOSAL_TYPE, is_shadow_proposal
from tl_core.integration.streams import INTEGRATION_INTERNAL_EVENT_TYPES
from tl_core.intent import payload_ref_ids, redacted_payload
from tl_core.query.api import QuerySpec, count_query, parse
from tl_core.query.ast import And, Compare
from tl_core.services.queries import get_record_by_id
from tl_core.threads.contract import THREAD_STREAM_TYPE, THREAD_WEBHOOK_EVENT_TYPES
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid
from tl_core.webhooks.base import Clock, UowFactory, iso_z, parse_iso, utc_now
from tl_core.webhooks.envelope import (
    ConfidentialityPolicy,
    OpenPolicy,
    build_envelope,
    effective_mode,
    to_body,
    without_omitted,
)
from tl_core.webhooks.filters import WebhookFilter
from tl_core.webhooks.rows import (
    OUTBOX_COLUMNS,
    OutboxRow,
    as_list,
    as_object,
    load_json,
)
from tl_core.webhooks.uris import UriConfig

log = logging.getLogger(__name__)

CURSOR_NAME = "outbox"
PAGE = 500

_SUBSCRIPTION_COLUMNS = (
    "subscription_id, scope, name, owner, target_url, filter_json, payload_mode, status, "
    "active_windows_json, expires_at, current_secret_id, version"
)
_INSERT_DELIVERY = text(
    "INSERT INTO wh_delivery (delivery_id, subscription_id, dedupe_key, seq, event_id, subject_id, "
    "origin, status, body, attempts, created_at, next_attempt_at, replay_of) VALUES "
    "(:delivery_id, :subscription_id, :dedupe_key, :seq, :event_id, :subject_id, :origin, "
    "'pending', :body, 0, :now, :now, :replay_of) ON CONFLICT DO NOTHING"
)
_EVENT_PAYLOAD = text("SELECT payload FROM events WHERE event_id = :event_id")
_DELIVERY_EXISTS = text(
    "SELECT 1 FROM wh_delivery "
    "WHERE subscription_id = :subscription_id AND dedupe_key = :dedupe_key"
)
_LINKS_SQL = text(
    "SELECT l.relation AS rel, l.to_id AS id, r.type AS type, r.key AS key FROM cur_links l "
    "LEFT JOIN cur_core_record r ON r.id = l.to_id "
    "WHERE l.from_id = :id AND l.status = 'active' ORDER BY l.relation, l.to_id"
)


#: A draft's events are recorded but never delivered by webhook, to anyone (owner decision D44);
#: the set is defined in `confidentiality` (D45), the one place that says who reads them.
DRAFT_EVENT_TYPES = confidentiality.DRAFT_EVENT_TYPES


def never_delivered(row: OutboxRow) -> bool:
    """Events no webhook ever carries, by any path (dispatch or replay): account events
    (ADR-0009), the integration layer's internal events (ADR-0017) and a submission's draft
    events (D44)."""
    return (
        row.stream_type == ACCOUNT_STREAM_TYPE
        or row.event_type in INTEGRATION_INTERNAL_EVENT_TYPES
        or (row.stream_type == confidentiality.DRAFT_TYPE and row.event_type in DRAFT_EVENT_TYPES)
    )


@dataclass(frozen=True)
class SubscriptionRow:
    """``cur_webhook_subscription`` as delivery uses it."""

    subscription_id: str
    scope: str
    name: str
    owner: str
    target_url: str
    filter: WebhookFilter
    payload_mode: str
    status: str
    windows: tuple[tuple[int, int | None], ...]
    expires_at: datetime | None
    current_secret_id: str | None
    version: int

    @staticmethod
    def from_mapping(row: Mapping[Any, Any]) -> SubscriptionRow:
        return SubscriptionRow(
            subscription_id=row["subscription_id"],
            scope=row["scope"],
            name=row["name"],
            owner=row["owner"],
            target_url=row["target_url"],
            filter=WebhookFilter.from_dict(load_json(row["filter_json"])),
            payload_mode=row["payload_mode"],
            status=row["status"],
            windows=tuple(
                (int(w["from"]), None if w["until"] is None else int(w["until"]))
                for w in (
                    as_object(item) for item in as_list(load_json(row["active_windows_json"]))
                )
            ),
            expires_at=None if row["expires_at"] is None else parse_iso(str(row["expires_at"])),
            current_secret_id=row["current_secret_id"],
            version=int(row["version"]),
        )

    def receives(self, row: OutboxRow) -> bool:
        """Whether ``row`` falls inside this subscription's window, scope and expiry.

        Account events (ADR-0009) and the configuration and bookkeeping events of the integration
        layer (ADR-0017) are internal and never delivered, whatever the filter says. So are a
        form submission's draft events (D44): the author-only draft rule is judged at dispatch
        time, so a late or replayed dispatch would send them to every reader of the submission.
        Of a thread's events only a posted message and a dispatch are delivered (brief 21.5).
        """
        if never_delivered(row):
            return False
        if (
            row.stream_type == THREAD_STREAM_TYPE
            and row.event_type not in THREAD_WEBHOOK_EVENT_TYPES
        ):
            return False
        if not any(
            start < row.seq and (end is None or row.seq <= end) for start, end in self.windows
        ):
            return False
        if self.scope != "company" and self.scope != row.scope:
            return False
        return not (self.expires_at is not None and parse_iso(row.recorded_at) >= self.expires_at)


def _is_shadow(uow: UnitOfWork, row: OutboxRow) -> bool:
    found = (
        uow.conn()
        .execute(text("SELECT payload FROM events WHERE event_id = :id"), {"id": row.event_id})
        .first()
    )
    return found is None or is_shadow_proposal(row.event_type, load_json(found[0]))  # fail closed


def load_subscriptions(conn: Connection, ids: Sequence[str] | None = None) -> list[SubscriptionRow]:
    """Every subscription (or the named ones), oldest first."""
    sql = f"SELECT {_SUBSCRIPTION_COLUMNS} FROM cur_webhook_subscription"
    params: dict[str, Any] = {}
    if ids is not None:
        marks = ", ".join(f":i{n}" for n in range(len(ids)))
        sql += f" WHERE subscription_id IN ({marks})" if ids else " WHERE 1 = 0"
        params = {f"i{n}": value for n, value in enumerate(ids)}
    rows = conn.execute(text(sql + " ORDER BY created_at, subscription_id"), params).mappings()
    return [SubscriptionRow.from_mapping(row) for row in rows]


def record_matches(uow: UnitOfWork, row: OutboxRow, selector: str) -> bool:
    """Whether the subject record of ``row`` matches the query-language ``selector`` right now.

    A subject that is not a record in ``cur_core_record`` matches nothing. Voided records are
    included, so a ``Record.Voided`` event can still be selected.
    """
    where = parse(selector)
    pinned = Compare("id", "=", row.subject_id)
    spec = QuerySpec(
        scope=row.scope,
        where=pinned if where is None else And((pinned, where)),
        include_voided=True,
        limit=None,
    )
    return count_query(uow, spec) > 0


@dataclass
class _Judged:
    """What the audiences of a page of rows may not read, asked once for the page (P2-TOOLS-PG2).

    ``_enqueue`` asks, for each delivery, whether the row's record and its stream are hidden from
    the owner, from the restricted-only audience and from the lowest one. Each question is a
    statement over every confidential source, and a delivery used to ask about two dozen of
    them: on Postgres, which plans each statement afresh, the catalog scenario took half an hour.
    The answers are the same ones, read for the page's records and streams in one batch for each
    audience (the records go to ``confidentiality.remembered``, which the pass runs inside; the
    streams are kept here); an id that was not asked is answered by the statement as before."""

    owners: dict[str, confidentiality.Viewer]
    streams: dict[confidentiality.Viewer, set[str]]
    asked_streams: set[str]

    def stream_hidden(self, conn: Connection, who: confidentiality.Viewer, row: OutboxRow) -> bool:
        if row.stream_id in self.asked_streams and who in self.streams:
            return row.stream_id in self.streams[who]
        found = confidentiality.hidden_event_streams(conn, [(row.stream_id, row.stream_type)], who)
        return row.stream_id in found


def _detail_of(row: OutboxRow) -> dict[str, Any]:
    return without_omitted(row.event_type, row.data.get("detail", {}))


def _judge(conn: Connection, rows: Sequence[OutboxRow], owners: Sequence[str]) -> _Judged:
    """Read, for ``rows``, who may not read their records and streams (see ``_Judged``). Call it
    inside ``confidentiality.remembered()``."""
    viewers = {owner: confidentiality.viewer_for_actor(conn, owner) for owner in owners}
    audiences = {*viewers.values(), confidentiality.RESTRICTED_ONLY, confidentiality.LOWEST}
    record_ids = sorted({row.subject_id for row in rows if row.subject_id})
    streams = sorted({(row.stream_id, row.stream_type) for row in rows if row.stream_id})
    # what ``_detail`` asks of the owner: the records the payload names
    named = sorted(
        {
            i
            for row in rows
            for i in payload_ref_ids(row.stream_type, row.event_type, _detail_of(row))
        }
    )
    found: dict[confidentiality.Viewer, set[str]] = {}
    # and what the post events name by their own tags, for every audience (P2-READY S8)
    tagged = {
        i
        for row in rows
        if row.stream_type == confidentiality.POST_STREAM_TYPE
        for i in confidentiality.named_record_ids(row.stream_type, row.data["detail"])
    }
    for who in audiences:
        confidentiality.hidden_among(conn, sorted({*record_ids, *tagged}), who)
        found[who] = confidentiality.hidden_event_streams(conn, streams, who)
    for who in viewers.values():
        confidentiality.hidden_among(conn, named, who)
    return _Judged(owners=viewers, streams=found, asked_streams={stream for stream, _ in streams})


@dataclass
class DispatchStats:
    read: int = 0
    created: int = 0
    cursor: int = 0


class Dispatcher:
    def __init__(
        self,
        open_uow: UowFactory,
        *,
        uris: UriConfig | None = None,
        policy: ConfidentialityPolicy | None = None,
        clock: Clock = utc_now,
        lag_window: int = 0,
    ) -> None:
        self._open = open_uow
        self._uris = uris if uris is not None else UriConfig()
        self._policy: ConfidentialityPolicy = policy if policy is not None else OpenPolicy()
        self._clock = clock
        self._lag = lag_window

    # --- live fan-out ------------------------------------------------------------------------

    def run_once(self, *, limit: int = PAGE) -> DispatchStats:
        """Dispatch up to ``limit`` outbox rows after the cursor. Returns what it did."""
        with self._open() as uow:
            conn = uow.conn()
            cursor = self._cursor(conn)
            start = max(0, cursor - self._lag)
            rows = self._read(conn, "seq > :start", {"start": start}, limit)
            stats = DispatchStats(read=len(rows), cursor=cursor)
            if not rows:
                return stats
            subscriptions = load_subscriptions(conn)
            now = iso_z(self._clock())
            wanted = [
                (row, sub) for row in rows for sub in subscriptions if self._wanted(uow, sub, row)
            ]
            with confidentiality.remembered():
                judged = _judge(
                    conn,
                    list({row.event_id: row for row, _ in wanted}.values()),
                    sorted({sub.owner for _, sub in wanted}),
                )
                for row, sub in wanted:
                    if self._enqueue(uow, sub, row, str(row.seq), "live", now, judged):
                        stats.created += 1
            stats.cursor = max(cursor, rows[-1].seq)
            if stats.cursor != cursor:
                self._set_cursor(conn, stats.cursor)
            return stats

    def run_until_idle(self, *, limit: int = PAGE) -> DispatchStats:
        """Repeat :meth:`run_once` until a pass neither advances the cursor nor creates a
        delivery."""
        total = DispatchStats()
        while True:
            stats = self.run_once(limit=limit)
            total.read += stats.read
            total.created += stats.created
            advanced = stats.cursor > total.cursor
            total.cursor = max(total.cursor, stats.cursor)
            if not advanced and stats.created == 0:
                return total

    # --- operator actions --------------------------------------------------------------------

    def replay(self, subscription_id: str, from_seq: int, to_seq: int) -> int:
        """Re-send events ``from_seq..to_seq`` to one subscription; returns deliveries created.

        Rows are chosen with the subscription's **current** filter and rendered in its current
        payload
        mode, but ignore the active window (replay exists to cover gaps). Receivers dedupe on the
        event id. Works for a disabled subscription (deliveries wait until it is enabled).
        """
        if from_seq > to_seq:
            raise ValueError("from_seq must not be greater than to_seq")
        return self._replay(
            subscription_id, "seq >= :lo AND seq <= :hi", {"lo": from_seq, "hi": to_seq}
        )

    def replay_between(self, subscription_id: str, since: datetime, until: datetime) -> int:
        """Replay the events recorded in ``[since, until]``."""
        if since > until:
            raise ValueError("since must not be after until")
        return self._replay(
            subscription_id,
            "recorded_at >= :lo AND recorded_at <= :hi",
            {"lo": iso_z(since), "hi": iso_z(until)},
        )

    def redrive(self, subscription_id: str, delivery_ids: Sequence[str] | None = None) -> int:
        """Re-enqueue dead-lettered deliveries of one subscription (all of them, or the named ones).

        Each dead delivery becomes ``redriven`` and a fresh pending delivery with the same body is
        created, so the history of failures stays. Returns the number re-enqueued.
        """
        with self._open() as uow:
            conn = uow.conn()
            sql = (
                "SELECT delivery_id, seq, event_id, subject_id, body FROM wh_delivery "
                "WHERE subscription_id = :s AND status = 'dead'"
            )
            params: dict[str, Any] = {"s": subscription_id}
            if delivery_ids is not None:
                if not delivery_ids:
                    return 0
                marks = ", ".join(f":d{n}" for n in range(len(delivery_ids)))
                sql += f" AND delivery_id IN ({marks})"
                params.update({f"d{n}": value for n, value in enumerate(delivery_ids)})
            dead = conn.execute(text(sql + " ORDER BY seq, delivery_id"), params).mappings().all()
            now = iso_z(self._clock())
            for old in dead:
                new_id = new_ulid()
                conn.execute(
                    text(
                        "UPDATE wh_delivery SET status = 'redriven' WHERE delivery_id = :id "
                        "AND status = 'dead'"
                    ),
                    {"id": old["delivery_id"]},
                )
                conn.execute(
                    _INSERT_DELIVERY,
                    {
                        "delivery_id": new_id,
                        "subscription_id": subscription_id,
                        "dedupe_key": f"{old['seq']}:redrive:{new_id}",
                        "seq": old["seq"],
                        "event_id": old["event_id"],
                        "subject_id": old["subject_id"],
                        "origin": "redrive",
                        "body": old["body"],
                        "now": now,
                        "replay_of": old["delivery_id"],
                    },
                )
            return len(dead)

    # --- internals ---------------------------------------------------------------------------

    def _replay(self, subscription_id: str, where: str, params: dict[str, Any]) -> int:
        with self._open() as uow:
            conn = uow.conn()
            subs = load_subscriptions(conn, [subscription_id])
            if not subs:
                raise LookupError(f"no webhook subscription {subscription_id}")
            sub = subs[0]
            created = 0
            now = iso_z(self._clock())
            cursor = 0
            while True:
                page = self._read(
                    conn, f"({where}) AND seq > :after", {**params, "after": cursor}, PAGE
                )
                if not page:
                    return created
                chosen = [
                    row
                    for row in page
                    if not never_delivered(row)
                    and (sub.scope == "company" or sub.scope == row.scope)
                    and self._matches(uow, sub, row)
                ]
                with confidentiality.remembered():
                    judged = _judge(conn, chosen, [sub.owner]) if chosen else None
                    for row in chosen:
                        key = f"{row.seq}:replay:{new_ulid()}"
                        if self._enqueue(uow, sub, row, key, "replay", now, judged):
                            created += 1
                cursor = page[-1].seq

    def _wanted(self, uow: UnitOfWork, sub: SubscriptionRow, row: OutboxRow) -> bool:
        return sub.receives(row) and self._matches(uow, sub, row)

    def _matches(self, uow: UnitOfWork, sub: SubscriptionRow, row: OutboxRow) -> bool:
        if not sub.filter.matches_row(row):
            return False
        if row.event_type == SHADOW_PROPOSAL_TYPE and _is_shadow(uow, row):
            return False  # the value of an enricher on trial is the admin's, never sent out
        selector = sub.filter.record_selector
        return selector is None or record_matches(uow, row, selector)

    def _enqueue(
        self,
        uow: UnitOfWork,
        sub: SubscriptionRow,
        row: OutboxRow,
        key: str,
        origin: str,
        now: str,
        judged: _Judged | None = None,
    ) -> bool:
        conn = uow.conn()
        if conn.execute(
            _DELIVERY_EXISTS, {"subscription_id": sub.subscription_id, "dedupe_key": key}
        ).first():
            return False
        if not self._policy.allows(row, sub.owner):
            return False
        # The audience is the subscription's owner (ADR-0016, brief 18.3): a record the owner may
        # not read is not delivered; a privileged or unknown class is never delivered; a
        # restricted record goes out as `thin` only.
        if judged is None:
            judged = _judge(conn, [row], [sub.owner])
        owner = judged.owners[sub.owner]
        if row.stream_type in confidentiality.SCANNED_STREAM_TYPES:  # a counter or a proposal
            stored = conn.execute(_EVENT_PAYLOAD, {"event_id": row.event_id}).scalar_one_or_none()
            for who in (owner, confidentiality.RESTRICTED_ONLY):
                if stored is not None and confidentiality.names_hidden_record(
                    conn, row.stream_type, stored, who
                ):
                    return False
        if confidentiality.is_hidden(conn, row.subject_id, owner) or confidentiality.is_hidden(
            conn, row.subject_id, confidentiality.RESTRICTED_ONLY
        ):
            return False
        # A link with a hidden end, a file of a hidden record and a post that tags one are
        # streams of their own: judged by the stream, for the owner and for the thin audience.
        for who in (owner, confidentiality.RESTRICTED_ONLY):
            if judged.stream_hidden(conn, who, row):
                return False
        # a post event is also judged by its own tags, whatever the post tags today
        post = row.stream_type == confidentiality.POST_STREAM_TYPE
        if post and any(
            confidentiality.names_hidden_record(conn, row.stream_type, row.data["detail"], who)
            for who in (owner, confidentiality.RESTRICTED_ONLY)
        ):
            return False
        thin = (
            confidentiality.is_hidden(conn, row.subject_id, confidentiality.LOWEST)
            or judged.stream_hidden(conn, confidentiality.LOWEST, row)
            or (
                post
                and confidentiality.names_hidden_record(
                    conn, row.stream_type, row.data["detail"], confidentiality.LOWEST
                )
            )
        )
        requested = "thin" if thin else sub.payload_mode
        with confidentiality.use_viewer(owner):
            body = self.render_body(uow, row, requested)
        result = conn.execute(
            _INSERT_DELIVERY,
            {
                "delivery_id": new_ulid(),
                "subscription_id": sub.subscription_id,
                "dedupe_key": key,
                "seq": row.seq,
                "event_id": row.event_id,
                "subject_id": row.subject_id,
                "origin": origin,
                "body": body,
                "now": now,
                "replay_of": None,
            },
        )
        return result.rowcount == 1

    def render_body(self, uow: UnitOfWork, row: OutboxRow, requested_mode: str) -> str:
        """The signed-body text for ``row`` in the mode the policy allows."""
        mode = effective_mode(self._policy, row, requested_mode)
        links: list[dict[str, Any]] = []
        record: dict[str, Any] | None = None
        detail: dict[str, Any] | None = None
        if mode != "thin":
            links = self._links(uow.conn(), row)
            detail = self._detail(uow.conn(), row)
            if mode == "full":
                record = get_record_by_id(uow, row.subject_id)
        return to_body(
            build_envelope(row, mode, self._uris, links=links, record=record, detail=detail)
        )

    @staticmethod
    def _detail(conn: Connection, row: OutboxRow) -> dict[str, Any]:
        """The ledger payload with the references the current viewer (the subscription's owner,
        set by ``_enqueue``) may not read set to null, as ``/events`` shows them
        (ADR-0016); slots the schema marks ``tl:webhook: omit`` are removed for every subscriber."""
        detail: dict[str, Any] = _detail_of(row)
        ids = payload_ref_ids(row.stream_type, row.event_type, detail)
        if not ids:
            return detail
        hidden = confidentiality.hidden_among(conn, sorted(ids), confidentiality.current_viewer())
        shown: dict[str, Any] = redacted_payload(row.stream_type, row.event_type, detail, hidden)
        return shown

    @staticmethod
    def _links(conn: Connection, row: OutboxRow) -> list[dict[str, Any]]:
        found: dict[tuple[str, str | None], dict[str, Any]] = {}
        for own in row.data.get("links", []):
            found[(own["rel"], own.get("id"))] = {
                "rel": own["rel"],
                "id": own.get("id"),
                "type": None,
                "key": None,
            }
        for link in conn.execute(_LINKS_SQL, {"id": row.subject_id}).mappings():
            found[(link["rel"], link["id"])] = dict(link)
        # a body with links is no thin one: it names no record the plain reader may not read,
        # whoever owns the subscription (ADR-0016, section 4: a restricted record goes thin only)
        ids = [i["id"] for i in found.values() if i["id"]]
        hidden = confidentiality.hidden_among(conn, ids, confidentiality.LOWEST)
        shown = [item for item in found.values() if item["id"] not in hidden]  # ADR-0016
        return sorted(shown, key=lambda item: (item["rel"], item["id"] or ""))

    @staticmethod
    def _read(conn: Connection, where: str, params: dict[str, Any], limit: int) -> list[OutboxRow]:
        sql = f"SELECT {OUTBOX_COLUMNS} FROM outbox_events WHERE {where} ORDER BY seq LIMIT :limit"
        result = conn.execute(text(sql), {**params, "limit": limit}).mappings()
        return [OutboxRow.from_mapping(row) for row in result]

    @staticmethod
    def _cursor(conn: Connection) -> int:
        row = conn.execute(
            text("SELECT last_seq FROM wh_cursor WHERE name = :n"), {"n": CURSOR_NAME}
        ).first()
        if row is None:
            conn.execute(
                text(
                    "INSERT INTO wh_cursor (name, last_seq) VALUES (:n, 0) ON CONFLICT DO NOTHING"
                ),
                {"n": CURSOR_NAME},
            )
            return 0
        return int(row.last_seq)

    @staticmethod
    def _set_cursor(conn: Connection, seq: int) -> None:
        conn.execute(
            text("UPDATE wh_cursor SET last_seq = :seq WHERE name = :n"),
            {"seq": seq, "n": CURSOR_NAME},
        )
