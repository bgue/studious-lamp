"""The expected failures of the assign module. Each takes a fixed text, never the cell of an input
and never an id the viewer could not read (L-P1-I7A-15).

They subclass ``ServiceError``; ``tl_api.errors`` maps each class to a status and a stable code.
Who may act is core's ``ForbiddenError``; an assignment, traveler or account that is hidden, in
another project or absent answers with one text.
"""

from __future__ import annotations

from typing import Final

from tl_core.services.errors import ServiceError


class AssignError(ServiceError):
    """Base of the module's expected failures."""


class AssignRuleError(AssignError):
    """A rule of the offer: the lines, the window, the one traveler."""


class AssignStateError(AssignError):
    """The assignment or the step is in a state that does not take the command."""


# --- what is not there -------------------------------------------------------------------------
MSG_UNKNOWN: Final = "no record with that id"
MSG_UNKNOWN_ASSIGNEE: Final = "no such account"

# --- rules (``AssignRuleError``) ---------------------------------------------------------------
MSG_SCOPE: Final = "assignments belong to a project"
MSG_WINDOW: Final = "the window ends before it starts"
MSG_LINES: Final = "a line needs a step of a traveler, or the words of the work"
MSG_ONE_TRAVELER: Final = "the step lines of one assignment belong to one traveler"
MSG_STEP_NOT_OFFERABLE: Final = "that step cannot be offered now"
MSG_SEEN_LINES: Final = "say what you saw for each step line of the assignment"
MSG_LONG_TRAVELER: Final = "an assignment cannot be offered on that traveler"

# --- states (``AssignStateError``) -------------------------------------------------------------
MSG_STEP_ON_ASSIGNMENT: Final = "that step is already on an open assignment"
MSG_CONFIRM_ASSIGNMENT: Final = "this step is on an assignment; confirm the assignment"
MSG_STATE: Final = "the assignment is not in a state that takes that"
MSG_LINES_NOT_RECORDED: Final = "every step line needs a recorded fact before the work is done"
MSG_NOT_PAST: Final = "the window has not ended yet"
MSG_SIGN_ON_TRAVELER: Final = "sign this step on its traveler"

# --- who (core's ``ForbiddenError``) -----------------------------------------------------------
MSG_NOT_ASSIGNEE: Final = "only the person the work was offered to may do that"
MSG_NOT_FOREMAN: Final = "only the crew's foreman may accept it"
MSG_NOT_OFFERER: Final = "only the person who offered the work or a controller may cancel it"
MSG_NOT_DECIDER: Final = "only the person who offered the work or a controller may do that"
MSG_OWN_WORK: Final = "someone the work was offered to may not decide that"
MSG_BOTH_WORDS: Final = "that confirmation needs both words"
MSG_DOER: Final = "the person who did the work may not confirm it"
