"""The route-side filter pipeline: a record's places, as one reader (ADR-0023 decision 3, ADR-0016).

``visible_page`` is the one function that makes any locator safe. In order:

1. the record is checked first: a hidden record and a missing one raise the same error, with the
   same text, as the records route (``RecordNotFoundError``);
2. raw pages are pulled from the locator, and each is sorted (confidence high first, drawings
   before models, then the fragment text) so one request gives one order;
3. in **one batch per raw page** every hit whose document, fragment document or model the reader
   may not read, or that names no record, is dropped (``confidentiality.hidden_among``): the
   filter runs before the limit and before anything is counted;
4. the pull stops at ``limit`` visible hits, an exhausted index, or the work bound (10 raw pages),
   and looks one visible hit ahead: ``next_cursor`` is set only when a further visible hit
   exists, or when the work bound stopped the pull with a hit already on the page. **A page with
   no visible hit has no cursor and no ``index_as_of``**, so "no hits" and "all hits hidden" are
   one answer. Known limit: a reader whose visible hits lie behind more than 10 raw pages of
   hidden ones gets that empty page, and time grows with hidden hits up to the bound.

The page cursor is ``base64url(json)`` of ``{v, k, r, p, c}``: version 1, the kinds, the locator's
raw cursor, the position inside that raw page (after sorting) and a checksum (``c``) of those and
the record id. It is opaque to callers; one that does not decode, or does not match the request's
record and kinds, raises ``BadCursor``. Nothing the locator raises is shown but
``LocatorUnavailable``.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import logging
from collections.abc import Iterable
from typing import Any, Final, cast

from sqlalchemy import Connection, bindparam, text

from tl_core import confidentiality
from tl_core.confidentiality import Viewer
from tl_core.locators.contract import (
    KINDS,
    BadCursor,
    DrawingHit,
    Hit,
    Kind,
    Locator,
    LocatorPage,
    LocatorQuery,
    LocatorUnavailable,
    ModelHit,
)
from tl_core.locators.fragment import FragmentError, parse_fragment
from tl_core.services.errors import RecordNotFoundError

log = logging.getLogger(__name__)

LIMIT_MIN: Final = 1
LIMIT_MAX: Final = 50
LIMIT_DEFAULT: Final = 20
#: The size of a raw page asked of the locator, and the most raw pages one request pulls.
RAW_LIMIT: Final = 50
WORK_BOUND: Final = 10
#: What a failing locator tells the client (never why).
RETRY_AFTER: Final = 30
_VERSION: Final = 1
_CURSOR_MAX: Final = 4096


def _kinds_text(kinds: Iterable[Kind]) -> str:
    return ",".join(sorted(kinds))


def _checksum(record_id: str, kinds: str, raw: str | None, position: int) -> str:
    body = json.dumps([_VERSION, record_id, kinds, raw, position], separators=(",", ":"))
    return hashlib.sha256(body.encode()).hexdigest()[:12]


def _encode(record_id: str, kinds: str, raw: str | None, position: int) -> str:
    body = {
        "v": _VERSION,
        "k": kinds,
        "r": raw,
        "p": position,
        "c": _checksum(record_id, kinds, raw, position),
    }
    packed = json.dumps(body, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(packed).decode().rstrip("=")


def _decode(record_id: str, kinds: str, cursor: str) -> tuple[str | None, int]:
    """The raw cursor and the position; ``BadCursor`` for anything that is not ours."""
    try:
        if len(cursor) > _CURSOR_MAX or not cursor.isascii():
            raise BadCursor
        padded = cursor + "=" * (-len(cursor) % 4)
        loaded: object = json.loads(base64.urlsafe_b64decode(padded.encode()))
        if not isinstance(loaded, dict):
            raise BadCursor
        body = cast("dict[str, Any]", loaded)
        raw, position = body["r"], body["p"]
        ok = (
            set(body) == {"v", "k", "r", "p", "c"}
            and body["v"] == _VERSION
            and body["k"] == kinds
            and (raw is None or isinstance(raw, str))
            and isinstance(position, int)
            and not isinstance(position, bool)
            and 0 <= position <= RAW_LIMIT
            and body["c"] == _checksum(record_id, kinds, raw, position)
        )
    except (ValueError, TypeError, KeyError, binascii.Error, UnicodeError):
        raise BadCursor from None
    if not ok:
        raise BadCursor
    return raw, position


def _order_key(hit: Hit) -> tuple[int, float, int, str]:
    confidence = hit.confidence
    return (
        1 if confidence is None else 0,
        0.0 if confidence is None else -float(confidence),
        1 if isinstance(hit, ModelHit) else 0,
        hit.fragment,
    )


def _kind_of(hit: Hit) -> Kind:
    return "model" if isinstance(hit, ModelHit) else "drawing"


def _fragment_document(hit: Hit) -> str | None:
    try:
        return parse_fragment(hit.fragment).doc
    except FragmentError:  # cannot happen for a built hit; refuse the hit if it ever does
        return None


def _named(hit: Hit) -> set[str] | None:
    """The record ids a hit names that must all be readable: its document, the document its
    fragment names, and its model. ``None`` when the hit cannot be judged."""
    doc = _fragment_document(hit)
    if doc is None:
        return None
    ids = {hit.document_id, doc}
    if isinstance(hit, ModelHit):
        ids.add(hit.model_id)
    return ids


def _existing(conn: Connection, ids: set[str]) -> set[str]:
    found: set[str] = set()
    ordered = sorted(ids)
    for start in range(0, len(ordered), 500):
        statement = text("SELECT id FROM cur_core_record WHERE id IN :ids").bindparams(
            bindparam("ids", expanding=True)
        )
        found.update(
            str(row[0]) for row in conn.execute(statement, {"ids": ordered[start : start + 500]})
        )
    return found


def _readable(
    conn: Connection, hits: list[Hit], viewer: Viewer, kinds: frozenset[Kind]
) -> list[bool]:
    """For each hit, may it be shown: one batch for the whole page."""
    named = [_named(h) if _kind_of(h) in kinds else None for h in hits]
    every: set[str] = set()
    for ids in named:
        every |= ids or set()
    if not every:
        return [False] * len(hits)
    known = _existing(conn, every)
    hidden = confidentiality.hidden_among(conn, sorted(every), viewer)
    return [n is not None and n <= known and not (n & hidden) for n in named]


def _raw_page(
    locator: Locator, query: LocatorQuery, viewer: Viewer, cursor: str | None
) -> LocatorPage:
    try:
        answer = cast("object", locator.locate(query, viewer, limit=RAW_LIMIT, cursor=cursor))
        if not isinstance(answer, LocatorPage) or len(answer.hits) > RAW_LIMIT:
            raise LocatorUnavailable(RETRY_AFTER)
        hits = cast("tuple[object, ...]", answer.hits)
        after = cast("object", answer.next_cursor)
        if not all(isinstance(h, (DrawingHit, ModelHit)) for h in hits) or not (
            after is None or isinstance(after, str)
        ):
            raise LocatorUnavailable(RETRY_AFTER)
    except LocatorUnavailable:
        raise
    except Exception as exc:
        log.warning("locator failed: %s", type(exc).__name__, exc_info=True)
        raise LocatorUnavailable(RETRY_AFTER) from None
    return answer


def _require_record(conn: Connection, record_id: str, viewer: Viewer) -> None:
    """A hidden record and a missing one raise the same error with the same text."""
    row = conn.execute(
        text("SELECT 1 FROM cur_core_record WHERE id = :i"), {"i": record_id}
    ).first()
    if row is None:
        raise RecordNotFoundError(f"no record {record_id!r}")
    confidentiality.require_visible(conn, record_id, viewer)


def visible_page(
    conn: Connection,
    locator: Locator,
    viewer: Viewer,
    record_id: str,
    kinds: Iterable[Kind],
    limit: int,
    cursor: str | None,
) -> LocatorPage:
    """The places of ``record_id`` that ``viewer`` may read: up to ``limit`` hits, no total."""
    if isinstance(limit, bool) or not LIMIT_MIN <= limit <= LIMIT_MAX:
        raise ValueError(f"limit must be {LIMIT_MIN} to {LIMIT_MAX}")
    wanted = frozenset(kinds) or frozenset(KINDS)
    if not wanted <= frozenset(KINDS):
        raise ValueError("kinds are drawing and model")
    _require_record(conn, record_id, viewer)
    kinds_text = _kinds_text(wanted)
    raw_cursor, skip = (None, 0) if cursor is None else _decode(record_id, kinds_text, cursor)
    query = LocatorQuery(record_id=record_id, kinds=wanted)

    shown: list[Hit] = []
    as_of: str | None = None
    next_cursor: str | None = None
    for pulled in range(1, WORK_BOUND + 1):
        page = _raw_page(locator, query, viewer, raw_cursor)
        if pulled == 1:
            as_of = page.index_as_of
        hits = sorted(page.hits, key=_order_key)
        readable = _readable(conn, hits, viewer, wanted)
        for position in range(skip, len(hits)):
            if not readable[position]:
                continue
            if len(shown) == limit:  # one visible hit ahead: there is more
                next_cursor = _encode(record_id, kinds_text, raw_cursor, position)
                break
            shown.append(hits[position])
        if next_cursor is not None or page.next_cursor is None:
            break
        raw_cursor, skip = page.next_cursor, 0
        if pulled == WORK_BOUND and shown:  # the bound stopped the pull, with a hit on the page
            next_cursor = _encode(record_id, kinds_text, raw_cursor, 0)
    if not shown:  # one empty answer for no hits and all hits hidden
        return LocatorPage(hits=(), index_as_of=None, next_cursor=None)
    return LocatorPage(hits=tuple(shown), index_as_of=as_of, next_cursor=next_cursor)
