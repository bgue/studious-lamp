"""The one pending form plan of a binding: a row of ``ch_session`` (P2-SITEFORMS-S5; ADR-0037 d5).

``plan_json`` is ``{"kind": "form", "fill": <fill id>, "digest": <64 hex>, "echo_ref": <ref or
null>}``. The plan takes the binding's one plan slot, as the stop-work plan does (``stopwork.store``
is blind to this kind). ``save`` never replaces a stop-work plan that waits (stop wins,
P2-SITEFORMS-S10: the guard is in the statement). A ``HALT`` replaces a form plan: the
fill itself waits, unchanged, and a replaced plan must be re-reviewed (a new ``save``, a new code).

``nonce`` is the version of the plan, fresh on every ``save``; the code and the press id are keyed
by it, so a plan replaced a moment ago confirms nothing. ``attempts`` counts the wrong tries of
this plan; the third voids it (``used``). ``used`` is also set by the confirm (``claim``). The plan
lives as long as the fill's idle limit: ``life`` is passed in, so no setting is read here. It holds
ids and a digest, never an answer, a code or a body.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Final, cast

from sqlalchemy import Connection, text

from tl_core.channels.notify.caps import as_time
from tl_core.channels.stopwork import store as halt_store
from tl_core.util import new_ulid
from tl_core.webhooks.base import iso_z
from tl_core.webhooks.rows import dumps, load_json

KIND: Final = "form"
#: Wrong tries that void a plan.
MAX_ATTEMPTS: Final = 3
MAX_FILL_CHARS: Final = 40
_DIGEST = re.compile(r"[0-9a-f]{64}")

_ROW = text(
    "SELECT plan_json, nonce, attempts, used, expires_at FROM ch_session WHERE binding_id = :b"
)
_LIVE_ROWS = text(
    "SELECT s.binding_id, s.plan_json, s.nonce FROM ch_session s "
    "JOIN cur_channel_binding b ON b.id = s.binding_id "
    "WHERE s.plan_json IS NOT NULL AND s.used = :no AND s.expires_at > :now AND b.adapter = :a"
)


@dataclass(frozen=True)
class FormPlan:
    """A live, unused plan of kind ``form``. The nonce and the digest are not in ``repr``."""

    binding_id: str
    fill: str
    echo_ref: str | None
    digest: str = field(repr=False)
    nonce: str = field(repr=False)
    #: A stop-work of this binding expired unanswered before this review: until when that is
    #: remembered (``stopwork.store``), else ``None``.
    lapsed: str | None = None


#: One statement, so no read is between the check and the write: a live stop-work plan (unused,
#: not expired) keeps the slot. The spaces go first: Postgres prints JSON with them.
_SAVE = text(
    "INSERT INTO ch_session (binding_id, plan_json, nonce, attempts, used, expires_at) "
    "VALUES (:b, :plan, :nonce, 0, :no, :exp) "
    "ON CONFLICT (binding_id) DO UPDATE SET plan_json = excluded.plan_json, "
    "nonce = excluded.nonce, attempts = 0, used = excluded.used, "
    "expires_at = excluded.expires_at "
    "WHERE NOT (ch_session.plan_json IS NOT NULL AND ch_session.used = :no "
    "AND ch_session.expires_at > :now "
    "AND REPLACE(CAST(ch_session.plan_json AS TEXT), ' ', '') LIKE :halt)"
)


def _plan_of(binding_id: str, plan_json: Any, nonce: Any) -> FormPlan | None:
    try:
        loaded: Any = load_json(plan_json)
    except ValueError:
        return None
    if not isinstance(loaded, dict):
        return None
    body = cast("dict[str, Any]", loaded)
    fill, digest, ref = body.get("fill"), body.get("digest"), body.get("echo_ref")
    if body.get("kind") != KIND or nonce is None:
        return None
    if not isinstance(fill, str) or not 0 < len(fill) <= MAX_FILL_CHARS:
        return None
    if not isinstance(digest, str) or _DIGEST.fullmatch(digest) is None:
        return None
    echo = ref if isinstance(ref, str) else None
    mark = body.get("lapsed")
    carried = mark if isinstance(mark, str) else None
    return FormPlan(binding_id, fill, echo, digest, str(nonce), carried)


def live(conn: Connection, binding_id: str, now: datetime) -> FormPlan | None:
    """The plan of the binding if it is of kind ``form``, unused and not expired; else ``None``
    (no row, a focus-only row, another kind, a damaged plan, a used, voided or expired one)."""
    row = conn.execute(_ROW, {"b": binding_id}).first()
    if row is None or row.plan_json is None or row.used or as_time(row.expires_at) <= now:
        return None
    return _plan_of(binding_id, row.plan_json, row.nonce)


def foreign_echo(conn: Connection, adapter: str, binding_id: str, ref: str, now: datetime) -> bool:
    """Whether ``ref`` is the recorded review message of a live form plan of ANOTHER binding on the
    same ``adapter``. A yes or no and nothing else: the plan, its owner and its counters are never
    returned or touched. The sender who pressed uses it to count a wrong try on its own binding."""
    if not ref:
        return False
    for row in conn.execute(_LIVE_ROWS, {"no": False, "now": iso_z(now), "a": adapter}):
        if str(row.binding_id) == binding_id:
            continue
        plan = _plan_of(str(row.binding_id), row.plan_json, row.nonce)
        if plan is not None and plan.echo_ref == ref:
            return True
    return False


def save(
    conn: Connection, binding_id: str, fill_id: str, digest: str, now: datetime, life: timedelta
) -> FormPlan | None:
    """Make the review of ``fill_id`` the one plan of the binding: a fresh nonce, no tries, unused,
    expiring ``life`` from ``now``. A plan before it is gone, except a stop-work plan that still
    waits: then nothing is written and the answer is ``None``."""
    if not 0 < len(fill_id) <= MAX_FILL_CHARS or _DIGEST.fullmatch(digest) is None:
        raise ValueError("a form plan needs a fill id (at most 40 characters) and a sha-256 digest")
    nonce = new_ulid()
    lapsed = halt_store.lapsed_until(conn, binding_id, now)
    done = conn.execute(
        _SAVE,
        {
            "b": binding_id,
            "plan": _body(fill_id, digest, None, lapsed),
            "nonce": nonce,
            "no": False,
            "exp": iso_z(now + life),
            "now": iso_z(now),
            "halt": '%"kind":"halt"%',
        },
    )
    if done.rowcount != 1:
        return None
    return FormPlan(binding_id, fill_id, None, digest, nonce, lapsed)


def _body(fill_id: str, digest: str, ref: str | None, lapsed: str | None) -> str:
    body: dict[str, Any] = {"kind": KIND, "fill": fill_id, "digest": digest, "echo_ref": ref}
    if lapsed is not None:
        body["lapsed"] = lapsed
    return dumps(body)


def set_echo_ref(conn: Connection, plan: FormPlan, ref: str) -> None:
    """Record the provider ref of the review (the one message a press may answer)."""
    body = _body(plan.fill, plan.digest, ref, plan.lapsed)
    conn.execute(
        text("UPDATE ch_session SET plan_json = :plan WHERE binding_id = :b AND nonce = :n"),
        {"b": plan.binding_id, "plan": body, "n": plan.nonce},
    )


def claim(conn: Connection, plan: FormPlan, now: datetime) -> bool:
    """Mark the plan used, once: true for the one caller whose ``plan`` is still the row's."""
    done = conn.execute(
        text(
            "UPDATE ch_session SET used = :yes WHERE binding_id = :b AND nonce = :n "
            "AND used = :no AND plan_json IS NOT NULL AND expires_at > :now"
        ),
        {"b": plan.binding_id, "n": plan.nonce, "yes": True, "no": False, "now": iso_z(now)},
    )
    return done.rowcount == 1


