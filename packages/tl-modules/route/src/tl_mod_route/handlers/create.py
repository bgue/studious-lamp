"""CreateTraveler: a traveler for a subject (``subjects``), its gate inspections planned and linked.

The unit of work does, in order: read the subject as the actor (hidden equals missing), refuse a
scope item that takes credit another way (``sources.taken_by_other``), read its
class through the declared source of its type (the new traveler carries it), resolve the route
in the version of the named package the scope has in force, refuse a second live traveler for the
subject (whatever its route), configure the steps from the subject's values and the inputs, make
the traveler record, plan one inspection per included gate step (about the subject's own subject
when it names one, else about the traveler) through ``run_nested_command`` as the actor (the
actor's own ``quality.inspection.plan`` word is checked there: a refusal rolls the whole unit
back), then append ``Traveler.Created`` with the inspection ids. The record is made before its
inspections because an inspection names it (as its subject or its work package);
``Traveler.Created`` is a second append of the same unit.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.auth.module_roles import holder_for_actor
from tl_core.ledger import NewEvent
from tl_core.modules import ModuleHookError, TravelerSubject, confidential_sources
from tl_core.routes import RouteDef, configure_steps, route_hash
from tl_core.services.commands import CommandResult
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.nested import run_nested_command
from tl_core.services.records import create_module_record
from tl_core.subject_chain import named_subject
from tl_core.text import holds_record_id
from tl_core.uow import UnitOfWork
from tl_mod_awp.progress.sources import MSG_TAKEN, taken_by_other

from tl_mod_route.commands import CreateTraveler
from tl_mod_route.credit_source import SOURCE_NAME
from tl_mod_route.errors import (
    MSG_COMMODITY,
    MSG_DEEP_SUBJECT,
    MSG_EXISTS,
    MSG_INPUTS,
    MSG_LIVE_OTHER,
    MSG_NOT_FOR_SUBJECT,
    MSG_PACKAGE_VERSION,
    MSG_ROUTE_NOT_IN_FORCE,
    MSG_SUBTYPE,
    MSG_UNKNOWN,
    OWNED_TRAVELER,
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
    INTERNAL,
    IWP,
    SCOPE_ITEM,
    TRAVELER,
    TRAVELER_CREATED,
    TRAVELER_TABLE,
    VOID,
)
from tl_mod_route.route_source import adopted_package, resolve_route
from tl_mod_route.subjects import subjects

#: Every live traveler of the item, whatever its route: the credit source claims an item only when
#: it has exactly one (``credit_source.TravelerSource``), so a second one would free it for the
#: manual rules of credit.
_LIVE_SQL = text(
    f"SELECT t.id, t.route_id FROM {TRAVELER_TABLE} t JOIN cur_core_record r ON r.id = t.id "
    "WHERE t.subject_id = :subject AND r.voided = :voided "
    "AND COALESCE(r.status, 'Open') <> :void ORDER BY t.id"
)
MAX_TITLE = 200
MSG_CHILD_SUBJECT = "a traveler subject that takes its class from another record is not supported"
_TYPE_SQL = text("SELECT type FROM cur_core_record WHERE id = :id")


class PlanGate(Protocol):
    """Plans one gate inspection as a part of the caller's command; answers its id."""

    def __call__(
        self,
        uow: UnitOfWork,
        cmd: CreateTraveler,
        *,
        title: str,
        subject_id: str,
        for_iwp_id: str,
        point: str,
    ) -> str: ...


def subject_class(conn: Connection, record_type: str, record_id: str) -> str | None:
    """The class of a subject the actor has already read (``load_record``), through the declared
    source of its type; ``None`` for internal and for a type no source classes. Any other word is
    copied as it is, and a NULL the source gives no meaning to is ``restricted`` (fail closed).
    ``ModuleHookError`` for a type that only has its class through a root record."""
    sources = confidential_sources()
    for source in sources:
        if record_type in source.record_types:
            found = conn.execute(
                text(
                    f"SELECT {source.class_column} FROM {source.table} "
                    f"WHERE {source.id_column} = :id"
                ),
                {"id": record_id},
            ).scalar_one()
            cls = str(found if found is not None else source.null_class or "restricted")
            return None if cls == INTERNAL else cls
    if any(record_type in child.record_types for s in sources for child in s.children):
        raise ModuleHookError(MSG_CHILD_SUBJECT)
    return None


def iwp_of(uow: UnitOfWork, subject: TravelerSubject, subject_id: str) -> str | None:
    """The first candidate of the subject that is a package and that the actor may read. The route
    checks both: a module's reader is not trusted for either."""
    if subject.iwps is None:
        return None
    conn = uow.conn()
    for found in subject.iwps(conn, subject_id):
        if conn.execute(_TYPE_SQL, {"id": str(found)}).scalar_one_or_none() != IWP:
            continue
        if not confidentiality.is_hidden(conn, str(found)):
            return str(found)
    return None


def require_record_type(route: RouteDef, record_type: str) -> None:
    if route.applies_to.record_type != record_type:
        raise RouteRuleError(MSG_NOT_FOR_SUBJECT)


def require_applies(route: RouteDef, entry: TravelerSubject, fields: Mapping[str, Any]) -> None:
    """``RouteRuleError`` unless the commodity and subtype the route asks for are the subject's."""
    if route.applies_to.commodity is not None and fields.get("commodity") != (
        route.applies_to.commodity
    ):
        raise RouteRuleError(MSG_COMMODITY)
    if route.applies_to.subtype is not None and (
        entry.subtype_field is None or fields.get(entry.subtype_field) != route.applies_to.subtype
    ):
        raise RouteRuleError(MSG_SUBTYPE)


