"""The one pending form plan of a binding: a row of ``ch_session`` (P2-SITEFORMS-S5; ADR-0037 d5).

``plan_json`` is ``{"kind": "form", "fill": <fill id>, "digest": <64 hex>, "echo_ref": <ref or
null>}``. The plan takes the binding's one plan slot, as the stop-work plan does (``stopwork.store``
is blind to this kind and this module is blind to ``halt``). A ``HALT`` replaces a form plan: the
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
    "SELECT binding_id, plan_json, nonce, expires_at FROM ch_session "
    "WHERE plan_json IS NOT NULL AND used = :no AND expires_at > :now"
)


@dataclass(frozen=True)
class FormPlan:
    """A live, unused plan of kind ``form``. The nonce and the digest are not in ``repr``."""

    binding_id: str
    fill: str
    echo_ref: str | None
    digest: str = field(repr=False)
    nonce: str = field(repr=False)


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
    return FormPlan(binding_id, fill, ref if isinstance(ref, str) else None, digest, str(nonce))


def live(conn: Connection, binding_id: str, now: datetime) -> FormPlan | None:
    """The plan of the binding if it is of kind ``form``, unused and not expired; else ``None``
    (no row, a focus-only row, another kind, a damaged plan, a used, voided or expired one)."""
    row = conn.execute(_ROW, {"b": binding_id}).first()
    if row is None or row.plan_json is None or row.used or as_time(row.expires_at) <= now:
        return None
    return _plan_of(binding_id, row.plan_json, row.nonce)


def live_by_echo(conn: Connection, ref: str, now: datetime) -> FormPlan | None:
    """The live form plan of any binding whose review is the message ``ref`` (a press from
    another sender lands on it). Plans live minutes, so the scan is of a handful of rows."""
    for row in conn.execute(_LIVE_ROWS, {"no": False, "now": iso_z(now)}):
        plan = _plan_of(str(row.binding_id), row.plan_json, row.nonce)
        if plan is not None and plan.echo_ref == ref:
            return plan
    return None


def save(
    conn: Connection, binding_id: str, fill_id: str, digest: str, now: datetime, life: timedelta
) -> FormPlan:
    """Make the review of ``fill_id`` the one plan of the binding: a fresh nonce, no tries, unused,
    expiring ``life`` from ``now``. A plan before it (of any kind) is gone."""
    if not 0 < len(fill_id) <= MAX_FILL_CHARS or _DIGEST.fullmatch(digest) is None:
        raise ValueError("a form plan needs a fill id (at most 40 characters) and a sha-256 digest")
    nonce = new_ulid()
    values: dict[str, Any] = {
        "b": binding_id,
        "plan": dumps({"kind": KIND, "fill": fill_id, "digest": digest, "echo_ref": None}),
        "nonce": nonce,
        "no": False,
        "exp": iso_z(now + life),
    }
    if conn.execute(_ROW, {"b": binding_id}).first() is None:
        conn.execute(
            text(
                "INSERT INTO ch_session (binding_id, plan_json, nonce, attempts, used, expires_at) "
                "VALUES (:b, :plan, :nonce, 0, :no, :exp)"
            ),
            values,
        )
    else:
        conn.execute(
            text(
                "UPDATE ch_session SET plan_json = :plan, nonce = :nonce, attempts = 0, "
                "used = :no, expires_at = :exp WHERE binding_id = :b"
            ),
            values,
        )
    return FormPlan(binding_id, fill_id, None, digest, nonce)


def set_echo_ref(conn: Connection, plan: FormPlan, ref: str) -> None:
    """Record the provider ref of the review (the one message a press may answer)."""
    body = dumps({"kind": KIND, "fill": plan.fill, "digest": plan.digest, "echo_ref": ref})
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


def add_attempt(conn: Connection, plan: FormPlan) -> int:
    """One wrong try on the plan: the tries left, ``0`` when this one voided it."""
    conn.execute(
        text(
            "UPDATE ch_session SET attempts = attempts + 1 "
            "WHERE binding_id = :b AND nonce = :n AND used = :no"
        ),
        {"b": plan.binding_id, "n": plan.nonce, "no": False},
    )
    row = conn.execute(_ROW, {"b": plan.binding_id}).first()
    tried = 0 if row is None else int(row.attempts)
    if tried >= MAX_ATTEMPTS:
        conn.execute(
            text("UPDATE ch_session SET used = :yes WHERE binding_id = :b AND nonce = :n"),
            {"b": plan.binding_id, "n": plan.nonce, "yes": True},
        )
        return 0
    return MAX_ATTEMPTS - tried
