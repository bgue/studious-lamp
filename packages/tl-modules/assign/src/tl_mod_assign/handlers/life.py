"""Accept, decline, counter, answer, mark done and cancel an assignment: the acts of its life before
the confirmation.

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
from tl_mod_route.readiness import load_row

from tl_mod_assign import crew_set
from tl_mod_assign.commands import (
    AcceptAssignment,
    AnswerCounter,
    CancelAssignment,
    CounterAssignment,
    DeclineAssignment,
    MarkAssignmentDone,
)
from tl_mod_assign.errors import (
    MSG_LINES_NOT_RECORDED,
    MSG_NOT_ASSIGNEE,
    MSG_NOT_DECIDER,
    MSG_NOT_FOREMAN,
    MSG_NOT_OFFERER,
    MSG_OWN_WORK,
    MSG_STATE,
    MSG_WINDOW,
    AssignRuleError,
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
from tl_mod_assign.handlers.offer import check_assignee, require_readers
from tl_mod_assign.names import (
    ACCEPTED,
    ASSIGNMENT,
    ASSIGNMENT_ACCEPTED,
    ASSIGNMENT_CANCELLED,
    ASSIGNMENT_COUNTER_ANSWERED,
    ASSIGNMENT_COUNTERED,
    ASSIGNMENT_DECLINED,
    ASSIGNMENT_DONE,
    COUNTERED,
    CREW_KIND,
    DONE,
    OFFERED,
    PERSON,
    T_ACCEPT,
    T_CANCEL,
    T_COUNTER,
    T_COUNTER_ACCEPTED,
    T_COUNTER_REJECTED,
    T_DECLINE,
    T_DONE,
)

CONTROLLER_WORD = "controller"


def _require_state(item: Assignment, *states: str) -> None:
    if item.state not in states:
        raise AssignStateError(MSG_STATE)


def _require_may_accept(uow: UnitOfWork, item: Assignment, cmd: Command) -> None:
    """The person the work was offered to, or the foreman of the crew today."""
    if item.assignee_kind == PERSON:
        if item.assignee_id != cmd.actor:
            raise ForbiddenError(MSG_NOT_ASSIGNEE)
        return
    conn = uow.conn()
    spans = crew_set.spans_of(conn, item.assignee_id)
    day = crew_set.today(conn, cmd.scope)
    if cmd.actor not in spans.foreman_on(day):
        member = cmd.actor in spans.members_on(day)
        raise ForbiddenError(MSG_NOT_FOREMAN if member else MSG_NOT_ASSIGNEE)


def _require_may_report(uow: UnitOfWork, item: Assignment, cmd: Command) -> None:
    """The person the work was offered to, or a member of the crew today."""
    if item.assignee_kind == PERSON:
        if item.assignee_id != cmd.actor:
            raise ForbiddenError(MSG_NOT_ASSIGNEE)
        return
    conn = uow.conn()
    day = crew_set.today(conn, cmd.scope)
    if cmd.actor not in crew_set.members_on(conn, item.assignee_id, day):
        raise ForbiddenError(MSG_NOT_ASSIGNEE)


def _moment(uow: UnitOfWork, cmd: Command) -> dict[str, str]:
    """``at`` and the site's calendar day of it, from one reading of the clock. The day is kept in
    the event: a setting changed or locked later cannot move it."""
    now = utcnow()
    return {"at": iso_utc(now), "day": crew_set.today(uow.conn(), cmd.scope, now)}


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
    """Offered to Accepted, by the person it was offered to or the crew's foreman."""
    require_project(cmd)
    cmd = correlated(cmd)
    item = load_assignment(uow, cmd.scope, cmd.assignment_id)
    _require_may_accept(uow, item, cmd)
    _require_state(item, OFFERED)
    event = NewEvent(
        event_type=ASSIGNMENT_ACCEPTED,
        payload=silent({"record_id": item.id, "accepted_by": cmd.actor, **_moment(uow, cmd)}),
    )
    return _act(uow, cmd, item, event, T_ACCEPT)


def handle_decline_assignment(uow: UnitOfWork, cmd: DeclineAssignment) -> CommandResult:
    """Offered or Countered to Declined, by whoever may accept it."""
    require_project(cmd)
    cmd = correlated(cmd)
    item = load_assignment(uow, cmd.scope, cmd.assignment_id)
    _require_may_accept(uow, item, cmd)
    _require_state(item, OFFERED, COUNTERED)
    event = NewEvent(
        event_type=ASSIGNMENT_DECLINED,
        payload=silent(
            {
                "record_id": item.id,
                "declined_by": cmd.actor,
                "reason": cmd.reason,
                **_moment(uow, cmd),
            }
        ),
    )
    return _act(uow, cmd, item, event, T_DECLINE)


def handle_counter_assignment(uow: UnitOfWork, cmd: CounterAssignment) -> CommandResult:
    """Offered to Countered, by whoever may accept it; the offered window stands until answered."""
    require_project(cmd)
    cmd = correlated(cmd)
    item = load_assignment(uow, cmd.scope, cmd.assignment_id)
    _require_may_accept(uow, item, cmd)
    _require_state(item, OFFERED)
    if cmd.window_end < cmd.window_start:
        raise AssignRuleError(MSG_WINDOW)
    event = NewEvent(
        event_type=ASSIGNMENT_COUNTERED,
        payload=silent(
            {
                "record_id": item.id,
                "countered_by": cmd.actor,
                "window_start": cmd.window_start,
                "window_end": cmd.window_end,
                "shift": cmd.shift,
                "reason": cmd.reason,
                "at": iso_utc(utcnow()),
            }
        ),
    )
    return _act(uow, cmd, item, event, T_COUNTER)


