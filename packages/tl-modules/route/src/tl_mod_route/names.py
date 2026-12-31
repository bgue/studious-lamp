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
#: The class of each traveler, its subject's: the module's confidential source (P2-REGISTER S3).
CLASS_TABLE: Final = "cur_route_traveler_class"

#: The subject types whose class can change, and the event of the subject's stream that says so.
#: Strings only: route imports no subject module.
CLASS_EVENTS: Final = {"techreg.Item": "Item.ClassSet"}
#: The envelope event that makes a traveler record: its class row is made there.
RECORD_CREATED: Final = "Record.Created"
INTERNAL: Final = "internal"
#: A subject whose traveler only its own command makes and voids (ADR-0051 d10), and whose step
#: evidence names it (d7). A string only: route imports no subject module.
ISSUE: Final = "quality.Issue"
#: Another subject whose traveler only its own command makes and voids (ADR-0090 d10).
SYSTEM: Final = "completions.System"
#: With ``SYSTEM``, a subject whose check sheets are about it or its traveler, no other record.
TAG: Final = "engineering.Tag"

TRAVELER_WORKFLOW: Final = "route.traveler"

TRAVELER_CREATED: Final = "Traveler.Created"
STEP_RECORDED: Final = "Step.Recorded"
STEP_CONFIRMED: Final = "Step.Confirmed"
STEP_CONFIRM_REFUSED: Final = "Step.ConfirmRefused"
STEP_HELD: Final = "Step.Held"
STEP_HOLD_LIFTED: Final = "Step.HoldLifted"
STEP_WAIVED: Final = "Step.Waived"
STEP_ADDED: Final = "Step.Added"
TRAVELER_VOIDED: Final = "Traveler.Voided"
TRAVELER_RECONFIGURED: Final = "Traveler.Reconfigured"
TRAVELER_LOCATION_SET: Final = "Traveler.LocationSet"
TRAVELER_EVENTS: Final = frozenset(
    {
        TRAVELER_CREATED,
        STEP_RECORDED,
        STEP_CONFIRMED,
        STEP_CONFIRM_REFUSED,
        STEP_HELD,
        STEP_HOLD_LIFTED,
        STEP_WAIVED,
        STEP_ADDED,
        TRAVELER_VOIDED,
        TRAVELER_RECONFIGURED,
        TRAVELER_LOCATION_SET,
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
T_REOPEN: Final = "reopen"
T_CLOSE: Final = "close"
T_VOID: Final = "void"

#: Fine access words (`schema/settings/access-words.yaml`).
VIEW: Final = "route.view"
CREATE: Final = "route.traveler.create"
STEP_RECORD: Final = "route.step.record"
STEP_HOLD: Final = "route.step.hold"
STEP_CONFIRM: Final = "route.step.confirm"
STEP_WAIVE: Final = "route.step.waive"
TRAVELER_VOID: Final = "route.traveler.void"
TRAVELER_RECONFIGURE: Final = "route.traveler.reconfigure"

#: The route dial that takes no waiver.
STRICT: Final = "strict"

FEED_NONE: Final = "none"

# --- tables and states of other modules this module only reads (no import of them) -------------
ASSIGNMENT_TABLE: Final = "cur_assign_assignment"
#: The members of a crew: each span's first day, and its last day (NULL while open).
CREW_MEMBER_TABLE: Final = "cur_assign_crew_member"
ASSIGNMENT_LINE_TABLE: Final = "cur_assign_assignment_line"
INSPECTION_TABLE: Final = "cur_quality_inspection"
SCOPE_ITEM: Final = "awp.ScopeItem"
SCOPE_ITEM_TABLE: Final = "cur_awp_scope_item"
SUBMISSION_TABLE: Final = "cur_forms_submission"
TEMPLATE_TABLE: Final = "cur_forms_template"
#: The states of a check sheet that stands: not a draft, not returned (the forms module's names).
SHEET_STANDS: Final = ("Submitted", "Accepted")
SUBMISSION: Final = "forms.Submission"
STOCK_LOT: Final = "materials.StockLot"
IWP: Final = "awp.IWP"
IWP_RELATION: Final = "belongs_to"

#: Workflow states of an inspection (`tl_mod_quality.names`) and the result that passes a gate.
INSPECTION_PLANNED: Final = "Planned"
INSPECTION_DONE: Final = "Done"
INSPECTION_VERIFIED: Final = "Verified"
INSPECTION_CANCELLED: Final = "Cancelled"
PASSING_RESULT: Final = "accept"
#: States of an assignment (`tl_mod_assign.names`): those that still wait for someone.
ASSIGNMENT_OPEN_STATES: Final = (
    "Offered",
    "Countered",
    "Accepted",
    "On the way",
    "On site",
    "Done",
)
#: The states of an assignment whose lines are being worked (their forms may be submitted).
ASSIGNMENT_WORKING_STATES: Final = ("Accepted", "On the way", "On site")

#: The phase of the constraint guard that holds the first step (ADR-0024).
START_PHASE: Final = "start"
#: A step time may be this far ahead of the server clock (device clocks drift; ADR-0031 d17).
CLOCK_SKEW_MINUTES: Final = 5
