"""TravelerProjector: ``Traveler.Created``, the ``Step.*`` events after it and the class row.

``cur_route_traveler_class`` is the module's confidential source: a traveler with no row there is
hidden from everyone while it governs itself (before ``Traveler.Created`` names its subject) or
ends a chain (a scan code on its gate inspection), so ``Record.Created`` of a traveler makes the
row (NULL, internal) before the gate inspections are planned; ``Traveler.Created`` sets the class
the subject had, and the class event of a subject's stream (``names.CLASS_EVENTS``) moves every
traveler of it. Neither of those two touches the envelope row: it is another stream's or
``RecordProjector``'s.

``Record.Created`` makes the envelope row (``RecordProjector``); ``Traveler.Created`` follows in the
same append and makes this module's row plus one ``cur_route_traveler_step`` row (attempt 1,
``not_ready``) for each included step. The workflow state is the envelope ``status``.

The projector never computes readiness and never reads an inspection: the stored ``state`` is
``not_ready``, ``done``, ``confirmed``, ``held`` or ``failed`` here, and ``ready`` is computed on
read (S3). Rules of the ``Step.*`` events:

* ``Recorded`` on a row with no fact sets it ``done`` and stores the first quantity, ``done_at``,
  evidence and assignment. On a row that has a fact (corroboration) it appends the event id and the
  recorder to the doer set; the first quantity stays, and a corroborating quantity that differs sets
  ``disagrees``.
* ``Confirmed`` sets ``confirmed`` with ``confirmed_by`` and ``confirmed_at``.
* ``ConfirmRefused`` marks the attempt ``failed`` and inserts the next attempt, ``not_ready``.
* ``Held`` sets ``held``; ``HoldLifted`` sets ``done`` when the row has a fact event id, else
  ``not_ready``.
* ``Waived`` sets ``waived``.
* ``Added`` inserts the attempt, ``not_ready``; a step that was left out becomes included in the
  traveler's ``steps_json`` (with its planned quantity), in the same step of the projector.

``Traveler.Reconfigured`` writes the new pin, steps and gate inspections, deletes the rows of the
dropped steps and inserts attempt 1 of the added ones.

``Traveler.LocationSet`` sets the traveler's ``location_ref``.

``Traveler.Voided`` touches no step: the workflow state of the envelope says it.
"""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import Connection, text
from tl_core.ledger import Event, iso_utc
from tl_schema.ddl_loader import statements

from tl_mod_route.names import (
    CLASS_EVENTS,
    CLASS_TABLE,
    CONFIRMED,
    DONE,
    FAILED,
    HELD,
    INTERNAL,
    NOT_READY,
    RECORD_CREATED,
    STEP_ADDED,
    STEP_CONFIRM_REFUSED,
    STEP_CONFIRMED,
    STEP_HELD,
    STEP_HOLD_LIFTED,
    STEP_RECORDED,
    STEP_TABLE,
    STEP_WAIVED,
    TRAVELER,
    TRAVELER_CREATED,
    TRAVELER_EVENTS,
    TRAVELER_LOCATION_SET,
    TRAVELER_RECONFIGURED,
    TRAVELER_TABLE,
    TRAVELER_VIEW,
    TRAVELER_VOIDED,
    WAIVED,
)

