"""The one form a binding is filling by message: a row of ``ch_form_fill`` (P2-SITEFORMS-S6;
ADR-0037 d2; design 5.4).

Operational, never an event. The answers are record text: they live in ``answers_json`` and nowhere
else (not in ``state_json``, ``target_json``, ``ch_session``, a log line, an error text or a
``repr``: :class:`Fill` keeps every column that could hold one out of its ``repr``). The row is not
in ``ch_session``: ``session.prune`` deletes any expired session row on every receive, and the fill
has its own idle limit. One row per binding: ``create`` inserts only when none exists.

A fill is idle when ``touched_at`` is ``idle`` minutes or more behind ``now`` (the boundary is
expired). ``HALT`` and every read leave ``touched_at`` alone; only an answer or a verb of the fill
moves it (``save``).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Final, Literal, cast

from sqlalchemy import Connection, text

from tl_core.channels.formfill import limits
from tl_core.channels.formfill.catalog import ListedForm
from tl_core.channels.formplan import store as plan_store
from tl_core.channels.notify.caps import as_time
from tl_core.channels.notify.templates import FORM_LIST
from tl_core.channels.stopwork import store as halt_store
from tl_core.util import new_ulid
from tl_core.webhooks.base import iso_z
from tl_core.webhooks.rows import dumps, load_json

#: The platform default of ``forms.message.idle_minutes``; a caller that passes no limit gets the
#: setting (``limits.idle_minutes``), so ``receive`` and the handlers read the same number.
FILL_IDLE_MINUTES: Final = 30
MAX_LIST: Final = 5
MAX_ANSWERS_CHARS: Final = 8000

State = Literal["none", "live", "expired"]
#: The only keys of ``target_json`` (S7 fills them): where the confirm sends the form, never a fixed
#: argument. ``_context`` and ``fixed_args`` of a binding are dropped, whoever passes them (D26).
TARGET_KEYS: Final = frozenset(
    {"mode", "kind", "stage", "record_id", "command", "expected_version"}
)

_ROW = text(
    "SELECT binding_id, fill_id, template_pin_json, target_json, state_json, answers_json, "
    "started_at, touched_at, nonce FROM ch_form_fill WHERE binding_id = :b"
)


@dataclass(frozen=True)
class Fill:
    """A live fill. Everything that could hold record text or a target is out of ``repr``."""

    binding_id: str
    fill_id: str
    pin: dict[str, Any] = field(repr=False)
    target: dict[str, Any] = field(repr=False)
    state: dict[str, Any] = field(repr=False)
    answers: list[dict[str, Any]] = field(repr=False)
    started_at: datetime
    touched_at: datetime
    nonce: str = field(repr=False)


def _dict(value: Any) -> dict[str, Any] | None:
    try:
        loaded: Any = load_json(value)
    except ValueError:
        return None
    return cast("dict[str, Any]", loaded) if isinstance(loaded, dict) else None


def _list(value: Any) -> list[dict[str, Any]] | None:
    try:
        loaded: Any = load_json(value)
    except ValueError:
        return None
    if not isinstance(loaded, list):
        return None
    items = cast("list[Any]", loaded)
    if not all(isinstance(i, dict) for i in items):
        return None
    return cast("list[dict[str, Any]]", items)


def _idle(touched: Any, now: datetime, minutes: int) -> bool:
    return as_time(touched) + timedelta(minutes=minutes) <= now


def state(conn: Connection, binding_id: str, now: datetime, minutes: int | None = None) -> State:
    """``none`` (no row), ``live`` or ``expired`` (idle ``minutes`` or more; ``None``: the setting
    ``forms.message.idle_minutes``). Reads only."""
    row = conn.execute(_ROW, {"b": binding_id}).first()
    if row is None:
        return "none"
    wait = limits.idle_minutes(conn) if minutes is None else minutes
    return "expired" if _idle(row.touched_at, now, wait) else "live"


def live(
    conn: Connection, binding_id: str, now: datetime, minutes: int | None = None
) -> Fill | None:
    """The fill of the binding if it is not idle and its columns decode; else ``None``."""
    row = conn.execute(_ROW, {"b": binding_id}).first()
    if row is None:
        return None
    wait = limits.idle_minutes(conn) if minutes is None else minutes
    if _idle(row.touched_at, now, wait):
        return None
    pin, target, st = _dict(row.template_pin_json), _dict(row.target_json), _dict(row.state_json)
    answers = _list(row.answers_json)
    if pin is None or target is None or st is None or answers is None:
        return None
    return Fill(
        str(row.binding_id),
        str(row.fill_id),
        pin,
        target,
        st,
        answers,
        as_time(row.started_at),
        as_time(row.touched_at),
        str(row.nonce),
    )


def fits(answers: list[dict[str, Any]]) -> bool:
    """Whether ``answers`` serialise within ``MAX_ANSWERS_CHARS``."""
    return len(dumps(answers)) <= MAX_ANSWERS_CHARS


def create(
    conn: Connection,
    binding_id: str,
    pin: dict[str, Any],
    target: dict[str, Any],
    st: dict[str, Any],
    answers: list[dict[str, Any]],
    now: datetime,
) -> Fill | None:
    """Start a fill: a new fill id and nonce. ``None`` when the binding already has a row (a second
    ``FILL`` never replaces one)."""
    fill_id, nonce, stamp = new_ulid(), new_ulid(), iso_z(now)
    done = conn.execute(
        text(
            "INSERT INTO ch_form_fill (binding_id, fill_id, template_pin_json, target_json, "
            "state_json, answers_json, started_at, touched_at, nonce) "
            "VALUES (:b, :f, :pin, :target, :st, :ans, :t, :t, :n) "
            "ON CONFLICT (binding_id) DO NOTHING"
        ),
        {
            "b": binding_id,
            "f": fill_id,
            "pin": dumps(pin),
            "target": dumps({k: v for k, v in target.items() if k in TARGET_KEYS}),
            "st": dumps(st),
            "ans": dumps(answers),
            "t": stamp,
            "n": nonce,
        },
    )
    if done.rowcount != 1:
        return None
    kept = {k: v for k, v in target.items() if k in TARGET_KEYS}
    return Fill(binding_id, fill_id, pin, kept, st, answers, now, now, nonce)


def save(
    conn: Connection,
    fill: Fill,
    st: dict[str, Any],
    answers: list[dict[str, Any]],
    now: datetime,
) -> bool:
    """Write the runner's place and the answers and touch the fill: true when this fill's row was
    updated (it is the same fill, not one made after it)."""
    done = conn.execute(
        text(
            "UPDATE ch_form_fill SET state_json = :st, answers_json = :ans, touched_at = :t "
            "WHERE binding_id = :b AND fill_id = :f AND nonce = :n"
        ),
        {
            "b": fill.binding_id,
            "f": fill.fill_id,
            "n": fill.nonce,
            "st": dumps(st),
            "ans": dumps(answers),
            "t": iso_z(now),
        },
    )
    return done.rowcount == 1


def delete(conn: Connection, binding_id: str) -> bool:
    """Drop the binding's fill and its answers, and blank the plan of its review; whether there
    was a fill."""
    plan_store.blank(conn, binding_id)
    done = conn.execute(text("DELETE FROM ch_form_fill WHERE binding_id = :b"), {"b": binding_id})
    return done.rowcount > 0


_PURGED = (
    "FROM ch_form_fill WHERE touched_at <= :idle OR started_at <= :old "
    "OR binding_id NOT IN (SELECT id FROM cur_channel_binding "
    "WHERE state = 'active' AND consent = 'opted_in')"
)


def _purge_args(now: datetime, minutes: int, retention_days: int) -> dict[str, str]:
    return {
        "idle": iso_z(now - timedelta(minutes=minutes)),
        "old": iso_z(now - timedelta(days=retention_days)),
    }


def purgeable(conn: Connection, now: datetime, minutes: int, retention_days: int) -> list[str]:
    """The bindings whose fill :func:`purge` would delete now."""
    args = _purge_args(now, minutes, retention_days)
    return [str(r.binding_id) for r in conn.execute(text(f"SELECT binding_id {_PURGED}"), args)]


def purge(conn: Connection, now: datetime, minutes: int, retention_days: int) -> int:
    """Delete the rows idle ``minutes`` or more, the rows older than ``retention_days``, and the
    rows of a binding that is not ``active`` and ``opted_in``; how many. Nobody is told here, so
    each such binding's focus is cleared with its fill (P2-SITEFORMS-S10): the next words, meant
    for the form, are not posted to a thread."""
    halt_store.lapse(conn, now)  # an expired stop-work becomes its marker first
    gone = purgeable(conn, now, minutes, retention_days)
    for binding_id in gone:
        halt_store.clear_focus(conn, binding_id, now)
        delete(conn, binding_id)
    return len(gone)


def mark_list(conn: Connection, binding_id: str, marks: list[str]) -> None:
    """Remember what the numbers of the list just sent meant: hashes of its rows, on the list's own
    ``ch_notice`` row (every earlier list is marked, so the unmarked one is the new one)."""
    conn.execute(
        text(
            "UPDATE ch_notice SET record_key = :m "
            "WHERE binding_id = :b AND template_id = :t AND record_key = ''"
        ),
        {"b": binding_id, "t": FORM_LIST, "m": ",".join(marks)},
    )


def listed_marks(conn: Connection, binding_id: str) -> list[str] | None:
    """The marks of the last list the binding was sent, or ``None`` when it was never sent one."""
    found = conn.execute(
        text(
            "SELECT record_key FROM ch_notice WHERE binding_id = :b AND template_id = :t "
            "AND record_key <> '' ORDER BY created_at DESC, notice_id DESC LIMIT 1"
        ),
        {"b": binding_id, "t": FORM_LIST},
    ).scalar_one_or_none()
    return None if found is None else str(found).split(",")


def mark_of(row: ListedForm) -> str:
    """Which row this is (project, code, key), as a short hash: the due time may move."""
    named = "\x00".join((row.scope or "", row.code, row.key or ""))
    return hashlib.sha256(named.encode()).hexdigest()[:16]
