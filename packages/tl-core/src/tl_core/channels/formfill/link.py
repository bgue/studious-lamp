"""The one-use link of a long review (P2-SITEFORMS-S7b; ADR-0037 d16; plan Sec-16).

A review too long for the segment limit gives the person a count, not their answers. This link lets
them read the answers first: it opens the signed-in fill page of the form with the answers of the
fill loaded (``pages/forms.py``, one optional query ``fill``). A link is:

* **bound** to one binding (its account), one fill and one review (the form plan's digest);
* **hash only**: 80 random bits are sent in the review line and ``sha256(token)`` is stored, so the
  table never holds a token, and ``repr`` of an issued link hides it;
* **one use**: ``redeem`` claims it with one conditional update, so of two reads at once one wins;
* **short**: ten minutes, and it dies when the review is replaced (``issue`` voids the binding's
  earlier links), when the plan is used, voided or expired, when the fill is dropped, idle or
  gone, and when the binding is opted out or no longer active.

``redeem`` is answered with the fill or ``None``; the page turns every ``None`` into its one 404.
A link that does not match the page asked for (another form or project) is not claimed, so it can
still be used where it was meant. Nothing here writes an answer to a log, an event or an error.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Final

from sqlalchemy import Connection, text

from tl_core.channels.formfill import store
from tl_core.channels.formplan import store as plan_store
from tl_core.channels.notify.send import Bound, binding
from tl_core.webhooks.base import iso_z

#: How long a link works.
LINK_LIFE: Final = timedelta(minutes=10)
#: 80 random bits, as 20 lowercase hex digits.
TOKEN_BITS: Final = 80
_TOKEN = re.compile(r"[0-9a-f]{20}")

_ROW = text(
    "SELECT binding_id, fill_id, digest FROM ch_form_link "
    "WHERE link_hash = :h AND used = :no AND expires_at > :now"
)


@dataclass(frozen=True)
class IssuedLink:
    """A link just made. The token is the secret; it is out of ``repr``."""

    token: str = field(repr=False)
    expires_at: datetime


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def void(conn: Connection, binding_id: str) -> None:
    """Every link of the binding stops working (a new review, or the fill ends)."""
    conn.execute(text("DELETE FROM ch_form_link WHERE binding_id = :b"), {"b": binding_id})


def issue(conn: Connection, to: Bound, fill: store.Fill, digest: str, now: datetime) -> IssuedLink:
    """A new link for the review ``digest`` of ``fill``. Any earlier link of the binding is voided
    first: a new review is a new link, and the old one reads nothing."""
    void(conn, to.id)
    token = secrets.token_hex(TOKEN_BITS // 8)
    expires = now + LINK_LIFE
    conn.execute(
        text(
            "INSERT INTO ch_form_link (link_hash, binding_id, fill_id, digest, expires_at, used) "
            "VALUES (:h, :b, :f, :d, :e, :no)"
        ),
        {
            "h": _hash(token),
            "b": to.id,
            "f": fill.fill_id,
            "d": digest,
            "e": iso_z(expires),
            "no": False,
        },
    )
    return IssuedLink(token, expires)


def _account(conn: Connection, binding_id: str) -> str | None:
    row = conn.execute(
        text("SELECT account FROM cur_channel_binding WHERE id = :b"), {"b": binding_id}
    ).first()
    return None if row is None else str(row.account)


def redeem(
    conn: Connection,
    token: str,
    account: str,
    now: datetime,
    *,
    expect: Mapping[str, Any] | None = None,
) -> store.Fill | None:
    """The fill ``token`` opens for the signed-in ``account``, and the link is used up in the same
    unit as this read; else ``None``, for every reason alike (unknown, used, expired, another
    account, a review that was replaced, a fill that is gone, a binding that stopped).

    ``expect`` is a subset of the fill's template pin (the form and project of the page asked
    for); a link for another form is refused and left unused. The caller must run this in the
    unit of work that renders the answers, and commit it."""
    if _TOKEN.fullmatch(token) is None:
        return None
    hashed = _hash(token)
    row = conn.execute(_ROW, {"h": hashed, "no": False, "now": iso_z(now)}).first()
    if row is None:
        return None
    binding_id, fill_id = str(row.binding_id), str(row.fill_id)
    if _account(conn, binding_id) != account:
        return None
    bound = binding(conn, binding_id)
    if bound is None or bound.state != "active" or bound.consent != "opted_in":
        return None
    plan = plan_store.live(conn, binding_id, now)
    if plan is None or plan.fill != fill_id or plan.digest != str(row.digest):
        return None
    fill = store.live(conn, binding_id, now)
    if fill is None or fill.fill_id != fill_id or fill.state.get("phase") != "review":
        return None
    if any(fill.pin.get(k) != v for k, v in (expect or {}).items()):
        return None
    claimed = conn.execute(
        text("UPDATE ch_form_link SET used = :yes WHERE link_hash = :h AND used = :no"),
        {"h": hashed, "yes": True, "no": False},
    )
    return fill if claimed.rowcount == 1 else None


def purge(conn: Connection, now: datetime) -> int:
    """Delete the links that are used or past their time; how many."""
    done = conn.execute(
        text("DELETE FROM ch_form_link WHERE used = :yes OR expires_at <= :now"),
        {"yes": True, "now": iso_z(now)},
    )
    return int(done.rowcount)


def live_count(conn: Connection, binding_id: str, now: datetime) -> int:
    """How many unused, unexpired links the binding holds (a test reads this; at most one)."""
    row = conn.execute(
        text(
            "SELECT COUNT(*) AS n FROM ch_form_link "
            "WHERE binding_id = :b AND used = :no AND expires_at > :now"
        ),
        {"b": binding_id, "no": False, "now": iso_z(now)},
    ).one()
    return int(row.n)


__all__ = ["IssuedLink", "LINK_LIFE", "issue", "live_count", "purge", "redeem", "void"]