_TOUCH_SQL = text(
    "UPDATE cur_core_record SET version = :version, last_seq = :last_seq, updated_at = :stamp "
    "WHERE id = :id"
)
_INSERT = text(
    f"INSERT INTO {TRAVELER_TABLE} (id, scope, subject_id, subject_type, route_package, route_id, "
    "route_version, route_hash, inputs_json, steps_json, gate_inspections_json, activity_ref, "
    "location_ref, created_by, last_seq) VALUES (:id, :scope, :subject_id, :subject_type, "
    ":route_package, :route_id, :route_version, :route_hash, :inputs, :steps, :gate_inspections, "
    ":activity_ref, :location_ref, :created_by, :last_seq)"
)
_BUMP = text(f"UPDATE {TRAVELER_TABLE} SET last_seq = :last_seq WHERE id = :id")
_INSERT_STEP = text(
    f"INSERT INTO {STEP_TABLE} (traveler_id, step_key, attempt, state, disagrees) "
    "VALUES (:traveler_id, :step_key, :attempt, :state, :disagrees)"
)
_SELECT_STEP = text(
    "SELECT state, quantity, fact_event_ids_json, recorded_by_json, disagrees "
    f"FROM {STEP_TABLE} WHERE traveler_id = :traveler_id AND step_key = :step_key "
    "AND attempt = :attempt"
)
_INSERT_CLASS = text(f"INSERT INTO {CLASS_TABLE} (id) VALUES (:id)")
_SET_CLASS = text(f"UPDATE {CLASS_TABLE} SET class = :class WHERE id = :id")
_SET_SUBJECT_CLASS = text(
    f"UPDATE {CLASS_TABLE} SET class = :class "
    f"WHERE id IN (SELECT id FROM {TRAVELER_TABLE} WHERE subject_id = :subject)"
)
_KEY = "traveler_id = :traveler_id AND step_key = :step_key AND attempt = :attempt"
_FIRST_FACT = text(
    f"UPDATE {STEP_TABLE} SET state = :state, done_at = :done_at, quantity = :quantity, "
    "fact_event_ids_json = :facts, recorded_by_json = :recorders, evidence_json = :evidence, "
    f"assignment_id = :assignment_id WHERE {_KEY}"
)
_CORROBORATE = text(
    f"UPDATE {STEP_TABLE} SET fact_event_ids_json = :facts, recorded_by_json = :recorders, "
    f"disagrees = :disagrees WHERE {_KEY}"
)
_CONFIRM = text(
    f"UPDATE {STEP_TABLE} SET state = :state, confirmed_by = :by, confirmed_at = :at WHERE {_KEY}"
)
_REFUSE = text(f"UPDATE {STEP_TABLE} SET state = :state, refused_reason = :reason WHERE {_KEY}")
_HOLD = text(f"UPDATE {STEP_TABLE} SET state = :state, held_reason = :reason WHERE {_KEY}")
_LIFT = text(f"UPDATE {STEP_TABLE} SET state = :state, held_reason = NULL WHERE {_KEY}")
_WAIVE = text(f"UPDATE {STEP_TABLE} SET state = :state WHERE {_KEY}")
_STEPS_OF = text(f"SELECT steps_json FROM {TRAVELER_TABLE} WHERE id = :id")
_REPIN = text(
    f"UPDATE {TRAVELER_TABLE} SET route_package = :route_package, "
    "route_version = :route_version, route_hash = :route_hash, steps_json = :steps, "
    "gate_inspections_json = :gate_inspections WHERE id = :id"
)
_DROP_STEP = text(
    f"DELETE FROM {STEP_TABLE} WHERE traveler_id = :traveler_id AND step_key = :step_key"
)
_SET_LOCATION = text(f"UPDATE {TRAVELER_TABLE} SET location_ref = :ref WHERE id = :id")
_SET_STEPS = text(f"UPDATE {TRAVELER_TABLE} SET steps_json = :steps WHERE id = :id")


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


