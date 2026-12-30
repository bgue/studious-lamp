"""The step guard of assignments (entry point ``assign``; ADR-0070 d4).

It reads every assignment, whoever may see it: a hidden one still counts. A refusal names no
assignment and no person.
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import Connection, text
from tl_mod_route.errors import MSG_ASSIGNEE, MSG_ASSIGNMENT_MISMATCH
from tl_mod_route.step_guards import CONFIRM, RECORD, StepAsk, StepRefusal

from tl_mod_assign.errors import MSG_CONFIRM_ASSIGNMENT
from tl_mod_assign.names import ACCEPTED, ASSIGNMENT_TABLE, LINE_STEP, LINE_TABLE, OFFERED
from tl_mod_assign.views import OPEN_STATES

#: The assignments with a line for one step. A state not yet moved has no status: it is Offered.
_OF_STEP = (
    f"SELECT 1 FROM {ASSIGNMENT_TABLE} a JOIN cur_core_record r ON r.id = a.id "
    f"JOIN {LINE_TABLE} l ON l.assignment_id = a.id "
    f"WHERE l.kind = '{LINE_STEP}' AND l.traveler_id = :traveler AND l.step_key = :step"
)
_STATE = f"COALESCE(r.status, '{OFFERED}')"
_CITED_SQL = text(
    f"{_OF_STEP} AND a.id = :assignment AND a.scope = :scope AND a.assignee_id = :actor "
    f"AND {_STATE} = '{ACCEPTED}'"
)
_ASSIGNEE_SQL = text(f"{_OF_STEP} AND a.assignee_id = :actor")
_OPEN_SQL = text(
    f"{_OF_STEP} AND a.id <> :own "
    f"AND {_STATE} IN ({', '.join(f"'{state}'" for state in OPEN_STATES)})"
)


def _refusal(conn: Connection, actor: str, phase: str, item: StepAsk) -> StepRefusal | None:
    step = {"traveler": item.traveler_id, "step": item.step_key}
    if phase == RECORD:
        cited = {**step, "assignment": item.assignment_id, "scope": item.scope, "actor": actor}
        if conn.execute(_CITED_SQL, cited).first() is None:
            return StepRefusal("rule", MSG_ASSIGNMENT_MISMATCH)
        return None
    # in any state, a cancelled one included: the work may have been done before it ended
    if conn.execute(_ASSIGNEE_SQL, {**step, "actor": actor}).first() is not None:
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
    for item in items:
        if (refusal := _refusal(conn, actor, phase, item)) is not None:
            found[item] = refusal
    return found
