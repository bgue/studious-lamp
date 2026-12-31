"""Open a new attempt of a signed step, on a traveler that may be Complete (ADR-0090 d5).

No command of the route module: the module that owns the signature calls it from its own command,
which asks its own access word first. The old attempt's events stay as they are. The new attempt
has no fact and no signature, so it is recorded and confirmed again: its doers are the people who
record it (the doer set is per attempt), and every hold of the step is asked again.
"""

from __future__ import annotations

from tl_core.ledger import Event, NewEvent
from tl_core.services.commands import Command
from tl_core.uow import UnitOfWork

from tl_mod_route.credit_source import recompute_for_traveler
from tl_mod_route.errors import (
    MSG_ATTEMPT_OPEN,
    MSG_NO_STEP,
    MSG_TRAVELER_STATE,
    RouteRuleError,
    RouteStateError,
)
from tl_mod_route.handlers.common import append, move, silent
from tl_mod_route.handlers.confirm import require_sign
from tl_mod_route.names import (
    COMPLETE,
    CONFIRMED,
    IN_PROGRESS,
    STEP_ADDED,
    T_REOPEN,
    TRAVELER,
    WAIVED,
)
from tl_mod_route.readiness import TravelerRow
from tl_mod_route.route_source import route_of, step_def


def reopen_step(
    uow: UnitOfWork, cmd: Command, traveler: TravelerRow, step_key: str, cause_ref: str
) -> list[Event]:
    """Append ``Step.Added`` with the next attempt of a confirmed or waived step, moving a
    Complete traveler back to In progress. ``traveler`` was read as the actor and ``cause_ref``
    is a record every reader of the traveler reads: the caller's to see to. The actor needs the
    step's sign word."""
    if traveler.status not in (COMPLETE, IN_PROGRESS):
        raise RouteStateError(MSG_TRAVELER_STATE)
    step = step_def(route_of(traveler), step_key)
    if step is None:
        raise RouteRuleError(MSG_NO_STEP)
    latest = traveler.rows.get(step_key)
    if latest is None or latest.state not in (CONFIRMED, WAIVED):
        raise RouteStateError(MSG_ATTEMPT_OPEN)
    require_sign(uow.conn(), cmd.actor, traveler, step)
    events: list[Event] = []
    if traveler.status == COMPLETE:
        events += move(uow, cmd, traveler.id, T_REOPEN).events
    planned = next(s for s in traveler.steps if s["key"] == step_key).get("quantity_planned")
    added = append(
        uow,
        cmd,
        traveler.id,
        TRAVELER,
        [
            NewEvent(
                event_type=STEP_ADDED,
                payload=silent(
                    {
                        "record_id": traveler.id,
                        "step_key": step_key,
                        "attempt": latest.attempt + 1,
                        "cause_ref": cause_ref,
                        **({} if planned is None else {"quantity_planned": planned}),
                        "added_by": cmd.actor,
                    }
                ),
            )
        ],
    )
    return [*events, *added.events, *recompute_for_traveler(uow, cmd, traveler.id)]
