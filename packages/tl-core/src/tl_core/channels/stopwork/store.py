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
marker (``lapse``: the nonce ``lapsed:<until>`` and no plan), so the next ``Y`` is answered
"nothing to stop" and is never taken for a form answer. ``<until>`` is fixed from the plan's own
expiry, whatever later moves the row's ``expires_at``.

An empty ``record_id`` is a focus the purge cleared (``clear_focus``): no step here loses it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final, cast

from sqlalchemy import Connection, text

from tl_core.channels.notify import caps
from tl_core.channels.notify.caps import as_time
from tl_core.channels.notify.templates import HALT_ECHO
from tl_core.settings.resolver import value_of
from tl_core.util import new_ulid
from tl_core.webhooks.base import iso_z
from tl_core.webhooks.rows import dumps, load_json

KIND: Final = "halt"
#: How long a plan lives (the decision envelope's default; ADR note).
PLAN_MINUTES: Final = 10
#: How long after its expiry an unanswered plan is remembered for the late ``Y``.
LAPSED_HOURS: Final = 24
#: The marker: the nonce of a row without a plan, and the key a form plan carries it under.
_LAPSED: Final = "lapsed"
_MARK: Final = f"{_LAPSED}:"
_REPLY_HOURS: Final = "channel.reply_max_hours"

#: In SQL, a row holding a stop-work plan that still waits for its answer (binds ``:no``, ``:now``
#: and ``:halt``, which is :data:`WAITING_LIKE`). The spaces go first: Postgres prints JSON with
#: them. Every statement that would replace a row's plan of another owner carries its negation.
WAITING_SQL: Final = (
    "(ch_session.plan_json IS NOT NULL AND ch_session.used = :no "
    "AND ch_session.expires_at > :now "
    "AND REPLACE(CAST(ch_session.plan_json AS TEXT), ' ', '') LIKE :halt)"
)
WAITING_LIKE: Final = f'%"kind":"{KIND}"%'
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
        {"b": binding_id, "s": stamp, "e": HALT_ECHO, "again": caps.ASKED_AGAIN},
    ).scalar_one()
    return int(found)


def claim(conn: Connection, binding_id: str, plan: Plan, now: datetime) -> bool:
    """Mark the plan used, once: true for the one caller whose ``plan`` is still the row's."""
    done = conn.execute(
        text(
            # an answered plan on a cleared focus: the plan goes, the clearing stays its window
            "UPDATE ch_session SET used = :yes, "
            "plan_json = CASE WHEN record_id = '' THEN NULL ELSE plan_json END, "
            "expires_at = CASE WHEN record_id = '' THEN :keep ELSE expires_at END "
            "WHERE binding_id = :b AND nonce = :n "
            "AND used = :no AND plan_json IS NOT NULL AND expires_at > :now"
        ),
        {
            "b": binding_id,
            "n": plan.nonce,
            "yes": True,
            "no": False,
            "now": iso_z(now),
            "keep": _window(conn, now),
        },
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
            {"n": notice_id, "again": caps.ASKED_AGAIN},
        )


def _window(conn: Connection, now: datetime) -> str:
    """Until when a focus set now lasts (``channel.reply_max_hours``)."""
    return iso_z(now + timedelta(hours=int(value_of(conn, _REPLY_HOURS))))


