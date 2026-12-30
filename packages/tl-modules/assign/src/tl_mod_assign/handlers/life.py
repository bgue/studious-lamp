"""Accept, mark done and cancel an assignment: the acts of its life before the confirmation.

Every state move is a ``by_module`` workflow transition in the same unit of work as the module's
own event. Who may act is read from the stored assignment, never from the body.
"""

from __future__ import annotations

from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, holds_word
from tl_core.ledger import NewEvent, iso_utc
from tl_core.services.commands import Command, CommandResult
from tl_core.uow import UnitOfWork
from tl_core.util import utcnow
from tl_mod_route.handlers.common import facts_of

from tl_mod_assign.commands import AcceptAssignment, CancelAssignment, MarkAssignmentDone
from tl_mod_assign.errors import (
    MSG_LINES_NOT_RECORDED,
    MSG_NOT_ASSIGNEE,
    MSG_NOT_OFFERER,
    MSG_STATE,
    AssignStateError,
)
from tl_mod_assign.handlers.common import (
    Assignment,
    append,
    correlated,
    load_assignment,
    move,
    require_project,
    silent,
    version_of,
)
from tl_mod_assign.names import (
    ACCEPTED,
    ASSIGNMENT,
    ASSIGNMENT_ACCEPTED,
    ASSIGNMENT_CANCELLED,
    ASSIGNMENT_DONE,
    DONE,
    OFFERED,
    T_ACCEPT,
    T_CANCEL,
    T_DONE,
)

CONTROLLER_WORD = "controller"


def _require_state(item: Assignment, *states: str) -> None:
    if item.state not in states:
        raise AssignStateError(MSG_STATE)


def _require_assignee(item: Assignment, cmd: Command) -> None:
    if item.assignee_id != cmd.actor:
        raise ForbiddenError(MSG_NOT_ASSIGNEE)


def _act(
    uow: UnitOfWork, cmd: Command, item: Assignment, event: NewEvent, transition: str
) -> CommandResult:
    done = append(uow, cmd, item.id, ASSIGNMENT, [event])
    moved = move(uow, cmd, item.id, transition)
    return CommandResult(
        stream_id=item.id,
        key=None,
        version=version_of(uow, item.id),
        events=[*done.events, *moved.events],
    )


def handle_accept_assignment(uow: UnitOfWork, cmd: AcceptAssignment) -> CommandResult:
    """Offered to Accepted, by the person it was offered to."""
    require_project(cmd)
    cmd = correlated(cmd)
    item = load_assignment(uow, cmd.scope, cmd.assignment_id)
    _require_assignee(item, cmd)
    _require_state(item, OFFERED)
    event = NewEvent(
        event_type=ASSIGNMENT_ACCEPTED,
        payload=silent({"record_id": item.id, "accepted_by": cmd.actor, "at": iso_utc(utcnow())}),
    )
    return _act(uow, cmd, item, event, T_ACCEPT)


def handle_mark_assignment_done(uow: UnitOfWork, cmd: MarkAssignmentDone) -> CommandResult:
    """Accepted to Done, by the assignee, once each step line has a fact recorded by the assignee
    under this assignment (read from the ledger)."""
    require_project(cmd)
    cmd = correlated(cmd)
    item = load_assignment(uow, cmd.scope, cmd.assignment_id)
    _require_assignee(item, cmd)
    _require_state(item, ACCEPTED)
    conn = uow.conn()
    for traveler_id in sorted({line.traveler_id for line in item.step_lines}):
        facts = facts_of(conn, traveler_id)
        for line in item.step_lines:
            if line.traveler_id != traveler_id:
                continue
            if not any(
                f.step_key == line.step_key
                and f.assignment_id == item.id
                and f.recorded_by == cmd.actor
                for f in facts
            ):
                raise AssignStateError(MSG_LINES_NOT_RECORDED)
    event = NewEvent(
        event_type=ASSIGNMENT_DONE,
        payload=silent({"record_id": item.id, "done_by": cmd.actor, "at": iso_utc(utcnow())}),
    )
    return _act(uow, cmd, item, event, T_DONE)


def handle_cancel_assignment(uow: UnitOfWork, cmd: CancelAssignment) -> CommandResult:
    """Offered, Accepted or Done to Cancelled, by the person who offered it or a controller."""
    require_project(cmd)
    cmd = correlated(cmd)
    item = load_assignment(uow, cmd.scope, cmd.assignment_id)
    if item.offered_by != cmd.actor and not holds_word(
        uow.conn(),
        holder_for_actor(uow.conn(), cmd.actor),
        scope=cmd.scope,
        module="assign",
        word=CONTROLLER_WORD,
    ):
        raise ForbiddenError(MSG_NOT_OFFERER)
    _require_state(item, OFFERED, ACCEPTED, DONE)  # Done: work that was refused
    event = NewEvent(
        event_type=ASSIGNMENT_CANCELLED,
        payload=silent({"record_id": item.id, "cancelled_by": cmd.actor, "reason": cmd.reason}),
    )
    return _act(uow, cmd, item, event, T_CANCEL)
