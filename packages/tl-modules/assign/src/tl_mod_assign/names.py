"""Names the assign module shares: record type, event types, tables, workflow, states, words.

Plain constants, so a projector, a command, a view and a test all spell them the same way.
"""

from __future__ import annotations

from typing import Final

ASSIGNMENT: Final = "assign.Assignment"
CREW: Final = "assign.Crew"
RECORD_TYPES: Final = frozenset({ASSIGNMENT, CREW})

#: The crew (ADR-0070 decision 1), declared in ``schema/modules/assign/kit.yaml``.
CREW_TABLE: Final = "cur_assign_crew"
CREW_MEMBER_TABLE: Final = "cur_assign_crew_member"
CREW_FOREMAN_TABLE: Final = "cur_assign_crew_foreman"
CREW_ACTIVE: Final = "Active"
CREW_DISBANDED: Final = "Disbanded"
CREW_MEMBER_ADDED: Final = "Crew.MemberAdded"
CREW_MEMBER_ENDED: Final = "Crew.MemberEnded"
CREW_FOREMAN_SET: Final = "Crew.ForemanSet"
CREW_DISBANDED_EVENT: Final = "Crew.Disbanded"

ASSIGNMENT_TABLE: Final = "cur_assign_assignment"
ASSIGNMENT_VIEW: Final = "v_assign_assignment"
LINE_TABLE: Final = "cur_assign_assignment_line"

ASSIGNMENT_WORKFLOW: Final = "assign.assignment"

ASSIGNMENT_OFFERED: Final = "Assignment.Offered"
ASSIGNMENT_ACCEPTED: Final = "Assignment.Accepted"
ASSIGNMENT_DONE: Final = "Assignment.Done"
ASSIGNMENT_CONFIRMED: Final = "Assignment.Confirmed"
ASSIGNMENT_CANCELLED: Final = "Assignment.Cancelled"
ASSIGNMENT_EVENTS: Final = frozenset(
    {
        ASSIGNMENT_OFFERED,
        ASSIGNMENT_ACCEPTED,
        ASSIGNMENT_DONE,
        ASSIGNMENT_CONFIRMED,
        ASSIGNMENT_CANCELLED,
    }
)

#: Workflow states.
OFFERED: Final = "Offered"
ACCEPTED: Final = "Accepted"
DONE: Final = "Done"
CONFIRMED: Final = "Confirmed"
CANCELLED: Final = "Cancelled"

#: Assignee kinds and line kinds.
PERSON: Final = "person"
CREW_KIND: Final = "crew"
LINE_STEP: Final = "step"
LINE_WORK: Final = "work"

#: Workflow transitions (`schema/fixtures/workflows/assign-assignment.yaml`).
T_ACCEPT: Final = "accept"
T_DONE: Final = "done"
T_CONFIRM: Final = "confirm"
T_CANCEL: Final = "cancel"

#: Fine access words (`schema/settings/access-words.yaml`).
VIEW: Final = "assign.view"
OFFER: Final = "assign.offer"
ACCEPT: Final = "assign.accept"
CONFIRM: Final = "assign.confirm"

FEED_NONE: Final = "none"

#: The module of the second word of a confirmation (``route.step.confirm``) and the record table.
ROUTE_MODULE: Final = "route"