def _dumps(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _loads_list(value: Any) -> list[Any]:
    """A JSON column as a list (SQLite gives text, Postgres a parsed value; ``None``: empty)."""
    if value is None:
        return []
    parsed = json.loads(value) if isinstance(value, str | bytes) else value
    return list(parsed)


def _decimal(value: Any) -> Decimal | None:
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _differs(first: Any, other: Any) -> bool:
    """A corroborating quantity that differs from the first one (no quantity never differs)."""
    if first is None or other is None:
        return False
    a, b = _decimal(first), _decimal(other)
    if a is None or b is None:
        return str(first) != str(other)
    return a != b


class TravelerProjector:
    name = "route_traveler"
    handles = TRAVELER_EVENTS | {RECORD_CREATED, *CLASS_EVENTS.values()}

    def ddl(self, dialect: str) -> list[str]:
        return (
            ddl_for(TRAVELER_TABLE, dialect)
            + ddl_for(STEP_TABLE, dialect)
            + ddl_for(CLASS_TABLE, dialect)
            + ddl_for(TRAVELER_VIEW, dialect)
        )

    def apply(self, conn: Connection, event: Event) -> None:
        payload: dict[str, Any] = event.payload
        if event.event_type == RECORD_CREATED:
            if event.stream_type == TRAVELER:
                conn.execute(_INSERT_CLASS, {"id": event.stream_id})
            return
        if event.event_type in CLASS_EVENTS.values():
            if CLASS_EVENTS.get(event.stream_type) == event.event_type:
                cls = payload["class"]
                conn.execute(
                    _SET_SUBJECT_CLASS,
                    {"class": None if cls == INTERNAL else cls, "subject": event.stream_id},
                )
            return
        if event.event_type == TRAVELER_CREATED:
            self._created(conn, event, payload)
        else:
            if event.event_type == STEP_ADDED:
                self._added(conn, event, payload)
            elif event.event_type == TRAVELER_RECONFIGURED:
                self._reconfigured(conn, event, payload)
            elif event.event_type == TRAVELER_LOCATION_SET:
                conn.execute(_SET_LOCATION, {"id": event.stream_id, "ref": payload["location_ref"]})
            elif event.event_type != TRAVELER_VOIDED:
                self._step(conn, event, payload)
            if conn.execute(_BUMP, {"id": event.stream_id, "last_seq": event.seq}).rowcount == 0:
                raise LookupError(f"no {TRAVELER_TABLE} row for stream {event.stream_id}")
        touch_record(conn, event)

    @staticmethod
    def _created(conn: Connection, event: Event, payload: dict[str, Any]) -> None:
        steps: list[dict[str, Any]] = list(payload["steps"])
        conn.execute(
            _INSERT,
            {
                "id": event.stream_id,
                "scope": event.scope,
                "subject_id": payload["subject_id"],
                "subject_type": payload["subject_type"],
                "route_package": payload["route_package"],
                "route_id": payload["route_id"],
                "route_version": int(payload["route_version"]),
                "route_hash": payload["route_hash"],
                "inputs": _dumps(payload["inputs"]),
                "steps": _dumps(steps),
                "gate_inspections": _dumps(payload["gate_inspections"]),
                "activity_ref": payload.get("activity_ref"),
                "location_ref": payload.get("location_ref"),
                "created_by": payload["created_by"],
                "last_seq": event.seq,
            },
        )
        found = conn.execute(
            _SET_CLASS, {"class": payload.get("subject_class"), "id": event.stream_id}
        )
        if found.rowcount == 0:
            raise LookupError(f"no {CLASS_TABLE} row for stream {event.stream_id}")
        for step in steps:
            if step.get("included"):
                conn.execute(
                    _INSERT_STEP,
                    {
                        "traveler_id": event.stream_id,
                        "step_key": step["key"],
                        "attempt": 1,
                        "state": NOT_READY,
                        "disagrees": False,
                    },
                )

    @staticmethod
    def _reconfigured(conn: Connection, event: Event, payload: dict[str, Any]) -> None:
        conn.execute(
            _REPIN,
            {
                "id": event.stream_id,
                "route_package": payload["route_package"],
                "route_version": int(payload["route_version"]),
                "route_hash": payload["route_hash"],
                "steps": _dumps(payload["steps"]),
                "gate_inspections": _dumps(payload["gate_inspections"]),
            },
        )
        for key in payload["dropped"]:
            conn.execute(_DROP_STEP, {"traveler_id": event.stream_id, "step_key": key})
        for key in payload["added"]:
            conn.execute(
                _INSERT_STEP,
                {
                    "traveler_id": event.stream_id,
                    "step_key": key,
                    "attempt": 1,
                    "state": NOT_READY,
                    "disagrees": False,
                },
            )

    @staticmethod
    def _added(conn: Connection, event: Event, payload: dict[str, Any]) -> None:
        step_key = payload["step_key"]
        conn.execute(
            _INSERT_STEP,
            {
                "traveler_id": event.stream_id,
                "step_key": step_key,
                "attempt": int(payload["attempt"]),
                "state": NOT_READY,
                "disagrees": False,
            },
        )
        found = conn.execute(_STEPS_OF, {"id": event.stream_id}).scalar_one()
        lines: list[dict[str, Any]] = _loads_list(found)
        line = next(s for s in lines if s["key"] == step_key)
        if line["included"]:
            return
        line.update(included=True, reason=None)
        if "quantity_planned" in payload:
            line["quantity_planned"] = payload["quantity_planned"]
        conn.execute(_SET_STEPS, {"id": event.stream_id, "steps": _dumps(lines)})

    @staticmethod
    def _step(conn: Connection, event: Event, payload: dict[str, Any]) -> None:
        key: dict[str, Any] = {
            "traveler_id": event.stream_id,
            "step_key": payload["step_key"],
            "attempt": int(payload["attempt"]),
        }
        row = conn.execute(_SELECT_STEP, key).mappings().first()
        if row is None:
            raise LookupError(
                f"no {STEP_TABLE} row for {event.stream_id} {key['step_key']} #{key['attempt']}"
            )
        kind = event.event_type
        facts = _loads_list(row["fact_event_ids_json"])
        if kind == STEP_RECORDED:
            recorder = payload["recorded_by"]
            if not facts:
                evidence = payload.get("evidence")
                conn.execute(
                    _FIRST_FACT,
                    {
                        **key,
                        "state": DONE,
                        "done_at": str(payload["done_at"]),
                        "quantity": payload.get("quantity"),
                        "facts": _dumps([event.event_id]),
                        "recorders": _dumps([recorder]),
                        "evidence": None if evidence is None else _dumps(evidence),
                        "assignment_id": payload.get("assignment_id"),
                    },
                )
                return
            recorders = _loads_list(row["recorded_by_json"])
            if recorder not in recorders:
                recorders.append(recorder)
            conn.execute(
                _CORROBORATE,
                {
                    **key,
                    "facts": _dumps([*facts, event.event_id]),
                    "recorders": _dumps(recorders),
                    # a disagreement never goes back to false
                    "disagrees": bool(row["disagrees"])
                    or _differs(row["quantity"], payload.get("quantity")),
                },
            )
        elif kind == STEP_CONFIRMED:
            stamp = str(payload.get("at") or iso_utc(event.recorded_at))
            conn.execute(
                _CONFIRM,
                {**key, "state": CONFIRMED, "by": payload["confirmed_by"], "at": stamp},
            )
        elif kind == STEP_CONFIRM_REFUSED:
            conn.execute(_REFUSE, {**key, "state": FAILED, "reason": payload["reason"]})
            conn.execute(
                _INSERT_STEP,
                {
                    "traveler_id": key["traveler_id"],
                    "step_key": key["step_key"],
                    "attempt": key["attempt"] + 1,
                    "state": NOT_READY,
                    "disagrees": False,
                },
            )
        elif kind == STEP_WAIVED:
            conn.execute(_WAIVE, {**key, "state": WAIVED})
        elif kind == STEP_HELD:
            conn.execute(_HOLD, {**key, "state": HELD, "reason": payload["reason"]})
        elif kind == STEP_HOLD_LIFTED:
            conn.execute(_LIFT, {**key, "state": DONE if facts else NOT_READY})
        else:
            raise ValueError(f"TravelerProjector cannot apply event type: {kind}")

    def reset(self, conn: Connection) -> None:
        conn.execute(text(f"DELETE FROM {STEP_TABLE}"))
        conn.execute(text(f"DELETE FROM {CLASS_TABLE}"))
        conn.execute(text(f"DELETE FROM {TRAVELER_TABLE}"))
