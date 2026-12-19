"""CreateTraveler: a traveler for a scope item, with the inspection of each gate planned and linked.

The unit of work does, in order: read the item as the actor (hidden equals missing), resolve the
published route, refuse a second live traveler for the item (whatever its route), configure the
steps from the item's fields, its property values and the inputs, make the traveler record, plan
one inspection per included gate step through ``run_nested_command`` as the actor (the actor's own
``quality.inspection.plan`` word is checked there: a refusal rolls the whole unit back), then
append ``Traveler.Created`` with the inspection ids. The record is made before its inspections
because an inspection names the traveler as its subject; ``Traveler.Created`` is a second append of
the same unit.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.auth.module_roles import holder_for_actor
from tl_core.ledger import NewEvent
from tl_core.routes import configure_steps, route_hash
from tl_core.services.commands import CommandResult
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.nested import run_nested_command
from tl_core.services.records import create_module_record
from tl_core.uow import UnitOfWork

from tl_mod_route.commands import CreateTraveler
from tl_mod_route.errors import (
    MSG_COMMODITY,
    MSG_EXISTS,
    MSG_INPUTS,
    MSG_LIVE_OTHER,
    MSG_NOT_FOR_SUBJECT,
    MSG_UNKNOWN,
    RouteRuleError,
    RouteStateError,
)
from tl_mod_route.handlers.common import (
    RecordRef,
    append,
    correlated,
    load_record,
    require_project,
    silent,
)
from tl_mod_route.names import (
    IWP,
    IWP_RELATION,
    SCOPE_ITEM,
    SCOPE_ITEM_TABLE,
    TRAVELER,
    TRAVELER_CREATED,
    TRAVELER_TABLE,
    VOID,
)
from tl_mod_route.route_source import resolve_route

_ITEM_SQL = text(f"SELECT commodity, qty, uom FROM {SCOPE_ITEM_TABLE} WHERE id = :id")
_PSETS_SQL = text("SELECT psets_json FROM cur_core_record WHERE id = :id")
#: Every live traveler of the item, whatever its route: the credit source claims an item only when
#: it has exactly one (``credit_source.TravelerSource``), so a second one would free it for the
#: manual rules of credit.
_LIVE_SQL = text(
    f"SELECT t.id, t.route_id FROM {TRAVELER_TABLE} t JOIN cur_core_record r ON r.id = t.id "
    "WHERE t.subject_id = :subject AND r.voided = :voided "
    "AND COALESCE(r.status, 'Open') <> :void ORDER BY t.id"
)
_IWP_SQL = text(
    "SELECT l.to_id FROM cur_links l JOIN cur_core_record r ON r.id = l.to_id "
    "WHERE l.from_id = :item AND l.relation = :relation AND l.status <> 'retracted' "
    "AND r.type = :iwp ORDER BY l.to_id"
)
MAX_TITLE = 200
#: The subject fields a route may name in a ``when`` (and an input may not shadow).
SUBJECT_FIELDS = ("commodity", "qty", "uom")


def _flatten(prefix: str, node: Any, into: dict[str, Any]) -> None:
    if isinstance(node, Mapping):
        for key, value in node.items():  # pyright: ignore[reportUnknownVariableType]
            _flatten(f"{prefix}.{key}", value, into)
    else:
        into[prefix] = node


def subject_values(conn: Connection, subject_id: str) -> dict[str, Any]:
    """The flat values a route's ``when`` reads: the item's fields, then ``psets.<pset>.<prop>``."""
    row = conn.execute(_ITEM_SQL, {"id": subject_id}).mappings().first()
    values: dict[str, Any] = {} if row is None else {k: v for k, v in row.items() if v is not None}
    raw = conn.execute(_PSETS_SQL, {"id": subject_id}).scalar_one_or_none()
    psets: Any = {} if raw is None else (json.loads(raw) if isinstance(raw, str | bytes) else raw)
    for pset, props in dict(psets).items():
        _flatten(f"psets.{pset}", props, values)
    return values


def _iwp_of(uow: UnitOfWork, scope: str, item_id: str) -> str | None:
    """The package the item belongs to, when the actor may read it (a hidden one is left out)."""
    conn = uow.conn()
    for found in conn.execute(
        _IWP_SQL, {"item": item_id, "relation": IWP_RELATION, "iwp": IWP}
    ).scalars():
        if not confidentiality.is_hidden(conn, str(found)):
            return str(found)
    return None


def _checked_inputs(inputs: Mapping[str, str | int | bool]) -> dict[str, Any]:
    for name in inputs:
        if name in SUBJECT_FIELDS or name.startswith("psets."):
            raise RouteRuleError(MSG_INPUTS)
    return dict(inputs)


def handle_create_traveler(uow: UnitOfWork, cmd: CreateTraveler) -> CommandResult:
    """Create a traveler (state Open) numbered per project, with every gate inspection planned and
    linked in the same unit of work."""
    require_project(cmd)
    cmd = correlated(cmd)
    conn = uow.conn()
    subject: RecordRef = load_record(uow, cmd.scope, cmd.subject_id, (SCOPE_ITEM,))
    route = resolve_route(cmd.route_package, cmd.route_id, cmd.route_version)
    if route.applies_to.record_type != subject.record_type:
        raise RouteRuleError(MSG_NOT_FOR_SUBJECT)
    fields = subject_values(conn, subject.id)
    if route.applies_to.commodity is not None and fields.get("commodity") != (
        route.applies_to.commodity
    ):
        raise RouteRuleError(MSG_COMMODITY)
    live = conn.execute(_LIVE_SQL, {"subject": subject.id, "voided": False, "void": VOID}).all()
    # a live traveler the actor may not read answers as an id that never existed (D20): only the
    # ones the actor reads are told of, whatever their route
    seen = [(str(r.id), str(r.route_id)) for r in live if not confidentiality.is_hidden(conn, r.id)]
    if live and not seen:
        raise RecordNotFoundError(MSG_UNKNOWN)
    if seen:
        raise RouteStateError(
            MSG_EXISTS if any(route_id == route.id for _, route_id in seen) else MSG_LIVE_OTHER
        )
    inputs = _checked_inputs(cmd.inputs)
    configured = configure_steps(route, {**inputs, **fields})
    steps: list[dict[str, Any]] = []
    for config, step in zip(configured, route.steps, strict=True):
        line: dict[str, Any] = {
            "key": config.key,
            "included": config.included,
            "reason": config.reason,
        }
        if config.included and step.quantity is not None and fields.get("qty") is not None:
            line["quantity_planned"] = str(fields["qty"])
        steps.append(line)
    made = create_module_record(
        uow,
        cmd,
        record_type=TRAVELER,
        title=f"{route.title}: {subject.title}"[:MAX_TITLE],
        key=None,
    )
    traveler_id = made.stream_id
    holder = holder_for_actor(conn, cmd.actor)
    iwp = _iwp_of(uow, cmd.scope, subject.id)
    gates: dict[str, str] = {}
    for config, step in zip(configured, route.steps, strict=True):
        if not config.included or step.inspection is None:
            continue
        args: dict[str, Any] = {
            "title": f"{route.title}: {step.name}"[:MAX_TITLE],
            "subject_id": traveler_id,
            "point": step.inspection.point,
        }
        if iwp is not None:
            args["for_iwp_id"] = iwp
        planned = run_nested_command(
            uow,
            command_type="PlanInspection",
            args=args,
            actor=cmd.actor,
            scope=cmd.scope,
            source=cmd.source,
            causation_id=made.events[0].event_id if made.events else None,
            correlation_id=cmd.correlation_id,
            holder=holder,
        )
        gates[step.key] = planned.stream_id
    created = append(
        uow,
        cmd,
        traveler_id,
        TRAVELER,
        [
            NewEvent(
                event_type=TRAVELER_CREATED,
                payload=silent(
                    {
                        "record_id": traveler_id,
                        "subject_id": subject.id,
                        "subject_type": subject.record_type,
                        "route_package": cmd.route_package,
                        "route_id": route.id,
                        "route_version": route.version,
                        "route_hash": route_hash(route),
                        "inputs": inputs,
                        "steps": steps,
                        "gate_inspections": gates,
                        "activity_ref": cmd.activity_ref,
                        "location_ref": cmd.location_ref,
                        "created_by": cmd.actor,
                    }
                ),
            )
        ],
    )
    return CommandResult(
        stream_id=traveler_id,
        key=made.key,
        version=created.new_version,
        events=[*made.events, *created.events],
    )