def release(conn: Connection, plan: FormPlan) -> None:
    """Give a claimed plan back for a new review: unused again under a new nonce, so the code of
    the review that was claimed confirms nothing. A plan that was replaced meanwhile is left."""
    conn.execute(
        text(
            "UPDATE ch_session SET used = :no, nonce = :new, attempts = 0 "
            "WHERE binding_id = :b AND nonce = :n"
        ),
        {"b": plan.binding_id, "n": plan.nonce, "new": new_ulid(), "no": False},
    )


def charge(conn: Connection, plan: FormPlan) -> int | None:
    """Charge one try BEFORE the code is checked: the tries used so far including this one, or
    ``None`` when nothing was charged (the plan is used, replaced or already at the cap).

    The one conditional ``UPDATE`` takes the row's lock, so concurrent guesses on a plan queue
    behind each other and each sees the count the one before left: a burst of wrong guesses is
    charged at most ``MAX_ATTEMPTS`` times, on SQLite and on Postgres alike. A right guess gives
    its try back with ``refund`` in the same transaction, while the lock is still held."""
    done = conn.execute(
        text(
            "UPDATE ch_session SET attempts = attempts + 1 "
            "WHERE binding_id = :b AND nonce = :n AND used = :no AND attempts < :cap"
        ),
        {"b": plan.binding_id, "n": plan.nonce, "no": False, "cap": MAX_ATTEMPTS},
    )
    if done.rowcount != 1:
        return None
    row = conn.execute(_ROW, {"b": plan.binding_id}).first()
    return None if row is None else int(row.attempts)


def refund(conn: Connection, plan: FormPlan) -> None:
    """Give back the try ``charge`` took (the code was right)."""
    conn.execute(
        text(
            "UPDATE ch_session SET attempts = attempts - 1 "
            "WHERE binding_id = :b AND nonce = :n AND attempts > 0"
        ),
        {"b": plan.binding_id, "n": plan.nonce},
    )


def void(conn: Connection, plan: FormPlan) -> None:
    """The cap was reached: the plan confirms nothing more."""
    conn.execute(
        text("UPDATE ch_session SET used = :yes WHERE binding_id = :b AND nonce = :n"),
        {"b": plan.binding_id, "n": plan.nonce, "yes": True},
    )


def blank(conn: Connection, binding_id: str) -> None:
    """The fill is gone (dropped, sent or purged): its plan keeps no fill id and no digest. The row
    stays a used plan of kind ``form``, so nothing confirms it; a stop-work plan is not touched."""
    row = conn.execute(_ROW, {"b": binding_id}).first()
    if row is None or row.plan_json is None or row.nonce is None:
        return
    try:
        loaded: Any = load_json(row.plan_json)
    except ValueError:
        return
    if not isinstance(loaded, dict) or cast("dict[str, Any]", loaded).get("kind") != KIND:
        return
    mark = cast("dict[str, Any]", loaded).get("lapsed")
    conn.execute(
        text(
            "UPDATE ch_session SET plan_json = :plan, nonce = :mark, used = :yes "
            "WHERE binding_id = :b AND nonce = :n"  # this plan only, never one saved since
        ),
        {
            "b": binding_id,
            "n": row.nonce,
            "plan": dumps({"kind": KIND}),
            "mark": f"lapsed:{mark}" if isinstance(mark, str) else None,
            "yes": True,
        },
    )
