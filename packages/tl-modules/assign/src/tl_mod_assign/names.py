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
ASSIGNMENT_DECLINED: Final = "Assignment.Declined"
ASSIGNMENT_COUNTERED: Final = "Assignment.Countered"
ASSIGNMENT_COUNTER_ANSWERED: Final = "Assignment.CounterAnswered"
ASSIGNMENT_ON_THE_WAY: Final = "Assignment.OnTheWay"
ASSIGNMENT_ON_SITE: Final = "Assignment.OnSite"
ASSIGNMENT_MISSED: Final = "Assignment.Missed"
ASSIGNMENT_EVENTS: Final = frozenset(
    {
        ASSIGNMENT_OFFERED,
        ASSIGNMENT_ACCEPTED,
        ASSIGNMENT_DONE,
        ASSIGNMENT_CONFIRMED,
        ASSIGNMENT_CANCELLED,
        ASSIGNMENT_DECLINED,
        ASSIGNMENT_COUNTERED,
        ASSIGNMENT_COUNTER_ANSWERED,
        ASSIGNMENT_ON_THE_WAY,
        ASSIGNMENT_ON_SITE,
        ASSIGNMENT_MISSED,
    }
)

#: Workflow states.
OFFERED: Final = "Offered"
ACCEPTED: Final = "Accepted"
DONE: Final = "Done"
CONFIRMED: Final = "Confirmed"
CANCELLED: Final = "Cancelled"
DECLINED: Final = "Declined"
COUNTERED: Final = "Countered"
ON_THE_WAY: Final = "On the way"
ON_SITE: Final = "On site"
MISSED: Final = "Missed"
#: The states of an assignment whose lines are being worked.
WORKING_STATES: Final = (ACCEPTED, ON_THE_WAY, ON_SITE)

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
T_DECLINE: Final = "decline"
T_COUNTER: Final = "counter"
T_COUNTER_ACCEPTED: Final = "counter_accepted"
T_COUNTER_REJECTED: Final = "counter_rejected"
T_ON_THE_WAY: Final = "on_the_way"
T_ON_SITE: Final = "on_site"
T_MISSED: Final = "missed"

#: Fine access words (`schema/settings/access-words.yaml`).
VIEW: Final = "assign.view"
OFFER: Final = "assign.offer"
ACCEPT: Final = "assign.accept"
CONFIRM: Final = "assign.confirm"

FEED_NONE: Final = "none"

#: The module of the second word of a confirmation (``route.step.confirm``) and the record table.
ROUTE_MODULE: Final = "route"