def _require_may_decide(uow: UnitOfWork, item: Assignment, cmd: Command) -> None:
    """The offerer or a controller, and nobody the assignment bars from signing its work or would
    bar once the proposal is accepted: of a crew, who is in it on any day from the earliest to the
    latest of today, the offered window and the proposed one."""
    conn = uow.conn()
    if item.offered_by != cmd.actor and not holds_word(
        conn,
        holder_for_actor(conn, cmd.actor),
        scope=cmd.scope,
        module="assign",
        word=CONTROLLER_WORD,
    ):
        raise ForbiddenError(MSG_NOT_DECIDER)
    barred = crew_set.refused_set(conn, item.id)
    if item.assignee_kind == CREW_KIND:
        day = crew_set.today(conn, cmd.scope)
        first = min(day, item.window_start, item.counter_start or day)
        last = max(day, item.window_end, item.counter_end or day)
        barred |= crew_set.spans_of(conn, item.assignee_id).anyone_within(first, last)
    if cmd.actor in barred:
        raise ForbiddenError(MSG_OWN_WORK)


def handle_answer_counter(uow: UnitOfWork, cmd: AnswerCounter) -> CommandResult:
    """Countered to Accepted on the proposed window, or back to Offered on the offered one."""
    require_project(cmd)
    cmd = correlated(cmd)
    item = load_assignment(uow, cmd.scope, cmd.assignment_id)
    _require_may_decide(uow, item, cmd)
    _require_state(item, COUNTERED)
    seen = (cmd.window_start or item.counter_start, cmd.window_end or item.counter_end)
    if seen != (item.counter_start, item.counter_end):
        raise AssignStateError(MSG_STATE)  # another proposal than the one the answer is about
    start, end, shift = item.window_start, item.window_end, item.shift
    if cmd.accept:
        assert item.counter_start is not None and item.counter_end is not None
        start, end = item.counter_start, item.counter_end
        shift = item.counter_shift or item.shift
        # the new window brings in whoever is in the crew then, and classes may have changed
        _, readers = check_assignee(
            uow, cmd.scope, item.assignee_kind, item.assignee_id, start, end
        )
        if item.traveler_id is not None:
            require_readers(uow.conn(), item.traveler_id, readers)
    event = NewEvent(
        event_type=ASSIGNMENT_COUNTER_ANSWERED,
        payload=silent(
            {
                "record_id": item.id,
                "answered_by": cmd.actor,
                "accept": cmd.accept,
                "window_start": start,
                "window_end": end,
                "shift": shift,
                **_moment(uow, cmd),
            }
        ),
    )
    transition = T_COUNTER_ACCEPTED if cmd.accept else T_COUNTER_REJECTED
    return _act(uow, cmd, item, event, transition)


def handle_mark_assignment_done(uow: UnitOfWork, cmd: MarkAssignmentDone) -> CommandResult:
    """Accepted to Done, by the assignee (a member of the crew), once each step line has a fact of
    its current attempt recorded under this assignment by one of the refused set (read from the
    ledger)."""
    require_project(cmd)
    cmd = correlated(cmd)
    item = load_assignment(uow, cmd.scope, cmd.assignment_id)
    _require_may_report(uow, item, cmd)
    _require_state(item, ACCEPTED)
    conn = uow.conn()
    theirs = crew_set.refused_set(conn, item.id)
    for traveler_id in sorted({line.traveler_id for line in item.step_lines}):
        facts = facts_of(conn, traveler_id)
        traveler = load_row(conn, traveler_id)
        rows = {} if traveler is None else traveler.rows
        for line in item.step_lines:
            if line.traveler_id != traveler_id:
                continue
            step = rows.get(line.step_key)
            if step is None or not any(
                f.step_key == line.step_key
                and f.attempt == step.attempt
                and f.assignment_id == item.id
                and f.recorded_by in theirs
                for f in facts
            ):
                raise AssignStateError(MSG_LINES_NOT_RECORDED)
    event = NewEvent(
        event_type=ASSIGNMENT_DONE,
        payload=silent({"record_id": item.id, "done_by": cmd.actor, **_moment(uow, cmd)}),
    )
    return _act(uow, cmd, item, event, T_DONE)


def handle_cancel_assignment(uow: UnitOfWork, cmd: CancelAssignment) -> CommandResult:
    """Offered, Countered, Accepted or Done to Cancelled, by the offerer or a controller."""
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
    _require_state(item, OFFERED, COUNTERED, ACCEPTED, DONE)  # Done: work that was refused
    event = NewEvent(
        event_type=ASSIGNMENT_CANCELLED,
        payload=silent(
            {
                "record_id": item.id,
                "cancelled_by": cmd.actor,
                "reason": cmd.reason,
                **_moment(uow, cmd),
            }
        ),
    )
    return _act(uow, cmd, item, event, T_CANCEL)
