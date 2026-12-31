"""Waive a step, add one, void the traveler (ADR-0051 decision 8); set where it is (ADR-0070 d5).

Each is an act on a traveler that still takes steps (Open or In progress; waive and add need its
route too, voiding does not). A waived step counts as
passed for readiness and completion and earns no credit. ``Step.Added`` opens attempt n+1 of a
finished step, or attempt 1 of a step the traveler left out. A voided traveler leaves its gate
inspections and assignments as they are.
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import Connection
from tl_core import confidentiality
from tl_core.auth.errors import ForbiddenError
from tl_core.confidentiality import use_viewer
from tl_core.constraints.guard import open_blocking
from tl_core.ledger import Event, NewEvent
from tl_core.routes import RouteDef, StepDef
from tl_core.services.commands import Command, CommandResult
from tl_core.services.errors import RecordNotFoundError
from tl_core.uow import UnitOfWork

from tl_mod_route import step_guards
from tl_mod_route.commands import AddStep, SetTravelerLocation, VoidTraveler, WaiveStep
from tl_mod_route.credit_source import recompute_for_traveler
from tl_mod_route.errors import (
    MSG_ATTEMPT_OPEN,
    MSG_BLOCKED,
    MSG_DOER,
    MSG_HELD,
    MSG_INSPECTION_STEP,
    MSG_LINKED,
    MSG_NO_STEP,
    MSG_NOT_DONE,
    MSG_NOT_WAIVABLE,
    MSG_SIGNED_AFTER,
    MSG_STRICT,
    MSG_TRAVELER_STATE,
    MSG_UNKNOWN,
    MSG_WAIVE_UNDONE,
    OWNED_TRAVELER,
    RouteRuleError,
    RouteStateError,
)
from tl_mod_route.handlers.attest import require_attest
from tl_mod_route.handlers.common import (
    append,
    attempt_facts,
    correlated,
    doer_set,
    facts_of,
    load_record,
    load_traveler,
    move,
    require_project,
    sheet_authors,
    silent,
    version_of,
)
from tl_mod_route.handlers.confirm import (
    complete_if_finished,
    is_ordered,
    require_not_redone,
    require_sign,
    require_signed_before,
    steps_before,
)
from tl_mod_route.handlers.step import evidence_audience, live_traveler, view_of, views_for
from tl_mod_route.names import (
    COMPLETE,
    CONFIRMED,
    HELD,
    IN_PROGRESS,
    OPEN,
    START_PHASE,
    STEP_ADDED,
    STEP_VOID,
    STEP_WAIVED,
    STRICT,
    SYSTEM,
    T_START,
    T_VOID,
    TRAVELER,
    TRAVELER_LOCATION_SET,
    TRAVELER_VOIDED,
    WAIVED,
)
from tl_mod_route.readiness import StepView, TravelerRow, linked_of
from tl_mod_route.route_source import step_def
from tl_mod_route.step_guards import StepAsk
from tl_mod_route.subjects import subjects


def check_waive(
    conn: Connection,
    *,
    actor: str,
    traveler: TravelerRow,
    route: RouteDef,
    views: Sequence[StepView],
    step_key: str,
    attempt: int,
) -> StepView:
    """Everything that must hold before ``actor`` waives the open attempt of a step. Raises;
    writes nothing."""
    if route.dial == STRICT:
        raise RouteRuleError(MSG_STRICT)
    view = view_of(list(views), step_key)
    step = step_def(route, step_key)
    assert step is not None
    if step.inspection is not None:
        raise RouteRuleError(MSG_INSPECTION_STEP)
    if view.state == HELD:
        raise RouteStateError(MSG_HELD)
    if view.state in (CONFIRMED, WAIVED, STEP_VOID):
        raise RouteStateError(MSG_NOT_WAIVABLE)
    if view.attempt != attempt:
        raise RouteStateError(MSG_NOT_DONE)
    require_sign(conn, actor, traveler, step)
    if step_key in linked_of(conn, traveler):
        raise RouteStateError(MSG_LINKED)
    facts = facts_of(conn, traveler.id)
    signed_system = step.sign is not None and traveler.subject_type == SYSTEM
    if signed_system and not attempt_facts(facts, step_key, view.attempt):
        raise RouteStateError(MSG_WAIVE_UNDONE)
    doers: set[str] = set()
    for each in range(1, view.attempt + 1):  # a waiver passes over the work of every attempt
        doers |= doer_set(facts, step_key, each)
        doers |= sheet_authors(conn, attempt_facts(facts, step_key, each), must_read=True)
    if actor in doers:
        raise ForbiddenError(MSG_DOER)
    try:
        item = StepAsk(traveler.scope, traveler.id, step_key, None)
        step_guards.ask(conn, actor, step_guards.WAIVE, [item])
    except ForbiddenError:  # a waiver answers the assignee as it answers a doer
        raise ForbiddenError(MSG_DOER) from None
    require_signed_before(route, views, step, ordered=is_ordered(traveler))
    if signed_system:  # a waiver signs too: not on work from before an earlier step was done again
        require_not_redone(route, facts, step, view.attempt)
    if traveler.status == OPEN and open_blocking(conn, traveler.id, START_PHASE):
        raise RouteStateError(MSG_BLOCKED)
    return view


def handle_waive_step(uow: UnitOfWork, cmd: WaiveStep) -> CommandResult:
    """Waive the open attempt of a step, as someone who did no attempt of it and is not assigned
    to it."""
    require_project(cmd)
    cmd = correlated(cmd)
    traveler, route = live_traveler(uow, cmd.scope, cmd.traveler_id)
    view = check_waive(
        uow.conn(),
        actor=cmd.actor,
        traveler=traveler,
        route=route,
        views=views_for(uow, traveler, route),
        step_key=cmd.step_key,
        attempt=cmd.attempt,
    )
    step = step_def(route, cmd.step_key)
    assert step is not None
    attest = require_attest(uow.conn(), traveler, step, cmd.attest_hash)
    waived = append(
        uow,
        cmd,
        traveler.id,
        TRAVELER,
        [
            NewEvent(
                event_type=STEP_WAIVED,
                payload=silent(
                    {
                        "record_id": traveler.id,
                        "step_key": cmd.step_key,
                        "attempt": view.attempt,
                        "reason": cmd.reason,
                        "waived_by": cmd.actor,
                        **({} if attest is None else {"attest": attest}),
                    }
                ),
            )
        ],
    )
    events = list(waived.events)
    if traveler.status == OPEN:
        events += move(uow, cmd, traveler.id, T_START).events
    events += complete_if_finished(uow, cmd, traveler.id)
    return CommandResult(
        stream_id=traveler.id, key=None, version=version_of(uow, traveler.id), events=events
    )


def _require_cause(uow: UnitOfWork, cmd: AddStep, traveler_id: str) -> None:
    """``cause_ref`` goes into the history: the actor and every reader of the traveler must be able
    to read it (``evidence_audience``). The traveler itself calls for nothing. One text for every
    failure."""
    if cmd.cause_ref == traveler_id:
        raise RecordNotFoundError(MSG_UNKNOWN)
    load_record(uow, cmd.scope, cmd.cause_ref)
    check_cause_audience(uow.conn(), cmd.cause_ref, traveler_id)


def check_cause_audience(conn: Connection, cause_ref: str, traveler_id: str) -> None:
    """Every reader of the traveler can read the cause."""
    audience = evidence_audience(conn, traveler_id)
    if audience is None:
        raise RecordNotFoundError(MSG_UNKNOWN)
    with use_viewer(audience):
        if confidentiality.is_hidden(conn, cause_ref):
            raise RecordNotFoundError(MSG_UNKNOWN)


def _planned(uow: UnitOfWork, traveler: TravelerRow) -> str | None:
    """The quantity of the subject, as ``CreateTraveler`` plans it."""
    entry = subjects()[traveler.subject_type]
    if entry.quantity_field is None:
        return None
    found = entry.values(uow.conn(), traveler.subject_id).get(entry.quantity_field)
    return None if found is None else str(found)


def check_add(
    conn: Connection, *, actor: str, traveler: TravelerRow, route: RouteDef, step_key: str
) -> tuple[StepDef, int]:
    """The step and the attempt ``actor`` may open now. Raises; writes nothing."""
    step = step_def(route, step_key)
    if step is None:
        raise RouteRuleError(MSG_NO_STEP)
    if step.inspection is not None:
        raise RouteRuleError(MSG_INSPECTION_STEP)
    line = next(s for s in traveler.steps if s["key"] == step_key)
    attempt = 1
    if line["included"]:
        latest = traveler.rows.get(step_key)
        if latest is None or latest.state not in (CONFIRMED, WAIVED):
            raise RouteStateError(MSG_ATTEMPT_OPEN)
        attempt = latest.attempt + 1
    require_sign(conn, actor, traveler, step)
    if traveler.subject_type == SYSTEM:
        _refuse_signed_after(traveler, route, step_key)
    return step, attempt


def _refuse_signed_after(traveler: TravelerRow, route: RouteDef, step_key: str) -> None:
    """A turnover signature ends by its withdrawal only, with a reason (ADR-0090 d5): no attempt is
    added to a step that stands signed, nor to one a standing signature rests on."""
    for step in route.steps:
        latest = traveler.rows.get(step.key)
        if step.sign is None or latest is None or latest.state not in (CONFIRMED, WAIVED):
            continue
        if step_key == step.key or step_key in steps_before(route, step.key):
            raise RouteStateError(MSG_SIGNED_AFTER)


def handle_add_step(uow: UnitOfWork, cmd: AddStep) -> CommandResult:
    """Open another attempt of a finished step, or include a step the traveler left out."""
    require_project(cmd)
    cmd = correlated(cmd)
    traveler, route = live_traveler(uow, cmd.scope, cmd.traveler_id)
    step, attempt = check_add(
        uow.conn(), actor=cmd.actor, traveler=traveler, route=route, step_key=cmd.step_key
    )
    line = next(s for s in traveler.steps if s["key"] == cmd.step_key)
    planned: str | None = None
    if line["included"]:
        planned = line.get("quantity_planned")
    elif step.quantity is not None:
        planned = _planned(uow, traveler)
    _require_cause(uow, cmd, traveler.id)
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
                        "step_key": cmd.step_key,
                        "attempt": attempt,
                        "cause_ref": cmd.cause_ref,
                        **({} if planned is None else {"quantity_planned": planned}),
                        "added_by": cmd.actor,
                    }
                ),
            )
        ],
    )
    events = [*added.events, *recompute_for_traveler(uow, cmd, traveler.id)]
    return CommandResult(
        stream_id=traveler.id, key=None, version=version_of(uow, traveler.id), events=events
    )


def void_traveler(
    uow: UnitOfWork, cmd: Command, traveler: TravelerRow, reason: str, *, finished: bool = False
) -> list[Event]:
    """Void a traveler that is Open or In progress, as ``cmd``'s actor; with ``finished``, a
    Complete one too (``completions.RedoItrs``). The caller has decided who may: ``VoidTraveler``,
    and the quality module for an issue's traveler (ADR-0051 d10)."""
    takes = (OPEN, IN_PROGRESS, COMPLETE) if finished else (OPEN, IN_PROGRESS)
    if traveler.status not in takes:
        raise RouteStateError(MSG_TRAVELER_STATE)
    voided = append(
        uow,
        cmd,
        traveler.id,
        TRAVELER,
        [
            NewEvent(
                event_type=TRAVELER_VOIDED,
                payload=silent(
                    {"record_id": traveler.id, "reason": reason, "voided_by": cmd.actor}
                ),
            )
        ],
    )
    events = list(voided.events)
    events += move(uow, cmd, traveler.id, T_VOID).events
    events += recompute_for_traveler(uow, cmd, traveler.id)  # the item is the rules' again
    return events


