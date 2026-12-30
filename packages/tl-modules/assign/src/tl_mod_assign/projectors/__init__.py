"""AssignmentProjector: ``Assignment.Offered`` and the events after it.

``Record.Created`` makes the envelope row (``RecordProjector``); ``Assignment.Offered`` follows in
the same append and makes this module's row plus one ``cur_assign_assignment_line`` row for each
line of the offer (line numbers from 1, in order). The workflow state is the envelope ``status``.
``Accepted``, ``Done`` and ``Confirmed`` store who and when, ``OnTheWay`` and ``OnSite`` when;
``Cancelled``, ``Declined`` and ``Missed`` store the reason. ``Countered`` stores the proposed
window; ``CounterAnswered`` clears it and, when accepted, makes it the window and stamps the
accept.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import Connection, text
from tl_core.ledger import Event, iso_utc
from tl_schema.ddl_loader import statements

from tl_mod_assign.names import (
    ASSIGNMENT_ACCEPTED,
    ASSIGNMENT_CANCELLED,
    ASSIGNMENT_CONFIRMED,
    ASSIGNMENT_COUNTER_ANSWERED,
    ASSIGNMENT_COUNTERED,
    ASSIGNMENT_DECLINED,
    ASSIGNMENT_DONE,
    ASSIGNMENT_EVENTS,
    ASSIGNMENT_MISSED,
    ASSIGNMENT_OFFERED,
    ASSIGNMENT_ON_SITE,
    ASSIGNMENT_ON_THE_WAY,
    ASSIGNMENT_TABLE,
    ASSIGNMENT_VIEW,
    LINE_TABLE,
    PERSON,
)

_TOUCH_SQL = text(
    "UPDATE cur_core_record SET version = :version, last_seq = :last_seq, updated_at = :stamp "
    "WHERE id = :id"
)
_INSERT = text(
    f"INSERT INTO {ASSIGNMENT_TABLE} (id, scope, traveler_id, assignee_kind, assignee_id, "
    "window_start, window_end, shift, place, location_ref, offered_by, reassigned_from, "
    "last_seq) VALUES (:id, "
    ":scope, :traveler_id, :assignee_kind, :assignee_id, :window_start, :window_end, :shift, "
    ":place, :location_ref, :offered_by, :reassigned_from, :last_seq)"
)
_INSERT_LINE = text(
    f"INSERT INTO {LINE_TABLE} (assignment_id, line_no, kind, traveler_id, step_key, text, qty, "
    "unit) VALUES (:assignment_id, :line_no, :kind, :traveler_id, :step_key, :text, :qty, :unit)"
)
_ACCEPT = text(
    f"UPDATE {ASSIGNMENT_TABLE} SET accepted_at = :at, last_seq = :last_seq WHERE id = :id"
)
_DONE = text(f"UPDATE {ASSIGNMENT_TABLE} SET done_at = :at, last_seq = :last_seq WHERE id = :id")
_ON_THE_WAY = text(
    f"UPDATE {ASSIGNMENT_TABLE} SET on_the_way_at = :at, last_seq = :last_seq WHERE id = :id"
)
_ON_SITE = text(
    f"UPDATE {ASSIGNMENT_TABLE} SET on_site_at = :at, last_seq = :last_seq WHERE id = :id"
)
_MISSED = text(
    f"UPDATE {ASSIGNMENT_TABLE} SET missed_reason = :reason, last_seq = :last_seq WHERE id = :id"
)
_CONFIRM = text(
    f"UPDATE {ASSIGNMENT_TABLE} SET confirmed_by = :by, confirmed_at = :at, "
    "last_seq = :last_seq WHERE id = :id"
)
_CANCEL = text(
    f"UPDATE {ASSIGNMENT_TABLE} SET cancel_reason = :reason, last_seq = :last_seq WHERE id = :id"
)
_DECLINE = text(
    f"UPDATE {ASSIGNMENT_TABLE} SET decline_reason = :reason, last_seq = :last_seq WHERE id = :id"
)
_COUNTER = text(
    f"UPDATE {ASSIGNMENT_TABLE} SET counter_start = :start, counter_end = :end, "
    "counter_shift = :shift, counter_reason = :reason, last_seq = :last_seq WHERE id = :id"
)
_CLEAR = (
    "counter_start = NULL, counter_end = NULL, counter_shift = NULL, counter_reason = NULL, "
    "last_seq = :last_seq WHERE id = :id"
)
_COUNTER_ACCEPTED = text(
    f"UPDATE {ASSIGNMENT_TABLE} SET window_start = :start, window_end = :end, shift = :shift, "
    f"accepted_at = :at, {_CLEAR}"
)
_COUNTER_REJECTED = text(f"UPDATE {ASSIGNMENT_TABLE} SET {_CLEAR}")


def ddl_for(table: str, dialect: str) -> list[str]:
    """The generated CREATE statements of ``table`` for ``dialect`` (``ValueError`` otherwise)."""
    if dialect == "sqlite" or dialect == "postgres":
        return statements(table, dialect)
    raise ValueError(f"unsupported dialect: {dialect}")


def touch_record(conn: Connection, event: Event) -> None:
    """Move the envelope row of the event's stream to the event's version."""
    params: dict[str, Any] = {
        "id": event.stream_id,
        "version": event.stream_version,
        "last_seq": event.seq,
        "stamp": iso_utc(event.recorded_at),
    }
    if conn.execute(_TOUCH_SQL, params).rowcount == 0:
        raise LookupError(f"no cur_core_record row for stream {event.stream_id}")


def _qty(value: Any) -> str | None:
    """A quantity as decimal text (``None`` stays ``None``)."""
    if value is None:
        return None
    try:
        return str(Decimal(str(value)))
    except InvalidOperation:
        return str(value)


class AssignmentProjector:
    name = "assign_assignment"
    handles = ASSIGNMENT_EVENTS

    def ddl(self, dialect: str) -> list[str]:
        return (
            ddl_for(ASSIGNMENT_TABLE, dialect)
            + ddl_for(LINE_TABLE, dialect)
            + ddl_for(ASSIGNMENT_VIEW, dialect)
        )

    def apply(self, conn: Connection, event: Event) -> None:
        payload: dict[str, Any] = event.payload
        kind = event.event_type
        base: dict[str, Any] = {"id": event.stream_id, "last_seq": event.seq}
        stamp = str(payload.get("at") or iso_utc(event.recorded_at))
        done = 1
        if kind == ASSIGNMENT_OFFERED:
            self._offered(conn, event, payload)
        elif kind == ASSIGNMENT_ACCEPTED:
            done = conn.execute(_ACCEPT, {**base, "at": stamp}).rowcount
        elif kind == ASSIGNMENT_ON_THE_WAY:
            done = conn.execute(_ON_THE_WAY, {**base, "at": stamp}).rowcount
        elif kind == ASSIGNMENT_ON_SITE:
            done = conn.execute(_ON_SITE, {**base, "at": stamp}).rowcount
        elif kind == ASSIGNMENT_MISSED:
            done = conn.execute(_MISSED, {**base, "reason": payload["reason"]}).rowcount
        elif kind == ASSIGNMENT_DONE:
            done = conn.execute(_DONE, {**base, "at": stamp}).rowcount
        elif kind == ASSIGNMENT_CONFIRMED:
            params = {**base, "by": payload["confirmed_by"], "at": stamp}
            done = conn.execute(_CONFIRM, params).rowcount
        elif kind == ASSIGNMENT_CANCELLED:
            done = conn.execute(_CANCEL, {**base, "reason": payload["reason"]}).rowcount
        elif kind == ASSIGNMENT_DECLINED:
            done = conn.execute(_DECLINE, {**base, "reason": payload["reason"]}).rowcount
        elif kind == ASSIGNMENT_COUNTERED:
            params = {
                **base,
                "start": payload["window_start"],
                "end": payload["window_end"],
                "shift": payload.get("shift"),
                "reason": payload["reason"],
            }
            done = conn.execute(_COUNTER, params).rowcount
        elif kind == ASSIGNMENT_COUNTER_ANSWERED and payload["accept"]:
            params = {
                **base,
                "start": payload["window_start"],
                "end": payload["window_end"],
                "shift": payload.get("shift"),
                "at": stamp,
            }
            done = conn.execute(_COUNTER_ACCEPTED, params).rowcount
        elif kind == ASSIGNMENT_COUNTER_ANSWERED:
            done = conn.execute(_COUNTER_REJECTED, base).rowcount
        else:
            raise ValueError(f"AssignmentProjector cannot apply event type: {kind}")
        if done == 0:
            raise LookupError(f"no {ASSIGNMENT_TABLE} row for stream {event.stream_id}")
        touch_record(conn, event)

    @staticmethod
    def _offered(conn: Connection, event: Event, payload: dict[str, Any]) -> None:
        conn.execute(
            _INSERT,
            {
                "id": event.stream_id,
                "scope": event.scope,
                "traveler_id": payload.get("traveler_id"),
                "assignee_kind": payload.get("assignee_kind") or PERSON,
                "assignee_id": payload["assignee_id"],
                "window_start": payload["window_start"],
                "window_end": payload["window_end"],
                "shift": payload.get("shift"),
                "place": payload.get("place"),
                "location_ref": payload.get("location_ref"),
                "offered_by": payload["offered_by"],
                "reassigned_from": payload.get("reassigned_from"),
                "last_seq": event.seq,
            },
        )
        for number, line in enumerate(payload["lines"], start=1):
            conn.execute(
                _INSERT_LINE,
                {
                    "assignment_id": event.stream_id,
                    "line_no": number,
                    "kind": line["kind"],
                    "traveler_id": line.get("traveler_id"),
                    "step_key": line.get("step_key"),
                    "text": line.get("text"),
                    "qty": _qty(line.get("qty")),
                    "unit": line.get("unit"),
                },
            )

    def reset(self, conn: Connection) -> None:
        conn.execute(text(f"DELETE FROM {LINE_TABLE}"))
        conn.execute(text(f"DELETE FROM {ASSIGNMENT_TABLE}"))