def _checked_inputs(
    inputs: Mapping[str, str | int | bool], subject: TravelerSubject, fields: Mapping[str, Any]
) -> dict[str, Any]:
    """``inputs``, none of which names a value of the subject, set or not."""
    owned = {*fields, subject.subtype_field, subject.quantity_field}
    for name in inputs:
        if name in owned or any(
            name == r or (r.endswith(".") and name.startswith(r)) for r in subject.reserved
        ):
            raise RouteRuleError(MSG_INPUTS)
    return dict(inputs)


def handle_create_traveler(
    uow: UnitOfWork, cmd: CreateTraveler, *, planned_package: str | None = None
) -> CommandResult:
    """Create a traveler (state Open) numbered per project, with every gate inspection planned and
    linked in the same unit of work. An issue takes its traveler from its own command."""
    return create_traveler(uow, cmd, planned_package=planned_package)


def create_traveler(
    uow: UnitOfWork,
    cmd: CreateTraveler,
    *,
    plan: PlanGate | None = None,
    planned_package: str | None = None,
) -> CommandResult:
    """``CreateTraveler``. With ``plan`` it is the internal part of the command that owns the
    subject (ADR-0051 d10): that command's word is the only one asked and ``plan`` makes the gate
    inspections. Without it, each is ``PlanInspection`` run as the actor.

    ``planned_package`` is the ``name@version`` a command of a module took its route and route
    version from. Another process may adopt a version between that and here: then the traveler is
    refused, so one act never mixes two versions."""
    require_project(cmd)
    cmd = correlated(cmd)
    conn = uow.conn()
    known = subjects()
    subject: RecordRef = load_record(uow, cmd.scope, cmd.subject_id, tuple(known))
    entry = known[subject.record_type]
    # a yes or no over records the actor may not read (owner, 2026-12-30): one path per scope item
    if subject.record_type == SCOPE_ITEM and taken_by_other(conn, subject.id, SOURCE_NAME):
        raise RouteStateError(MSG_TAKEN)
    if plan is None and subject.record_type in OWNED_TRAVELER:
        raise RouteRuleError(OWNED_TRAVELER[subject.record_type])
    # one depth rule: the subject may name a record, and that record names none
    root = named_subject(conn, subject.id)
    if root is not None and named_subject(conn, root) is not None:
        raise RouteRuleError(MSG_DEEP_SUBJECT)
    cls = subject_class(conn, subject.record_type, subject.id)
    if "@" in cmd.route_package:
        raise RouteRuleError(MSG_PACKAGE_VERSION)
    package = adopted_package(cmd.scope, cmd.route_package)
    if planned_package is not None and planned_package != package:
        raise RouteRuleError(MSG_ROUTE_NOT_IN_FORCE)
    route = resolve_route(package, cmd.route_id, cmd.route_version)
    require_record_type(route, subject.record_type)
    fields = entry.values(conn, subject.id)
    require_applies(route, entry, fields)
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
    inputs = _checked_inputs(cmd.inputs, entry, fields)
    quantity = None if entry.quantity_field is None else fields.get(entry.quantity_field)
    configured = configure_steps(route, {**inputs, **fields})
    steps: list[dict[str, Any]] = []
    for config, step in zip(configured, route.steps, strict=True):
        line: dict[str, Any] = {
            "key": config.key,
            "included": config.included,
            "reason": config.reason,
        }
        if config.included and step.quantity is not None and quantity is not None:
            line["quantity_planned"] = str(quantity)
        steps.append(line)
    # a traveler's events hold no record id in free text, and a subject's title may: its key
    # stands in, as a refusal here would stop a failed calibration from blocking the instrument
    title = f"{route.title}: {subject.title}"[:MAX_TITLE]
    if holds_record_id(title):  # asked of the cut title: a cut can leave what reads as an id
        title = f"{route.title}: {subject.key}"[:MAX_TITLE]
    made = create_module_record(
        uow,
        cmd,
        record_type=TRAVELER,
        title=title,
        key=None,
    )
    traveler_id = made.stream_id
    holder = holder_for_actor(conn, cmd.actor)
    iwp = iwp_of(uow, entry, subject.id)
    gates: dict[str, str] = {}
    for config, step in zip(configured, route.steps, strict=True):
        if not config.included or step.inspection is None:
            continue
        args: dict[str, Any] = {
            "title": f"{route.title}: {step.name}"[:MAX_TITLE],
            # a subject that names one: the inspection is about that root, so a code on it stays
            # within two hops (ADR-0051 d5); the traveler keeps it in ``gate_inspections``
            "subject_id": traveler_id if root is None else root,
            "for_iwp_id": traveler_id if iwp is None else iwp,
            "point": step.inspection.point,
        }
        causation_id = made.events[0].event_id if made.events else None
        if plan is not None:
            gates[step.key] = plan(
                uow, cmd.model_copy(update={"causation_id": causation_id}), **args
            )
            continue
        planned = run_nested_command(
            uow,
            command_type="PlanInspection",
            args=args,
            actor=cmd.actor,
            scope=cmd.scope,
            source=cmd.source,
            causation_id=causation_id,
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
                        "route_package": package,
                        "route_id": route.id,
                        "route_version": route.version,
                        "route_hash": route_hash(route),
                        "inputs": inputs,
                        "steps": steps,
                        "gate_inspections": gates,
                        "activity_ref": cmd.activity_ref,
                        "location_ref": cmd.location_ref,
                        "created_by": cmd.actor,
                        **({} if cls is None else {"subject_class": cls}),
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
