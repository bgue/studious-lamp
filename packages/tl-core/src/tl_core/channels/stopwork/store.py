"""The one pending stop-work plan of a binding: a row of ``ch_session`` (README D8; Sec-16).

``plan_json`` is ``{"kind": "halt", "permits": [id, ...], "echo_ref": <provider ref or null>}``. A
row that holds a plan owns its ``expires_at`` (ten minutes after the ``HALT``; the focus code of S4
moves only ``record_id`` then). ``nonce`` is the version of the plan, a fresh id on every ``HALT``
(it is never sent to anyone): a confirm claims the plan it read, so a plan replaced a moment
earlier is never confirmed by a stale read. ``used`` is set by the confirm, the decline, a
replacement that sent nothing and an echo that could not be sent; a used plan confirms nothing.
Operational state only: it holds ids, never a message body or an address.

Stop wins (P2-SITEFORMS-S10): while a plan waits, no other kind of plan takes the slot
(``formplan.store.save`` refuses it in its own statement). One that expired unanswered leaves a
marker (``lapse``: the nonce ``lapsed`` and no plan), so the next ``Y`` is answered "nothing to
stop" and is never taken for a form answer.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final, cast

from sqlalchemy import Connection, text

from tl_core.channels.notify.caps import as_time
from tl_core.channels.notify.templates import HALT_ECHO
from tl_core.util import new_ulid
from tl_core.webhooks.base import iso_z
from tl_core.webhooks.rows import dumps, load_json

KIND: Final = "halt"
#: How long a plan lives (the decision envelope's default; ADR note).
PLAN_MINUTES: Final = 10
#: How long the marker of a plan that expired unanswered waits for the late ``Y``.
LAPSED_HOURS: Final = 24
_LAPSED: Final = "lapsed"
#: ``ch_notice.record_key`` of an echo that was only asked again: not one of the hour's echoes.
_ASKED_AGAIN: Final = "asked-again"

_ROW = text("SELECT plan_json, nonce, used, expires_at FROM ch_session WHERE binding_id = :b")


@dataclass(frozen=True)
class Plan:
    """A live, unused plan of kind ``halt``."""

    permits: tuple[str, ...]
    echo_ref: str | None
    nonce: str


def live_plan(conn: Connection, binding_id: str, now: datetime) -> Plan | None:
    """The plan of the binding if it is of kind ``halt``, unused and not expired; else ``None``
    (no row, a focus-only row, another kind, a damaged plan, a used or an expired one alike)."""
    row = conn.execute(_ROW, {"b": binding_id}).first()
    if row is None or row.plan_json is None or row.used or row.nonce is None:
        return None
    if as_time(row.expires_at) <= now:
        return None
    try:
        loaded: Any = load_json(row.plan_json)
    except ValueError:
        return None
    if not isinstance(loaded, dict):
        return None
    body = cast("dict[str, Any]", loaded)
    if body.get("kind") != KIND:
        return None
    permits: Any = body.get("permits")
    ref: Any = body.get("echo_ref")
    if not isinstance(permits, list) or not permits:
        return None
    ids = tuple(str(p) for p in cast("list[Any]", permits))
    return Plan(ids, ref if isinstance(ref, str) else None, str(row.nonce))


def save(conn: Connection, binding_id: str, permits: list[str], now: datetime) -> None:
    """Make ``permits`` the one plan of the binding (a plan before it is gone with its echo ref)."""
    body = dumps({"kind": KIND, "permits": permits, "echo_ref": None})
    values: dict[str, Any] = {
        "b": binding_id,
        "plan": body,
        "nonce": new_ulid(),
        "no": False,
        "exp": iso_z(now + timedelta(minutes=PLAN_MINUTES)),
    }
    held = conn.execute(_ROW, {"b": binding_id}).first()
    if held is None:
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


def set_echo_ref(conn: Connection, binding_id: str, plan: Plan, ref: str) -> None:
    """Record the provider ref of the echo (the one message a press may answer)."""
    body = dumps({"kind": KIND, "permits": list(plan.permits), "echo_ref": ref})
    conn.execute(
        text("UPDATE ch_session SET plan_json = :plan WHERE binding_id = :b AND nonce = :n"),
        {"b": binding_id, "plan": body, "n": plan.nonce},
    )


def echoes_since(conn: Connection, binding_id: str, since: datetime) -> int:
    """How many stop-work echoes the binding was sent since ``since`` (rows of ``ch_notice``)."""
    stamp = since.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
    found = conn.execute(
        text(
            "SELECT COUNT(*) FROM ch_notice WHERE binding_id = :b AND created_at >= :s "
            "AND state = 'sent' AND template_id = :e AND record_key <> :again"
        ),
        {"b": binding_id, "s": stamp, "e": HALT_ECHO, "again": _ASKED_AGAIN},
    ).scalar_one()
    return int(found)


def claim(conn: Connection, binding_id: str, plan: Plan, now: datetime) -> bool:
    """Mark the plan used, once: true for the one caller whose ``plan`` is still the row's."""
    done = conn.execute(
        text(
            "UPDATE ch_session SET used = :yes WHERE binding_id = :b AND nonce = :n "
            "AND used = :no AND plan_json IS NOT NULL AND expires_at > :now"
        ),
        {"b": binding_id, "n": plan.nonce, "yes": True, "no": False, "now": iso_z(now)},
    )
    return done.rowcount == 1


