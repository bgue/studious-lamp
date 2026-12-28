"""The issue's projector: the kit's ``Issue.*`` rows, and ``traveler_id``, ``stage``,
``issue_status`` and ``closed_on`` from the events of the issue's traveler (ADR-0050 d2).

``stage`` is the key of the first included step, in route order, that is not passed: a step is
passed when it is confirmed or waived, a gate step when its inspection, or a reinspection of it,
was accepted and verified; a passed gate stays passed.
The status is Closed when the traveler is Complete and Void when it is Void. The steps are kept in
``steps_json`` from the events alone, so a rebuild of this projector reads no other table.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from sqlalchemy import Connection, text
from tl_core.kit.hooks import KitHooks
from tl_core.kit.projector import KitProjector
from tl_core.ledger import Event, iso_utc
from tl_mod_route.names import (
    COMPLETE,
    STEP_ADDED,
    STEP_CONFIRM_REFUSED,
    STEP_CONFIRMED,
    STEP_WAIVED,
    TRAVELER,
    TRAVELER_CREATED,
    VOID,
)
from tl_schema.kit.ir import KitModule

from tl_mod_quality.names import (
    INSPECTION_PLANNED,
    INSPECTION_RESULT_RECORDED,
    INSPECTION_VERIFIED,
    ISSUE,
    ISSUE_TABLE,
)

_TRANSITIONED = "Workflow.Transitioned"
_STEP_EVENTS = {
    STEP_CONFIRMED: True,
    STEP_WAIVED: True,
    STEP_CONFIRM_REFUSED: False,
    STEP_ADDED: False,
}
_START = text(
    f"UPDATE {ISSUE_TABLE} SET traveler_id = :traveler, steps_json = :steps, stage = :stage, "
    "last_seq = :seq WHERE id = :id"
)
_BY_TRAVELER = text(f"SELECT id, steps_json FROM {ISSUE_TABLE} WHERE traveler_id = :traveler")
# a voided issue has no stage, whatever its gate inspections do; a Closed one is still Open when the
# verify of its last gate is projected
_BY_GATE = text(
    f"SELECT id, steps_json FROM {ISSUE_TABLE} "
    "WHERE steps_json LIKE :gate AND issue_status = 'Open'"
)
_STEPS = text(
    f"UPDATE {ISSUE_TABLE} SET steps_json = :steps, stage = :stage, last_seq = :seq WHERE id = :id"
)
_STATUS = text(
    f"UPDATE {ISSUE_TABLE} SET issue_status = :status, closed_on = :closed_on, stage = NULL, "
    "last_seq = :seq WHERE traveler_id = :traveler"
)


def _dumps(steps: list[dict[str, Any]]) -> str:
    return json.dumps(steps, sort_keys=True, separators=(",", ":"))


def _stage(steps: list[dict[str, Any]]) -> str | None:
    return next((s["key"] for s in steps if s["included"] and not s["passed"]), None)


class IssueProjector(KitProjector):
    def __init__(self, kit: KitModule, hooks: KitHooks | None = None) -> None:
        super().__init__(kit, hooks)
        self._declared = self.handles
        self.handles = self.handles | {
            TRAVELER_CREATED,
            *_STEP_EVENTS,
            _TRANSITIONED,
            INSPECTION_PLANNED,
            INSPECTION_RESULT_RECORDED,
            INSPECTION_VERIFIED,
        }

    def apply(self, conn: Connection, event: Event) -> None:
        kind = event.event_type
        if kind in self._declared:
            super().apply(conn, event)
        elif kind == TRAVELER_CREATED:
            if event.payload["subject_type"] == ISSUE:
                self._start(conn, event)
        elif kind in _STEP_EVENTS:
            self._step(conn, event, _STEP_EVENTS[kind])
        elif kind == _TRANSITIONED:
            self._moved(conn, event)
        elif kind == INSPECTION_PLANNED:
            self._reinspected(conn, event)
        else:
            self._inspected(conn, event)

    def _start(self, conn: Connection, event: Event) -> None:
        payload = event.payload
        gates: dict[str, str] = payload["gate_inspections"]
        steps = [
            {
                "key": line["key"],
                "included": bool(line["included"]),
                "passed": False,
                # the gate's inspection and its reinspections, each with its result
                "inspections": {gates[line["key"]]: None} if line["key"] in gates else {},
            }
            for line in payload["steps"]
        ]
        conn.execute(
            _START,
            {
                "id": payload["subject_id"],
                "traveler": event.stream_id,
                "steps": _dumps(steps),
                "stage": _stage(steps),
                "seq": event.seq,
            },
        )

    def _write(
        self, conn: Connection, event: Event, issue_id: str, steps: list[dict[str, Any]]
    ) -> None:
        params = {"id": issue_id, "steps": _dumps(steps), "stage": _stage(steps), "seq": event.seq}
        conn.execute(_STEPS, params)

    def _step(self, conn: Connection, event: Event, passed: bool) -> None:
        for row in conn.execute(_BY_TRAVELER, {"traveler": event.stream_id}).all():
            steps = json.loads(row.steps_json)
            for step in steps:
                if step["key"] == event.payload["step_key"]:
                    step["passed"], step["included"] = passed, True
            self._write(conn, event, row.id, steps)

    def _gates(
        self, conn: Connection, event: Event, inspection_id: str, change: Callable[..., None]
    ) -> None:
        """``change`` each step whose chain holds the inspection, and write its issue."""
        for row in conn.execute(_BY_GATE, {"gate": f'%"{inspection_id}"%'}).all():
            steps = json.loads(row.steps_json)
            found = [s for s in steps if inspection_id in s["inspections"]]
            for step in found:
                change(step)
            if found:
                self._write(conn, event, row.id, steps)

    def _reinspected(self, conn: Connection, event: Event) -> None:
        again = event.payload.get("reinspection_of_id")
        if again is not None:
            self._gates(
                conn, event, again, lambda s: s["inspections"].update({event.stream_id: None})
            )

    def _inspected(self, conn: Connection, event: Event) -> None:
        def change(step: dict[str, Any]) -> None:
            if event.event_type == INSPECTION_RESULT_RECORDED:
                step["inspections"][event.stream_id] = event.payload.get("result")
            elif step["inspections"][event.stream_id] == "accept":
                step["passed"] = True

        self._gates(conn, event, event.stream_id, change)

    def _moved(self, conn: Connection, event: Event) -> None:
        state = event.payload["to_state"]
        if event.stream_type != TRAVELER or state not in (COMPLETE, VOID):
            return
        closed = state == COMPLETE
        conn.execute(
            _STATUS,
            {
                "traveler": event.stream_id,
                "status": "Closed" if closed else VOID,
                "closed_on": iso_utc(event.recorded_at)[:10] if closed else None,
                "seq": event.seq,
            },
        )
