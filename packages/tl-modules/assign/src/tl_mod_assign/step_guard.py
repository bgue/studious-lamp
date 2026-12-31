"""The step guard of assignments (entry point ``assign``; ADR-0070 d4).

It reads every assignment, whoever may see it: a hidden one still counts. A refusal names no
assignment and no person.
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import Connection, text
from tl_mod_route.errors import MSG_ASSIGNEE, MSG_ASSIGNMENT_MISMATCH
from tl_mod_route.step_guards import CONFIRM, RECORD, StepAsk, StepRefusal

from tl_mod_assign import crew_set
from tl_mod_assign.errors import MSG_CONFIRM_ASSIGNMENT
from tl_mod_assign.names import (
    ASSIGNMENT_TABLE,
    LINE_STEP,
    LINE_TABLE,
    OFFERED,
    PERSON,
    WORKING_STATES,
)
from tl_mod_assign.views import OPEN_STATES

#: The assignments with a line for one step. A state not yet moved has no status: it is Offered.
_FROM_STEP = (
    f"FROM {ASSIGNMENT_TABLE} a JOIN cur_core_record r ON r.id = a.id "
    f"JOIN {LINE_TABLE} l ON l.assignment_id = a.id "
    f"WHERE l.kind = '{LINE_STEP}' AND l.traveler_id = :traveler AND l.step_key = :step"
)
_STATE = f"COALESCE(r.status, '{OFFERED}')"
_CITED_SQL = text(
    f"SELECT a.assignee_kind, a.assignee_id {_FROM_STEP} AND a.id = :assignment "
    f"AND a.scope = :scope AND {_STATE} IN ({', '.join(f"'{state}'" for state in WORKING_STATES)})"
)
_OF_STEP_SQL = text(f"SELECT a.id {_FROM_STEP}")
_OPEN_SQL = text(
    f"SELECT 1 {_FROM_STEP} AND a.id <> :own "
    f"AND {_STATE} IN ({', '.join(f"'{state}'" for state in OPEN_STATES)})"
)


def _may_record(conn: Connection, actor: str, item: StepAsk) -> bool:
    """Whether the cited assignment is being worked, holds the step, and is the actor's: their
    own, or their crew's today."""
    step = {"traveler": item.traveler_id, "step": item.step_key}
    cited = {**step, "assignment": item.assignment_id, "scope": item.scope}
    found = conn.execute(_CITED_SQL, cited).first()
    if found is None:
        return False
    if found.assignee_kind == PERSON:
        return str(found.assignee_id) == actor
    day = crew_set.today(conn, item.scope)
    return actor in crew_set.members_on(conn, str(found.assignee_id), day)


def _refusal(
    conn: Connection,
    actor: str,
    phase: str,
    item: StepAsk,
    crews: dict[str, crew_set.CrewSpans],
) -> StepRefusal | None:
    if phase == RECORD:
        if not _may_record(conn, actor, item):
            return StepRefusal("rule", MSG_ASSIGNMENT_MISMATCH)
        return None
    step = {"traveler": item.traveler_id, "step": item.step_key}
    # in any state, a cancelled one included: the work may have been done before it ended
    seen: set[str] = set()  # each assignment of the chains is asked once
    for held in conn.execute(_OF_STEP_SQL, step).scalars().all():
        if actor in crew_set.refused_chain(conn, str(held), crews=crews, seen=seen):
            return StepRefusal("forbidden", MSG_ASSIGNEE)
    if phase == CONFIRM:
        other = {**step, "own": item.assignment_id or ""}
        if conn.execute(_OPEN_SQL, other).first() is not None:
            return StepRefusal("state", MSG_CONFIRM_ASSIGNMENT)
    return None


def guard(
    conn: Connection, actor: str, phase: str, items: Sequence[StepAsk]
) -> dict[StepAsk, StepRefusal]:
    found: dict[StepAsk, StepRefusal] = {}
    crews: dict[str, crew_set.CrewSpans] = {}  # each crew is folded once
    for item in items:
        if (refusal := _refusal(conn, actor, phase, item, crews)) is not None:
            found[item] = refusal
    return found
