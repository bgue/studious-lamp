"""``referrers``: which records the reader can read say they sit at a model fragment (ADR-0033
decision 9, "Reverse read"; P2-MOD3 S4).

The read behind the viewer's "navigate" message. In order:

1. **syntax** (the fragment alone): a fragment the grammar refuses is ``malformed`` (the caller
   answers 422, ADR-0033 decision 1); a parsed one that is not a model fragment, has ``e`` of more
   than ``MAX_ELEMENTS`` ids or has neither ``s`` nor ``e`` is the refusal (404);
2. **navigation** for the person (``navigation_visible``); an agent has no person, so it is off:
   the refusal;
3. **the cursor** (when given) is opened under ``key``: a bad one is ``BadCursor`` whatever the
   model is, so a cursor cannot tell a hidden model from a missing or a visible one;
4. **resolve** document, revision and scope as the reader (``resolve_fragment``): a hidden model
   and a missing one are the refusal, one answer;
5. **the read**: one statement over the promoted ``xref`` columns of the six types, through the
   reader's class filter (``visible_rows``: the filter runs before the limit and before anything
   is counted), newest first, at most ``CAP`` rows scanned in all pages of one walk. For ``e`` each
   row's stored fragment is parsed and the row kept when it shares an element id (revisions are not
   compared: a GlobalId names the same element in every revision). A row whose stored fragment is
   missing, unparseable or for another document is dropped, never an error.

The answer holds at most ``PAGE`` rows and a cursor; no total, no count, no gap in ids. "No row",
all rows hidden and a column that does not exist yet are one answer (``REFERRERS_NONE``). When the
scan reached the cap with rows left behind the answer says ``REFERRERS_CAPPED`` and has no cursor.

The cursor is ``base64url(state(4) | record id(26) | mac(32))``. ``state`` is the number of rows
scanned up to the last row returned (so one walk never scans past ``CAP``); the position is that
row's id (its creation time is read from the record, which never changes). The mac is HMAC-SHA-256
under ``key`` (see ``derive_cursor_key``, its own label) over the project, the document, the
canonical fragment, the reader's clearance (level, account, system) and the payload. A cursor of
another project, document, fragment or reader, a cut one, a flipped bit and one made under another
key are ``BadCursor``, compared in constant time.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import re
import struct
from dataclasses import dataclass
from typing import Any, Final
from urllib.parse import quote

from tl_core.confidentiality import Viewer, visible_rows
from tl_core.locators.contract import BadCursor
from tl_core.locators.fragment import (
    REFUSAL_TEXT,
    FragmentError,
    ModelFragment,
    parse_fragment,
    print_fragment,
)
from tl_core.projection.promoted import table_columns
from tl_core.uow import UnitOfWork
from tl_core.viewer.pane import navigation_visible

from tl_mod_models import views
from tl_mod_models.names import REFERRERS_CAPPED, REFERRERS_NONE
from tl_mod_models.resolve import clean_label, resolve_fragment
from tl_mod_models.xref_locator import FALLBACK_LABEL, XREF_TYPES

PROJECT_PREFIX: Final = "project:"
PAGE: Final = 50
CAP: Final = 2000
MAX_ELEMENTS: Final = 20
KEY_LABEL: Final = b"referrers-cursor-v1"
#: The longest cursor text: 4 + 26 + 32 bytes in unpadded base64url.
CURSOR_LENGTH: Final = 83
_PREFIX: Final = "pset__xref__"
_ID = re.compile(r"[0-9A-HJKMNP-TV-Z]{26}")
_B64 = re.compile(r"[A-Za-z0-9_-]*")
_TYPES: Final = ", ".join(f"'{t}'" for t in sorted(XREF_TYPES))
_AFTER: Final = (
    "(created_at < (SELECT p.created_at FROM cur_core_record p WHERE p.id = :pid) OR "
    "(created_at = (SELECT p.created_at FROM cur_core_record p WHERE p.id = :pid) AND id < :pid))"
)

__all__ = [
    "CAP",
    "PAGE",
    "REFUSAL_TEXT",
    "ReferrerRow",
    "ReferrersAnswer",
    "derive_cursor_key",
    "referrers",
]


# Frozen dataclasses without ``slots``, as ``locations.py`` (pydantic builds schemas from them).
@dataclass(frozen=True)
class ReferrerRow:
    """One record that says it sits at the place. ``title``, ``number`` and ``location_text`` are
    cleaned one-line texts; ``link`` is the server path of the record page."""

    record_id: str
    type: str
    number: str
    title: str
    location_text: str
    link: str


@dataclass(frozen=True)
class ReferrersAnswer:
    """One page. ``message`` is one of the three fixed texts or ``None``; ``refused`` is for the
    caller to turn into a status (a refusal, a hidden model and a missing one are one answer).
    ``malformed`` is set only when the grammar refused the string (decided from the string alone,
    so it tells nothing about data); the caller answers 422 for it and 404 for every other refusal.
    A malformed answer is also ``refused``."""

    rows: tuple[ReferrerRow, ...]
    next_cursor: str | None
    message: str | None
    refused: bool
    malformed: bool = False


_REFUSED: Final = ReferrersAnswer(rows=(), next_cursor=None, message=REFUSAL_TEXT, refused=True)
_MALFORMED: Final = ReferrersAnswer(
    rows=(), next_cursor=None, message=REFUSAL_TEXT, refused=True, malformed=True
)
_NONE: Final = ReferrersAnswer(rows=(), next_cursor=None, message=REFERRERS_NONE, refused=False)


def derive_cursor_key(web_secret: bytes) -> bytes:
    """The cursor key: HMAC-SHA-256 of ``KEY_LABEL`` under the web secret (its own label, so the
    bytes-token key and this one differ)."""
    if not web_secret:
        raise ValueError("the web secret is empty")
    return hmac.new(web_secret, KEY_LABEL, hashlib.sha256).digest()


def _mac(
    key: bytes, project: str, doc: str, fragment: str, viewer: Viewer, payload: bytes
) -> bytes:
    body = json.dumps(
        [KEY_LABEL.decode(), project, doc, fragment, viewer.level, viewer.account, viewer.system],
        separators=(",", ":"),
    ).encode()
    return hmac.new(key, body + b"\x00" + payload, hashlib.sha256).digest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _seal(
    key: bytes, project: str, doc: str, fragment: str, viewer: Viewer, state: int, last_id: str
) -> str:
    payload = struct.pack(">I", state) + last_id.encode("ascii")
    return _b64(payload + _mac(key, project, doc, fragment, viewer, payload))


def _open(
    key: bytes, project: str, doc: str, fragment: str, viewer: Viewer, cursor: str
) -> tuple[int, str]:
    """``(state, last id)`` of a cursor made for this request, else ``BadCursor``."""
    data = b""
    if len(cursor) == CURSOR_LENGTH and _B64.fullmatch(cursor) is not None:
        try:
            data = base64.urlsafe_b64decode(cursor + "=")
        except (binascii.Error, ValueError):
            data = b""
        if _b64(data) != cursor:
            data = b""
    payload, given = data[:30], data[30:]
    expected = _mac(key, project, doc, fragment, viewer, payload)
    # compared even when the shape is wrong, so every failure costs the same
    same = hmac.compare_digest(expected, given)
    if len(data) != 62 or not same:
        raise BadCursor
    (state,) = struct.unpack(">I", payload[:4])
    last_id = payload[4:].decode("ascii", errors="replace")
    if not 0 <= state < CAP or _ID.fullmatch(last_id) is None:
        raise BadCursor
    return state, last_id


def _texts(raw: object) -> tuple[str | None, str]:
    """The stored ``fragment`` and the cleaned ``location_text`` of ``psets_json`` (no raise)."""
    try:
        loaded: Any = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
    except ValueError:
        return None, FALLBACK_LABEL
    xref = loaded.get("xref") if isinstance(loaded, dict) else None
    if not isinstance(xref, dict):
        return None, FALLBACK_LABEL
    fragment: Any = xref.get("fragment")
    label: Any = xref.get("location_text")
    return (
        fragment if isinstance(fragment, str) else None,
        (clean_label(label) if isinstance(label, str) else "") or FALLBACK_LABEL,
    )


def _shares(stored: str | None, doc: str, wanted: frozenset[str]) -> bool:
    """Whether the stored fragment is a model fragment of ``doc`` that names one of ``wanted``.
    The revision is not compared."""
    if stored is None:
        return False
    try:
        parsed = parse_fragment(stored)
    except (FragmentError, TypeError):
        return False
    return (
        isinstance(parsed, ModelFragment)
        and parsed.doc == doc
        and bool(wanted & set(parsed.elements))
    )


def _scope_of(row: Any) -> str | None:
    """The scope a row says it sits at (``None`` for none, or no such column)."""
    value = getattr(row, "xref_scope_id", None)
    return value if isinstance(value, str) and value else None


def _readable_scopes(
    uow: UnitOfWork, project: str, viewer: Viewer, rows: list[Any], named: str | None
) -> frozenset[str | None]:
    """The scopes of ``rows`` the reader may read, and ``None`` (a row at no scope). A stored
    location text carries the title of its scope, so a reader who cannot read that scope gets the
    title of the model only (the scope may have been made stricter since the record was written).
    One read for all rows; none when every row is at no scope or at the scope the reader named."""
    wanted = {s for s in map(_scope_of, rows) if s is not None and s != named}
    found = views.get_scopes(uow.conn(), project, wanted, viewer=viewer) if wanted else {}
    return frozenset({None, named, *found})


def referrers(
    uow: UnitOfWork,
    viewer: Viewer,
    project: str,
    person: str | None,
    fragment_text: str,
    *,
    cursor: str | None,
    key: bytes,
    limit: int = PAGE,
) -> ReferrersAnswer:
    """The records ``viewer`` may read that say they sit at ``fragment_text``, one page.

    ``project`` is the project key (``P123``); ``person`` is the signed-in person's actor text, or
    ``None`` (an agent: navigation is off). Raises ``BadCursor`` and ``ValueError`` (a ``limit``
    outside 1 to ``PAGE`` or an empty ``key``); every other refusal is the answer with
    ``refused=True``.
    """
    if isinstance(limit, bool) or not 1 <= limit <= PAGE:
        raise ValueError(f"limit must be 1 to {PAGE}")
    if not key:
        raise ValueError("a cursor key is needed")
    try:  # 1: syntax, from the string alone
        fragment = parse_fragment(fragment_text)
    except (FragmentError, TypeError):
        return _MALFORMED
    if (
        not isinstance(fragment, ModelFragment)
        or len(fragment.elements) > MAX_ELEMENTS
        or (fragment.scope is None and not fragment.elements)
    ):
        return _REFUSED
    conn = uow.conn()
    if not navigation_visible(conn, project, person):  # 2
        return _REFUSED
    canonical = print_fragment(fragment)
    state, after = 0, None
    if cursor is not None:  # 3: before any read of the model
        state, after = _open(key, project, fragment.doc, canonical, viewer, cursor)
    scope = f"{PROJECT_PREFIX}{project}"
    resolved = resolve_fragment(uow, scope, fragment_text, viewer=viewer)  # 4
    if resolved is None:
        return _REFUSED
    by_scope = not fragment.elements  # the scope filter applies only when there is no ``e``
    kind, document = f"{_PREFIX}kind", f"{_PREFIX}document_id"
    scope_column = f"{_PREFIX}scope_id"
    present = set(table_columns(conn, "cur_core_record"))
    if not {kind, document, *([scope_column] if by_scope else [])} <= present:
        return _NONE  # no record has ever carried an xref here: the columns do not exist yet
    where = [
        "scope = :scope",
        "voided = :no",
        f"type IN ({_TYPES})",
        f"{kind} = :kind",
        f"{document} = :doc",
    ]
    params: dict[str, Any] = {"scope": scope, "no": False, "kind": "model", "doc": fragment.doc}
    if by_scope:
        where.append(f"{scope_column} = :sid")
        params["sid"] = fragment.scope
    if after is not None:
        where.append(_AFTER)
        params["pid"] = after
    # the row's own scope column (when it exists) says whose title its stored text may carry
    row_scope = f", {scope_column} AS xref_scope_id" if scope_column in present else ""
    statement = (
        f"SELECT id, key, type, title, psets_json{row_scope} FROM cur_core_record WHERE "  # noqa: S608
        + " AND ".join(where)
        + " ORDER BY created_at DESC, id DESC"
    )
    budget = CAP - state
    scanned = visible_rows(conn, statement, params, limit=budget + 1, viewer=viewer)  # 5
    capped = len(scanned) > budget
    wanted = frozenset(fragment.elements)
    matched: list[tuple[int, Any, str]] = []  # (position in this scan, row, location text)
    for position, row in enumerate(scanned[:budget], start=1):
        stored, label = _texts(row.psets_json)
        if wanted and not _shares(stored, fragment.doc, wanted):
            continue
        matched.append((position, row, label))
        if len(matched) > limit:
            break
    page = matched[:limit]
    readable = _readable_scopes(uow, scope, viewer, [row for _, row, _ in page], fragment.scope)
    model_only = clean_label(resolved.model.title) or FALLBACK_LABEL
    shown = tuple(
        ReferrerRow(
            record_id=str(row.id),
            type=str(row.type),
            number=clean_label(row.key) if isinstance(row.key, str) else "",
            title=clean_label(str(row.title)),
            location_text=label if _scope_of(row) in readable else model_only,
            link=f"/web/p/{quote(project, safe='')}/records/{quote(str(row.id), safe='')}",
        )
        for _, row, label in page
    )
    if capped:  # the cap was reached with rows left: no continuing past it
        return ReferrersAnswer(shown, None, REFERRERS_CAPPED, False)
    if not shown:
        return _NONE
    more = len(matched) > limit
    last_position, last_row, _ = page[-1]
    next_cursor = (
        _seal(
            key, project, fragment.doc, canonical, viewer, state + last_position, str(last_row.id)
        )
        if more
        else None
    )
    return ReferrersAnswer(shown, next_cursor, None, False)
