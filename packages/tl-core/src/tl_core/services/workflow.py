"""Workflow commands and queries: ``TransitionWorkflow`` and ``workflow_status`` (brief 8).

A transition is one ``Workflow.Transitioned`` event on the record's own stream, appended only when
every guard of the transition passes. A record whose ``status`` is null is in the definition's
``initial_state``; creating a record emits no transition.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel
from sqlalchemy import text

from tl_core import confidentiality, shown_state
from tl_core.ledger import NewEvent
from tl_core.modules import bound_psets, core_refusal, require_generic
from tl_core.services.commands import Command, CommandResult
from tl_core.services.errors import (
    GuardFailedError,
    InvalidStateError,
    NoWorkflowError,
    RecordNotFoundError,
    RecordVoidedError,
    UnknownTransitionError,
)
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid, utcnow
from tl_core.workflow.definition import WorkflowDefinition
from tl_core.workflow.engine import GuardResult, RecordFacts, conformance_in_state, evaluate_guards
from tl_core.workflow.provider import get_workflows

_RECORD_SQL = text(
    "SELECT id, key, type, scope, status, psets_json, voided, version, created_at "
    "FROM cur_core_record WHERE id = :id"
)
_STATE_SQL = text("SELECT entered_at FROM cur_workflow_state WHERE record_id = :id")


class TransitionWorkflow(Command):
    stream_id: str
    expected_version: int
    transition: str
    # No roles here: the caller's roles are an argument of the handler, derived from the
    # authenticated account (``tl_core.workflow.roles``), never a field a client can set.
    reason: str | None = None


class TransitionOption(BaseModel):
    transition: str
    label: str
    from_state: str
    to_state: str
    allowed: bool
    guards: list[GuardResult]


class WorkflowStatus(BaseModel):
    record_id: str
    key: str | None
    workflow: str
    workflow_version: int
    state: str
    state_label: str
    entered_at: str  # when the record entered the state (``state_entered_at``)
    version: int  # the record's stream version, for ``TransitionWorkflow.expected_version``
    options: list[TransitionOption]


def _load(uow: UnitOfWork, record_id: str, scope: str | None = None) -> Any:
    row = uow.conn().execute(_RECORD_SQL, {"id": record_id}).first()
    if (
        row is None
        or (scope is not None and row.scope != scope)
        or confidentiality.is_hidden(uow.conn(), record_id)
    ):
        raise RecordNotFoundError(f"no record {record_id!r}")
    return row


def _facts(uow: UnitOfWork, row: Any) -> RecordFacts:
    return RecordFacts(
        id=row.id,
        key=row.key,
        type=row.type,
        scope=row.scope,
        psets=json.loads(row.psets_json),
        bound=list(bound_psets(uow.conn(), row.type, row.id)),
    )


def _definition(row: Any, record_label: str) -> WorkflowDefinition:
    definition = get_workflows().find(row.type, row.scope)
    if definition is None:
        raise NoWorkflowError(f"no workflow applies to {record_label} ({row.type} in {row.scope})")
    return definition


def _current_state(row: Any, definition: WorkflowDefinition) -> str:
    state: str = row.status or definition.initial_state
    if state not in definition.state_names():
        raise InvalidStateError(
            f"record {row.key or row.id} is in state {state!r}, which workflow "
            f"{definition.id} v{definition.version} does not define"
        )
    return state


def workflow_status(
    uow: UnitOfWork, record_id: str, *, roles: tuple[str, ...] = ()
) -> WorkflowStatus:
    """The record's state and every transition that starts there, each with its guard results.

    A core type that changes through its own commands (``CORE_OWN_COMMANDS``) shows its state and
    offers no transition: ``TransitionWorkflow`` refuses it.

    Raises ``RecordNotFoundError``, ``NoWorkflowError`` or ``InvalidStateError``. The guard
    results are the same ones ``TransitionWorkflow`` would act on, so a client can show why an
    action is blocked before the user tries it.
    """
    now = shown_state.utcnow()
    row = _load(uow, record_id)
    definition = _definition(row, f"record {row.key or record_id}")
    state = _current_state(row, definition)
    facts = _facts(uow, row)
    today = utcnow().date()
    options: list[TransitionOption] = []
    refused = core_refusal(row.type, "TransitionWorkflow")
    for transition in [] if refused else definition.transitions_from(state):
        guards = evaluate_guards(uow, facts, transition, roles=roles, today=today)
        options.append(
            TransitionOption(
                transition=transition.name,
                label=transition.label or transition.name,
                from_state=state,
                to_state=transition.to,
                allowed=all(g.passed for g in guards),
                guards=guards,
            )
        )
    entered = uow.conn().execute(_STATE_SQL, {"id": record_id}).first()
    labels = {s.name: s.label or s.name for s in definition.states}
    shown = shown_state.shown_states(uow.conn(), [(record_id, row.type)], now).get(record_id)
    return WorkflowStatus(
        record_id=record_id,
        key=row.key,
        workflow=definition.id,
        workflow_version=definition.version,
        state=state,
        state_label=labels[state] if shown is None else labels.get(shown, shown),
        entered_at=entered.entered_at if entered is not None else row.created_at,
        version=row.version,
        options=options,
    )


def handle_transition_workflow(
    uow: UnitOfWork,
    cmd: TransitionWorkflow,
    *,
    by_module: bool = False,
    roles: Sequence[str] = (),
) -> CommandResult:
    """Run one transition if its guards pass; otherwise raise and write nothing.

    ``by_module`` is for the module that owns the record type: its own command moves the record
    and has already checked its rules, so the type's generic-command allow-list (ADR-0010
    addendum) does not apply. It is a Python argument, not a field of the command, so no client
    can set it; the guards still run.

    ``roles`` are the workflow roles of the person the command runs for, derived from the
    authenticated account by the entry point (``tl_core.workflow.roles.workflow_roles``). Like
    ``by_module`` it is a Python argument, so no client can set it; the default is no roles, which
    fails every ``roles`` guard (ADR-0013, addendum P1-SEC1).

    Raises ``RecordNotFoundError``, ``RecordVoidedError``, ``NoWorkflowError``,
    ``InvalidStateError``, ``UnknownTransitionError`` (no such transition, or not from the current
    state) and ``GuardFailedError`` (its ``results`` list every guard, passed or not).
    """
    row = _load(uow, cmd.stream_id, cmd.scope)
    if not by_module:
        require_generic(uow.conn(), row.type, "TransitionWorkflow", cmd.stream_id, actor=cmd.actor)
    if row.voided:
        raise RecordVoidedError(f"record {cmd.stream_id!r} is voided and cannot change state")
    definition = _definition(row, f"record {row.key or cmd.stream_id}")
    state = _current_state(row, definition)

    transition = definition.transition(cmd.transition)
    if transition is None:
        available = ", ".join(t.name for t in definition.transitions_from(state)) or "none"
        raise UnknownTransitionError(
            f"workflow {definition.id} has no transition {cmd.transition!r} "
            f"(from {state}: {available})"
        )
    if state not in transition.from_states:
        available = ", ".join(t.name for t in definition.transitions_from(state)) or "none"
        raise UnknownTransitionError(
            f"transition {cmd.transition!r} cannot start in state {state!r} (from {state}: "
            f"{available})"
        )

    facts = _facts(uow, row)
    today = utcnow().date()
    results = evaluate_guards(uow, facts, transition, roles=roles, today=today)
    failed = [r for r in results if not r.passed]
    if failed:
        raise GuardFailedError(
            f"cannot {cmd.transition} {row.key or cmd.stream_id}: "
            + "; ".join(f"{r.kind}: {r.message}" for r in failed),
            list(results),
        )

    status, schema_hash, _issues = conformance_in_state(facts, transition.to, today)
    result = uow.append(
        stream_id=cmd.stream_id,
        stream_type=row.type,
        scope=cmd.scope,
        expected_version=cmd.expected_version,
        events=[
            NewEvent(
                event_type="Workflow.Transitioned",
                payload={
                    "workflow": definition.id,
                    "workflow_version": definition.version,
                    "from_state": state,
                    "to_state": transition.to,
                    "transition": transition.name,
                    "guards_evaluated": [
                        {"kind": r.kind, "passed": r.passed, "message": r.message} for r in results
                    ],
                    "signature": None,
                    "reason": cmd.reason,
                    "conformance": status,
                    "effective_schema_hash": schema_hash,
                },
            )
        ],
        actor=cmd.actor,
        source=cmd.source,
        correlation_id=cmd.correlation_id or new_ulid(),
        causation_id=cmd.causation_id,
    )
    return CommandResult(
        stream_id=cmd.stream_id, key=row.key, version=result.new_version, events=result.events
    )