def echo_ids(conn: Connection, binding_id: str) -> set[str]:
    """The notice ids of the stop-work echoes the binding was ever sent."""
    found = conn.execute(
        text("SELECT notice_id FROM ch_notice WHERE binding_id = :b AND template_id = :e"),
        {"b": binding_id, "e": HALT_ECHO},
    )
    return {str(r.notice_id) for r in found}


def mark_asked_again(conn: Connection, binding_id: str, before: set[str]) -> None:
    """The echoes made since ``before`` only repeated a waiting question: they do not count toward
    the hour's cap, so asking again never gets a later ``HALT`` refused."""
    for notice_id in echo_ids(conn, binding_id) - before:
        conn.execute(
            text("UPDATE ch_notice SET record_key = :again WHERE notice_id = :n"),
            {"n": notice_id, "again": _ASKED_AGAIN},
        )


def lapse(conn: Connection, now: datetime) -> None:
    """Turn every plan that expired unanswered into its marker (before the session rows are
    pruned): no plan, no focus, the nonce ``lapsed``, for ``LAPSED_HOURS``."""
    rows = conn.execute(
        text(
            "SELECT binding_id, plan_json FROM ch_session "
            "WHERE plan_json IS NOT NULL AND used = :no AND expires_at <= :now"
        ),
        {"no": False, "now": iso_z(now)},
    ).all()
    for row in rows:
        if _body(row.plan_json).get("kind") != KIND:
            continue
        conn.execute(
            text(
                "UPDATE ch_session SET plan_json = NULL, record_id = NULL, nonce = :m, "
                "expires_at = :exp WHERE binding_id = :b"
            ),
            {
                "b": row.binding_id,
                "m": _LAPSED,
                "exp": iso_z(now + timedelta(hours=LAPSED_HOURS)),
            },
        )


def lapsed(conn: Connection, binding_id: str) -> bool:
    """Whether a stop-work of the binding expired and no ``Y`` has been answered since."""
    row = conn.execute(_ROW, {"b": binding_id}).first()
    if row is None:
        return False
    if row.plan_json is None:
        return row.nonce == _LAPSED
    return _body(row.plan_json).get(_LAPSED) is True  # carried by a form plan made since


def clear_lapsed(conn: Connection, binding_id: str) -> None:
    """The late ``Y`` was answered: forget the expired stop-work."""
    if not lapsed(conn, binding_id):
        return
    row = conn.execute(_ROW, {"b": binding_id}).one()
    body = None
    if row.plan_json is not None:
        body = dumps({k: v for k, v in _body(row.plan_json).items() if k != _LAPSED})
    conn.execute(
        text(
            "UPDATE ch_session SET plan_json = :plan, "
            "nonce = CASE WHEN nonce = :m THEN NULL ELSE nonce END WHERE binding_id = :b"
        ),
        {"b": binding_id, "plan": body, "m": _LAPSED},
    )


def _body(plan_json: Any) -> dict[str, Any]:
    try:
        loaded: Any = load_json(plan_json)
    except ValueError:
        return {}
    return cast("dict[str, Any]", loaded) if isinstance(loaded, dict) else {}