def lapse(conn: Connection, now: datetime) -> None:
    """Turn every plan that expired unanswered into its marker (before the session rows are
    pruned): no plan and no focus but a cleared one, which keeps its window."""
    rows = conn.execute(
        text(
            "SELECT binding_id, plan_json, nonce, record_id, expires_at FROM ch_session "
            "WHERE plan_json IS NOT NULL AND used = :no AND expires_at <= :now"
        ),
        {"no": False, "now": iso_z(now)},
    ).all()
    for row in rows:
        if _body(row.plan_json).get("kind") != KIND:
            continue
        until = iso_z(as_time(row.expires_at) + timedelta(hours=LAPSED_HOURS))
        kept = max(until, _window(conn, now)) if row.record_id == "" else until
        conn.execute(
            text(
                "UPDATE ch_session SET plan_json = NULL, nonce = :m, expires_at = :exp, "
                "record_id = CASE WHEN record_id = '' THEN '' ELSE NULL END "
                "WHERE binding_id = :b AND nonce = :n AND used = :no AND expires_at <= :now"
            ),
            {
                "b": row.binding_id,
                "n": row.nonce,
                "m": _MARK + until,
                "exp": kept,
                "no": False,
                "now": iso_z(now),
            },
        )


def _marked(row: Any) -> str | None:
    """Until when the row remembers an expired stop-work (the stored text), else ``None``."""
    if row is None:
        return None
    if row.nonce is not None and str(row.nonce).startswith(_MARK):
        return str(row.nonce).removeprefix(_MARK)
    carried = None if row.plan_json is None else _body(row.plan_json).get(_LAPSED)
    return carried if isinstance(carried, str) else None


def lapsed_until(conn: Connection, binding_id: str, now: datetime) -> str | None:
    """Until when an expired, unanswered stop-work of the binding is remembered; ``None`` when
    there is none (or no longer)."""
    until = _marked(conn.execute(_ROW, {"b": binding_id}).first())
    return until if until is not None and as_time(until) > now else None


def lapsed(conn: Connection, binding_id: str, now: datetime) -> bool:
    return lapsed_until(conn, binding_id, now) is not None


def clear_lapsed(conn: Connection, binding_id: str, now: datetime) -> None:
    """The late ``Y`` (or a ``NO``) was answered: forget the expired stop-work."""
    if not lapsed(conn, binding_id, now):
        return
    row = conn.execute(_ROW, {"b": binding_id}).one()
    if str(row.nonce).startswith(_MARK):
        nonce, body = None, row.plan_json and dumps(_body(row.plan_json))
    else:  # carried by a form plan
        nonce = row.nonce
        body = dumps({k: v for k, v in _body(row.plan_json).items() if k != _LAPSED})
    conn.execute(
        text(
            "UPDATE ch_session SET plan_json = :plan, nonce = :new "
            "WHERE binding_id = :b AND nonce = :n"
        ),
        {"b": binding_id, "plan": body, "new": nonce, "n": row.nonce},
    )


def clear_focus(conn: Connection, binding_id: str, now: datetime) -> None:
    """Leave the binding with no focus, newer than any notice, for the reply window. A plan that
    waits for no answer is dropped first, so its expiry cannot prune the clearing with it; a
    waiting stop-work keeps its plan and its expiry."""
    until = lapsed_until(conn, binding_id, now)
    done = conn.execute(
        text(
            "INSERT INTO ch_session (binding_id, record_id, nonce, attempts, used, expires_at) "
            "VALUES (:b, '', :n, 0, :no, :exp) "
            "ON CONFLICT (binding_id) DO UPDATE SET record_id = '', plan_json = NULL, "
            "nonce = excluded.nonce, attempts = 0, used = excluded.used, "
            f"expires_at = excluded.expires_at WHERE NOT {WAITING_SQL}"
        ),
        {
            "b": binding_id,
            "n": None if until is None else _MARK + until,
            "no": False,
            "exp": _window(conn, now),
            "now": iso_z(now),
            "halt": WAITING_LIKE,
        },
    )
    if done.rowcount != 1:  # a stop-work waits: only the focus is cleared
        conn.execute(
            text("UPDATE ch_session SET record_id = '' WHERE binding_id = :b"), {"b": binding_id}
        )


def _body(plan_json: Any) -> dict[str, Any]:
    try:
        loaded: Any = load_json(plan_json)
    except ValueError:
        return {}
    return cast("dict[str, Any]", loaded) if isinstance(loaded, dict) else {}
