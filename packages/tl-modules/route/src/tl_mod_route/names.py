"""Names the route module shares: record type, event types, tables, workflow, states, words.

Plain constants, so a projector, a command, a view and a test all spell them the same way.
"""

from __future__ import annotations

from typing import Final

TRAVELER: Final = "route.Traveler"
RECORD_TYPES: Final = frozenset({TRAVELER})

TRAVELER_TABLE: Final = "cur_route_traveler"
TRAVELER_VIEW: Final = "v_route_traveler"
STEP_TABLE: Final = "cur_route_traveler_step"

TRAVELER_WORKFLOW: Final = "route.traveler"

TRAVELER_CREATED: Final = "Traveler.Created"
STEP_RECORDED: Final = "Step.Recorded"
STEP_CONFIRMED: Final = "Step.Confirmed"
STEP_CONFIRM_REFUSED: Final = "Step.ConfirmRefused"
STEP_HELD: Final = "Step.Held"
STEP_HOLD_LIFTED: Final = "Step.HoldLifted"
TRAVELER_EVENTS: Final = frozenset(
    {
        TRAVELER_CREATED,
        STEP_RECORDED,
        STEP_CONFIRMED,
        STEP_CONFIRM_REFUSED,
        STEP_HELD,
        STEP_HOLD_LIFTED,
    }
)

#: Workflow states of the traveler.
OPEN: Final = "Open"
IN_PROGRESS: Final = "In progress"
COMPLETE: Final = "Complete"
CLOSED: Final = "Closed"
VOID: Final = "Void"

#: Step states (`StepState`). `READY` is never stored: it is computed on read.
NOT_READY: Final = "not_ready"
READY: Final = "ready"
DONE: Final = "done"
CONFIRMED: Final = "confirmed"
HELD: Final = "held"
FAILED: Final = "failed"
WAIVED: Final = "waived"
STEP_VOID: Final = "void"
STEP_STATES: Final = (NOT_READY, READY, DONE, CONFIRMED, HELD, FAILED, WAIVED, STEP_VOID)

#: Workflow transitions (`schema/fixtures/workflows/route-traveler.yaml`).
T_START: Final = "start"
T_COMPLETE: Final = "complete"
T_CLOSE: Final = "close"
T_VOID: Final = "void"

#: Fine access words (`schema/settings/access-words.yaml`).
VIEW: Final = "route.view"
CREATE: Final = "route.traveler.create"
STEP_RECORD: Final = "route.step.record"
STEP_HOLD: Final = "route.step.hold"
STEP_CONFIRM: Final = "route.step.confirm"
STEP_WAIVE: Final = "route.step.waive"

FEED_NONE: Final = "none"
