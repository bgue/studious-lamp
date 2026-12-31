"""OfferAssignment: offer lines of work to a person or a crew for a window of days.

A person assignee is an account (``user:<name>``, active, a person) that may read the traveler of
each step line; a crew is one of the project, Active, with a foreman today, whose members of today
and of the window may all read it. Any other answer is the one text an unknown account gets
(L-P1-I7A-15). The step lines
of one offer belong to one traveler that is Open or In progress, each names an included step that
is ``ready`` or ``not_ready``, and a step is on at most one open assignment. A step signed with a
code (``TravelerSubject.attest``) is signed on its traveler and is not offered. The record is made
first and ``Assignment.Offered`` is a second append of the same unit (the event names the
record's id).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import bindparam, text
from tl_core import confidentiality
from tl_core.auth.names import actor_for
from tl_core.auth.queries import find_account
from tl_core.ledger import NewEvent
from tl_core.services.commands import CommandResult
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.records import create_module_record
from tl_core.subject_chain import is_issue_traveler, is_long_traveler
from tl_core.uow import UnitOfWork
from tl_mod_route.errors import MSG_TRAVELER_STATE
from tl_mod_route.handlers.attest import declared
from tl_mod_route.handlers.common import load_record, load_traveler, record_state
from tl_mod_route.handlers.step import views_for
from tl_mod_route.names import (
    ASSIGNMENT_LINE_TABLE,
    ASSIGNMENT_OPEN_STATES,
    ASSIGNMENT_TABLE,
    IN_PROGRESS,
    NOT_READY,
    OPEN,
    READY,
)
from tl_mod_route.route_source import route_of, step_def

from tl_mod_assign import crew_set
from tl_mod_assign.commands import OfferAssignment
from tl_mod_assign.errors import (
    MSG_LINES,
    MSG_LONG_TRAVELER,
    MSG_ONE_TRAVELER,
    MSG_SIGN_ON_TRAVELER,
    MSG_STATE,
    MSG_STEP_NOT_OFFERABLE,
    MSG_STEP_ON_ASSIGNMENT,
    MSG_UNKNOWN_ASSIGNEE,
    MSG_WINDOW,
    AssignRuleError,
    AssignStateError,
)
from tl_mod_assign.handlers.common import (
    append,
    correlated,
    load_assignment,
    require_project,
    silent,
)
from tl_mod_assign.names import (
    ASSIGNMENT,
    ASSIGNMENT_OFFERED,
    CANCELLED,
    CREW,
    CREW_ACTIVE,
    CREW_KIND,
    DECLINED,
    LINE_STEP,
    LINE_WORK,
    MISSED,
)

_OPEN_LINE_SQL = text(
    f"SELECT a.id FROM {ASSIGNMENT_LINE_TABLE} l "
    f"JOIN {ASSIGNMENT_TABLE} a ON a.id = l.assignment_id "
    "JOIN cur_core_record r ON r.id = a.id WHERE l.kind = 'step' AND l.traveler_id = :traveler "
    "AND l.step_key = :step AND COALESCE(r.status, 'Offered') IN :states"
).bindparams(bindparam("states", expanding=True))
MAX_TITLE = 200


def _assignee(conn: Any, assignee_id: str) -> str:
    """The actor text of an active person account; ``AssignRuleError`` (one text) otherwise."""
    name = assignee_id.removeprefix("user:") if assignee_id.startswith("user:") else None
    account = None if not name else find_account(conn, username=name)
    if account is None or account.status != "active" or account.kind != "person":
        raise AssignRuleError(MSG_UNKNOWN_ASSIGNEE)
    if actor_for(account.kind, account.username) != assignee_id:
        raise AssignRuleError(MSG_UNKNOWN_ASSIGNEE)
    return assignee_id


def _crew(
    uow: UnitOfWork, scope: str, crew_id: str, first: str, last: str
) -> tuple[str, frozenset[str]]:
    """What an offer to a crew names it, and who of it must read the work: every account that is
    a member or the foreman today or on a day of the window. A crew that is absent, hidden, of
    another project, disbanded or without a foreman today is an unknown account."""
    conn = uow.conn()
    try:
        crew = load_record(uow, scope, crew_id, (CREW,))
    except RecordNotFoundError:
        raise AssignRuleError(MSG_UNKNOWN_ASSIGNEE) from None
    day = crew_set.today(conn, scope)
    spans = crew_set.spans_of(conn, crew.id)
    if record_state(conn, crew.id, CREW_ACTIVE) != CREW_ACTIVE or not spans.foreman_on(day):
        raise AssignRuleError(MSG_UNKNOWN_ASSIGNEE)
    readers = spans.anyone_within(day, day)
    readers |= spans.anyone_within(first, last)
    return f"{crew.key} {crew.title}", readers


def check_assignee(
    uow: UnitOfWork, scope: str, kind: str, assignee_id: str, first: str, last: str
) -> tuple[str, frozenset[str]]:
    """The assignee who can take work for the days ``first`` to ``last``: what an assignment calls
    them, and the accounts that must be able to read it. ``AssignRuleError`` (one text)
    otherwise."""
    if kind == CREW_KIND:
        return _crew(uow, scope, assignee_id, first, last)
    actor = _assignee(uow.conn(), assignee_id)
    return actor.removeprefix("user:"), frozenset({actor})


def require_readers(conn: Any, traveler_id: str, readers: frozenset[str]) -> None:
    """Every one of ``readers`` may read the traveler: an account that cannot is an unknown
    account (L-P1-I7A-15)."""
    if any(
        confidentiality.is_hidden(conn, traveler_id, confidentiality.viewer_for_actor(conn, reader))
        for reader in sorted(readers)
    ):
        raise AssignRuleError(MSG_UNKNOWN_ASSIGNEE)


def handle_offer_assignment(uow: UnitOfWork, cmd: OfferAssignment) -> CommandResult:
    """Offer an assignment (state Offered), numbered per project."""
    require_project(cmd)
    cmd = correlated(cmd)
    conn = uow.conn()
    assignee = cmd.assignee_id
    named, readers = check_assignee(
        uow, cmd.scope, cmd.assignee_kind, assignee, cmd.window_start, cmd.window_end
    )
    if cmd.window_end < cmd.window_start:
        raise AssignRuleError(MSG_WINDOW)
    if cmd.reassigned_from is not None:
        replaced = load_assignment(uow, cmd.scope, cmd.reassigned_from)
        if replaced.state not in (DECLINED, MISSED, CANCELLED):
            raise AssignStateError(MSG_STATE)
    step_lines = [line for line in cmd.lines if line.kind == LINE_STEP]
    travelers = {line.traveler_id for line in step_lines}
    if len(travelers) > 1:
        raise AssignRuleError(MSG_ONE_TRAVELER)
    keys = [(line.traveler_id, line.step_key) for line in step_lines]
    if len(set(keys)) != len(keys):
        raise AssignStateError(MSG_STEP_ON_ASSIGNMENT)
    traveler_id: str | None = None
    if travelers:
        (wanted,) = travelers
        assert wanted is not None
        traveler = load_traveler(uow, cmd.scope, wanted)
        traveler_id = traveler.id
        if is_long_traveler(conn, traveler.id) or is_issue_traveler(conn, traveler.id):
            raise AssignRuleError(MSG_LONG_TRAVELER)
        require_readers(conn, traveler.id, readers)
        if traveler.status not in (OPEN, IN_PROGRESS):
            raise AssignStateError(MSG_TRAVELER_STATE)
        route = route_of(traveler)
        views = views_for(uow, traveler, route)
        for _, key in keys:
            assert key is not None
            view = next((v for v in views if v.key == key), None)
            step = step_def(route, key)
            if (
                view is None
                or step is None
                or step.inspection is not None
                or view.state not in (READY, NOT_READY)
            ):
                raise AssignRuleError(MSG_STEP_NOT_OFFERABLE)
            # the assignment's confirm carries no code: the work would end where it cannot go on
            if declared(traveler.subject_type, step) is not None:
                raise AssignStateError(MSG_SIGN_ON_TRAVELER)
            if conn.execute(
                _OPEN_LINE_SQL,
                {"traveler": traveler.id, "step": key, "states": list(ASSIGNMENT_OPEN_STATES)},
            ).first():
                raise AssignStateError(MSG_STEP_ON_ASSIGNMENT)
    lines: list[dict[str, Any]] = []
    for line in cmd.lines:
        if line.kind == LINE_STEP:
            lines.append({"kind": LINE_STEP, "traveler_id": traveler_id, "step_key": line.step_key})
        elif line.kind == LINE_WORK:
            work: dict[str, Any] = {"kind": LINE_WORK, "text": line.text}
            if line.qty is not None:
                work["qty"] = line.qty
            if line.unit is not None:
                work["unit"] = line.unit
            lines.append(work)
        else:  # pragma: no cover - the model allows two kinds
            raise AssignRuleError(MSG_LINES)
    made = create_module_record(
        uow,
        cmd,
        record_type=ASSIGNMENT,
        title=f"Work for {named}"[:MAX_TITLE],
        key=None,
    )
    offered = append(
        uow,
        cmd,
        made.stream_id,
        ASSIGNMENT,
        [
            NewEvent(
                event_type=ASSIGNMENT_OFFERED,
                payload=silent(
                    {
                        "record_id": made.stream_id,
                        "traveler_id": traveler_id,
                        "assignee_kind": cmd.assignee_kind,
                        "assignee_id": assignee,
                        "window_start": cmd.window_start,
                        "window_end": cmd.window_end,
                        "shift": cmd.shift,
                        "place": cmd.place,
                        "location_ref": cmd.location_ref,
                        "offered_by": cmd.actor,
                        "lines": lines,
                        **(
                            {}
                            if cmd.reassigned_from is None
                            else {"reassigned_from": cmd.reassigned_from}
                        ),
                    }
                ),
            )
        ],
    )
    return CommandResult(
        stream_id=made.stream_id,
        key=made.key,
        version=offered.new_version,
        events=[*made.events, *offered.events],
    )
