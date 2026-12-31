"""ConfirmAssignment: confirm a done assignment and each step fact under it, all or nothing.

The actor holds ``assign.confirm`` (the command's word) and ``route.step.confirm`` (checked here,
the fixed text names no word): neither implies the other. The actor is not in the refused set
(``crew_set.refused_chain``) and not a doer of any line. Each step line goes through the checks of
``ConfirmStep`` (``tl_mod_route.handlers.confirm.check_step``); every line is checked before
anything is written, and a refusal anywhere rolls the whole unit back.
``Step.Confirmed`` is written per line and
``Assignment.Confirmed`` carries ``step_confirmations``.
"""

from __future__ import annotations

from tl_core.auth.access_words import table_word
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, holds_word
from tl_core.ledger import Event, NewEvent, iso_utc
from tl_core.services.commands import CommandResult
from tl_core.uow import UnitOfWork
from tl_core.util import utcnow
from tl_mod_route.credit_source import recompute_for_traveler
from tl_mod_route.handlers.attest import declared
from tl_mod_route.handlers.common import append as append_route
from tl_mod_route.handlers.common import facts_of, load_traveler
from tl_mod_route.handlers.confirm import check_step, complete_if_finished, confirmed_event
from tl_mod_route.handlers.step import live_traveler, views_for
from tl_mod_route.names import STEP_CONFIRM, TRAVELER
from tl_mod_route.route_source import step_def

from tl_mod_assign import crew_set
from tl_mod_assign.commands import ConfirmAssignment
from tl_mod_assign.errors import (
    MSG_BOTH_WORDS,
    MSG_DOER,
    MSG_SEEN_LINES,
    MSG_SIGN_ON_TRAVELER,
    MSG_STATE,
    AssignRuleError,
    AssignStateError,
)
from tl_mod_assign.handlers.common import (
    append,
    correlated,
    load_assignment,
    move,
    require_project,
    silent,
    version_of,
)
from tl_mod_assign.names import (
    ASSIGNMENT,
    ASSIGNMENT_CONFIRMED,
    DONE,
    ROUTE_MODULE,
    T_CONFIRM,
)


def handle_confirm_assignment(uow: UnitOfWork, cmd: ConfirmAssignment) -> CommandResult:
    """Done to Confirmed, with every step line confirmed in the same unit of work."""
    require_project(cmd)
    cmd = correlated(cmd)
    conn = uow.conn()
    # the second word, before anything of the assignment is read: a fixed text that names no word
    if not holds_word(
        conn,
        holder_for_actor(conn, cmd.actor),
        scope=cmd.scope,
        module=ROUTE_MODULE,
        word=table_word(STEP_CONFIRM),
    ):
        raise ForbiddenError(MSG_BOTH_WORDS)
    item = load_assignment(uow, cmd.scope, cmd.assignment_id)
    if item.state != DONE:
        raise AssignStateError(MSG_STATE)
    if cmd.actor in crew_set.refused_chain(conn, item.id):
        raise ForbiddenError(MSG_DOER)
    wanted = {(line.traveler_id, line.step_key) for line in item.step_lines}
    given = {(s.traveler_id, s.step_key): s for s in cmd.seen}
    if len(given) != len(cmd.seen) or set(given) != wanted:
        raise AssignRuleError(MSG_SEEN_LINES)
    confirmations: list[dict[str, object]] = []
    new_events: list[NewEvent] = []
    traveler_id = item.traveler_id
    if item.step_lines:
        assert traveler_id is not None
        traveler, route = live_traveler(uow, cmd.scope, traveler_id)
        views = views_for(uow, traveler, route)
        facts = facts_of(conn, traveler.id)
        for line in item.step_lines:
            seen = given[(line.traveler_id, line.step_key)]
            check_step(
                conn,
                actor=cmd.actor,
                traveler=traveler,
                route=route,
                views=views,
                facts=facts,
                step_key=line.step_key,
                attempt=seen.attempt,
                seen=seen.seen_fact_event_ids,
                assignment_id=item.id,
            )
            step = step_def(route, line.step_key)
            # this command carries no sign code, so it signs no step that needs one
            if step is not None and declared(traveler.subject_type, step) is not None:
                raise AssignStateError(MSG_SIGN_ON_TRAVELER)
            new_events.append(
                confirmed_event(
                    traveler.id,
                    line.step_key,
                    seen.attempt,
                    seen.seen_fact_event_ids,
                    cmd.actor,
                    item.id,
                )
            )
            confirmations.append(
                {"traveler_id": traveler.id, "step_key": line.step_key, "attempt": seen.attempt}
            )
    events: list[Event] = []
    if new_events:
        assert traveler_id is not None
        load_traveler(uow, cmd.scope, traveler_id)
        events += append_route(uow, cmd, traveler_id, TRAVELER, new_events).events
        events += complete_if_finished(uow, cmd, traveler_id)
        events += recompute_for_traveler(uow, cmd, traveler_id)  # once, after every step line
    done = append(
        uow,
        cmd,
        item.id,
        ASSIGNMENT,
        [
            NewEvent(
                event_type=ASSIGNMENT_CONFIRMED,
                payload=silent(
                    {
                        "record_id": item.id,
                        "confirmed_by": cmd.actor,
                        "at": iso_utc(utcnow()),
                        "step_confirmations": confirmations,
                    }
                ),
            )
        ],
    )
    moved = move(uow, cmd, item.id, T_CONFIRM)
    return CommandResult(
        stream_id=item.id,
        key=None,
        version=version_of(uow, item.id),
        events=[*events, *done.events, *moved.events],
    )