def handle_set_traveler_location(uow: UnitOfWork, cmd: SetTravelerLocation) -> CommandResult:
    """Note where the carried thing is. Readiness, credit and flags stay as they are."""
    require_project(cmd)
    cmd = correlated(cmd)
    traveler = load_traveler(uow, cmd.scope, cmd.traveler_id)
    if traveler.status not in (OPEN, IN_PROGRESS):
        raise RouteStateError(MSG_TRAVELER_STATE)
    payload: dict[str, object] = {
        "record_id": traveler.id,
        "location_ref": cmd.location_ref,
        "set_by": cmd.actor,
    }
    event = NewEvent(event_type=TRAVELER_LOCATION_SET, payload=silent(payload))
    done = append(uow, cmd, traveler.id, TRAVELER, [event])
    return CommandResult(
        stream_id=traveler.id, key=None, version=done.new_version, events=list(done.events)
    )


def handle_void_traveler(uow: UnitOfWork, cmd: VoidTraveler) -> CommandResult:
    """Void the traveler; its subject may take a new one. Its route is not read: a traveler whose
    pack version is retired is voided like any other."""
    require_project(cmd)
    cmd = correlated(cmd)
    traveler = load_traveler(uow, cmd.scope, cmd.traveler_id)
    if traveler.subject_type in OWNED_TRAVELER:
        raise RouteRuleError(OWNED_TRAVELER[traveler.subject_type])
    events = void_traveler(uow, cmd, traveler, cmd.reason)
    return CommandResult(
        stream_id=traveler.id, key=None, version=version_of(uow, traveler.id), events=events
    )
