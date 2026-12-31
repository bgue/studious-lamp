"""ReconfigureTraveler (ADR-0070 d5): run the plan again, then write it in one unit of work.

The gate inspections are planned and cancelled by quality's own commands, as the actor: a missing
word refuses the whole act. Facts, assignment lines and assignments are never written.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from tl_core.auth.module_roles import holder_for_actor, require_command_access
from tl_core.ledger import Event, NewEvent
from tl_core.modules import ModuleHookError, module_commands
from tl_core.services.commands import CommandResult
from tl_core.services.nested import run_nested_command
from tl_core.subject_chain import named_subject
from tl_core.uow import UnitOfWork

from tl_mod_route.commands import ReconfigureTraveler
from tl_mod_route.credit_source import recompute_for_traveler
from tl_mod_route.errors import MSG_PREVIEW_AGAIN, RouteStateError
from tl_mod_route.handlers.common import (
    append,
    correlated,
    load_traveler,
    require_project,
    silent,
    version_of,
)
from tl_mod_route.handlers.confirm import complete_without_an_act, require_sign
from tl_mod_route.handlers.create import MAX_TITLE, iwp_of
from tl_mod_route.names import TRAVELER, TRAVELER_RECONFIGURED
from tl_mod_route.readiness import TravelerRow
from tl_mod_route.reconfigure import Plan, plan
from tl_mod_route.route_source import route_of, step_def
from tl_mod_route.subjects import subjects

_CANCEL = "CancelInspection"


def _cancel(uow: UnitOfWork, cmd: ReconfigureTraveler, inspection: str) -> list[Event]:
    """Quality's ``CancelInspection`` as the actor. It is not proposable, so the nested seam does
    not take it: its word is asked here. The dispatcher's other questions cannot differ: its role
    guard asks for a person who holds ``controller`` for quality on some project, which holding the
    word here implies (agents are refused this command at its own door), and the source and ids are
    the outer command's, already checked."""
    row = next((c for c in module_commands() if c.model.__name__ == _CANCEL), None)
    if row is None:
        raise ModuleHookError("the command that cancels an inspection is not installed")
    command = row.model.model_validate(
        {
            "actor": cmd.actor,
            "source": cmd.source,
            "scope": cmd.scope,
            "correlation_id": cmd.correlation_id,
            "causation_id": cmd.causation_id,
            "inspection": inspection,
            "reason": cmd.reason,
        }
    )
    require_command_access(uow.conn(), command)
    return list(row.handler(uow, command).events)


def _inspections(
    uow: UnitOfWork, cmd: ReconfigureTraveler, traveler: TravelerRow, found: Plan
) -> tuple[dict[str, str], list[Event]]:
    """Cancel and plan what ``found`` says, as ``CreateTraveler`` plans them."""
    conn = uow.conn()
    events: list[Event] = []
    for inspection in found.cancel_inspections:
        events += _cancel(uow, cmd, inspection)
    gates = dict(found.gate_inspections)
    if not found.plan_inspections:
        return gates, events
    root = named_subject(conn, traveler.subject_id)
    iwp = iwp_of(uow, subjects()[traveler.subject_type], traveler.subject_id)
    holder = holder_for_actor(conn, cmd.actor)
    for key in found.plan_inspections:
        step = step_def(found.route, key)
        assert step is not None and step.inspection is not None
        planned = run_nested_command(
            uow,
            command_type="PlanInspection",
            args={
                "title": f"{found.route.title}: {step.name}"[:MAX_TITLE],
                "subject_id": traveler.id if root is None else root,
                "for_iwp_id": traveler.id if iwp is None else iwp,
                "point": step.inspection.point,
            },
            actor=cmd.actor,
            scope=cmd.scope,
            source=cmd.source,
            causation_id=cmd.causation_id,
            correlation_id=cmd.correlation_id,
            holder=holder,
        )
        gates[key] = planned.stream_id
        events += planned.events
    return gates, events


def _require_signs(
    uow: UnitOfWork, cmd: ReconfigureTraveler, traveler: TravelerRow, found: Plan
) -> None:
    """The ``sign`` word of each signed step the act takes away, adds or signs differently, as
    ``WaiveStep`` and ``AddStep`` ask it (ADR-0051 d3)."""
    old = route_of(traveler)
    asked = [step_def(old, key) for key in found.dropped]
    for key in found.changed:
        before, after = step_def(old, key), step_def(found.route, key)
        assert before is not None and after is not None
        if before.sign != after.sign:
            asked += [before, after]
    asked += [step_def(found.route, key) for key in found.added]
    for step in asked:
        if step is not None:  # a dropped key the old route lacks has no word
            require_sign(uow.conn(), cmd.actor, traveler, step)


def handle_reconfigure_traveler(uow: UnitOfWork, cmd: ReconfigureTraveler) -> CommandResult:
    """Move the traveler to the route version and the subject values the actor previewed."""
    require_project(cmd)
    cmd = correlated(cmd)
    traveler = load_traveler(uow, cmd.scope, cmd.traveler_id)
    found = plan(uow.conn(), traveler, cmd.target_version)
    if found.delta_hash != cmd.delta_hash:
        raise RouteStateError(MSG_PREVIEW_AGAIN)
    _require_signs(uow, cmd, traveler, found)
    gates, events = _inspections(uow, cmd, traveler, found)
    payload: dict[str, Any] = {
        "record_id": traveler.id,
        "subject_id": traveler.subject_id,
        "subject_type": traveler.subject_type,
        "from_package": found.from_package,
        "from_version": found.from_version,
        "route_package": found.package,
        "route_version": found.route.version,
        "route_hash": found.route_hash,
        "steps": found.steps,
        "gate_inspections": gates,
        "added": list(found.added),
        "dropped": list(found.dropped),
        "changed": list(found.changed),
        "kept": [asdict(k) for k in found.kept],
        "earned_before": found.earned_before,
        "earned_after": found.earned_after,
        "reason": cmd.reason,
        "reconfigured_by": cmd.actor,
    }
    written = append(
        uow,
        cmd,
        traveler.id,
        TRAVELER,
        [NewEvent(event_type=TRAVELER_RECONFIGURED, payload=silent(payload))],
    )
    events += written.events
    events += recompute_for_traveler(uow, cmd, traveler.id)
    moved = load_traveler(uow, cmd.scope, traveler.id)
    events += complete_without_an_act(uow, cmd, moved, found.route)
    return CommandResult(
        stream_id=traveler.id, key=None, version=version_of(uow, traveler.id), events=events
    )
