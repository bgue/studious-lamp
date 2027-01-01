"""The expected failures of the route module. Each takes a fixed text, never the cell of an input
and never an id the viewer could not read (L-P1-I7A-15).

They subclass ``ServiceError``; ``tl_api.errors`` maps each class to a status and a stable code.
Who may act is core's ``ForbiddenError``; a record that is hidden, in another project or absent is
core's ``RecordNotFoundError`` with ``MSG_UNKNOWN``, the one text for all three.
"""

from __future__ import annotations

from typing import Final

from tl_core.services.errors import ServiceError

from tl_mod_route.names import ISSUE, SYSTEM


class RouteError(ServiceError):
    """Base of the module's expected failures."""


class RouteRuleError(RouteError):
    """A rule of the fields or of the route: a time, a quantity, evidence, a step that does not
    exist, a route that cannot be resolved."""


class RouteStateError(RouteError):
    """The traveler or the step is in a state that does not take the command."""


# --- what is not there (one text for hidden, other project and absent) -------------------------
MSG_UNKNOWN: Final = "no record with that id"

# --- rules (``RouteRuleError``) ----------------------------------------------------------------
MSG_SCOPE: Final = "travelers belong to a project"
MSG_ROUTE_UNKNOWN: Final = "that route is not published"
MSG_PACKAGE_VERSION: Final = "give the route package by its name, without a version"
MSG_ROUTE_NOT_IN_FORCE: Final = "that route package is not in force here"
MSG_ROUTE_CHANGED: Final = "the route no longer matches the one the traveler was made with"
MSG_NOT_FOR_SUBJECT: Final = "that route does not apply to that record"
MSG_COMMODITY: Final = "that route does not apply to the commodity of that record"
MSG_SUBTYPE: Final = "that route does not apply to the subtype of that record"
MSG_INPUTS: Final = "an input is not a value the route may be given"
MSG_NO_STEP: Final = "the traveler has no such step"
MSG_ID_VALUE: Final = "an argument may not hold a record id; name a record by its key"
MSG_INSPECTION_STEP: Final = "that step is done by its inspection, not recorded"
MSG_TOO_LATE: Final = "that was done too long ago to be recorded"
MSG_FUTURE: Final = "that time is in the future"
MSG_QUANTITY_NEEDED: Final = "that step needs a quantity"
MSG_NO_QUANTITY: Final = "that step takes no quantity"
MSG_EVIDENCE: Final = "the evidence is missing or does not fit the step"
MSG_ASSIGNMENT_MISMATCH: Final = "that assignment does not give this person this step"
MSG_SEEN: Final = "say which facts you saw for each step"
MSG_STRICT: Final = "a strict route takes no waiver"
MSG_DEEP_SUBJECT: Final = "that record cannot have a traveler"
MSG_ISSUE_TRAVELER: Final = "the traveler of an issue is made and voided with the issue"
MSG_SYSTEM_TRAVELER: Final = "the traveler of a subsystem is made and voided with the subsystem"
MSG_CANNOT_COMBINE: Final = "these route versions cannot be combined"
#: The subject types whose traveler the route's own commands neither make nor void, and the words.
OWNED_TRAVELER: Final = {ISSUE: MSG_ISSUE_TRAVELER, SYSTEM: MSG_SYSTEM_TRAVELER}

# --- states (``RouteStateError``) --------------------------------------------------------------
MSG_CANNOT_RECONFIGURE: Final = "this traveler cannot be reconfigured"
MSG_PREVIEW_AGAIN: Final = "the traveler changed; preview again"
MSG_EXISTS: Final = "that record already has a traveler for that route"
MSG_LIVE_OTHER: Final = "that record already has a traveler for another route"
MSG_TRAVELER_STATE: Final = "that traveler takes no more steps"
MSG_NOT_READY: Final = "that step is not ready"
MSG_ATTEMPT_MOVED: Final = "that step is on another attempt now; look again"
MSG_ROUTE_MOVED: Final = "the route of this traveler changed; look at it again"
MSG_BLOCKED: Final = "that step is blocked"
MSG_HELD: Final = "that step is held"
MSG_NOT_HELD: Final = "that step is not held"
MSG_NOT_DONE: Final = "that step is not waiting for confirmation"
MSG_NOT_HOLDABLE: Final = "that step cannot be held now"
MSG_UNCHECKED: Final = "the assignment rules could not be checked; nothing was changed"
MSG_ALREADY_RECORDED: Final = "that person has already recorded this step"
MSG_FACT_CHANGED: Final = "the facts changed since you looked; look again"
MSG_NOT_WAIVABLE: Final = "that step cannot be waived"
MSG_WAIVE_UNDONE: Final = "this step is recorded before it can be waived"
MSG_SHEET_ENDED: Final = (
    "a check sheet of this step was returned, voided or sent again; "
    "refuse the step and record it again"
)
MSG_ATTEMPT_OPEN: Final = "that step still has an open attempt"
MSG_SIGNED_AFTER: Final = "a signature stands on this step or on one after it; withdraw it first"
MSG_LINKED: Final = "this step waits for a linked record to be closed"
MSG_ATTEST_NEEDED: Final = "this signature is sent with its sign code; look at the step again"
MSG_ATTEST_CHANGED: Final = "what this signature covers changed; look again"
MSG_ATTEST_FAILED: Final = "what this signature covers could not be worked out; nothing was changed"
MSG_BEFORE: Final = "the steps before this one are not signed yet: {steps}"
MSG_REDONE: Final = "recorded before {step} was done again; refuse it and record it again"

# --- who (core's ``ForbiddenError``) -----------------------------------------------------------
MSG_DOER: Final = "the person who did a step may not confirm it"
MSG_EVIDENCE_HIDDEN: Final = (
    "this step has evidence you may not read, so you cannot confirm or waive it"
)
MSG_ASSIGNEE: Final = "the person a step was assigned to may not confirm it"
MSG_HOLDER: Final = "the person who held a step may not lift the hold"
MSG_SIGN: Final = "this step needs a sign-off word you do not hold"
