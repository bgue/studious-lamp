"""CreateSystem: a system, or a subsystem with its turnover traveler (ADR-0090 d1, d10).

The unit of work: the kind and parent rules (the parent read as the viewer: hidden, absent,
voided, of another project or type are one missing record), for a subsystem the route of the one
package in force, then the record, ``System.Created`` and the traveler, which reads the row.
The dispatcher asks ``completions.system.edit`` and no route word is asked here: the traveler is an
internal part of this command (``create_traveler``, not ``CreateTraveler``'s own door).
"""

from __future__ import annotations

from tl_core.kit.common import correlated
from tl_core.kit.errors import KitRuleError
from tl_core.ledger import NewEvent
from tl_core.routes import RouteDef, configure_steps
from tl_core.schema_provider import get_provider
from tl_core.services.commands import CommandResult
from tl_core.services.records import create_module_record
from tl_core.typed_ids import refuse_id_in
from tl_core.uow import UnitOfWork
from tl_mod_route.commands import CreateTraveler
from tl_mod_route.handlers.create import create_traveler
from tl_mod_route.route_source import split_package
from tl_schema.registry import PackageError

from tl_mod_completions._kit import CreateSystem
from tl_mod_completions.errors import (
    MSG_GATE,
    MSG_KEY_SPACE,
    MSG_NEEDS_PARENT,
    MSG_NO_PARENT,
    MSG_NO_ROUTE,
    MSG_NO_SIGN,
    MSG_NOT_PROJECT,
    MSG_TWO_ROUTES,
)
from tl_mod_completions.handlers.common import read_system
from tl_mod_completions.names import (
    KIND_SUBSYSTEM,
    KIND_SYSTEM,
    SYSTEM,
    SYSTEM_CREATED,
    TURNOVER_ROUTE,
)


def adopted_route(scope: str) -> tuple[str, RouteDef]:
    """``(name@version, route)`` of ``subsystem-turnover``, highest version, of the one package in
    force that has it."""
    provider = get_provider()
    registry = getattr(provider, "registry", None)
    found: dict[str, RouteDef] = {}
    for ref in provider.effective(scope).packages if registry is not None else ():
        try:
            doc = registry().get(ref.name, ref.version)  # type: ignore[misc]
        except PackageError:
            continue
        routes = [r for r in doc.routes if r.id == TURNOVER_ROUTE]
        if routes:
            found[f"{ref.name}@{ref.version}"] = max(routes, key=lambda r: r.version)
    if not found:
        raise KitRuleError(MSG_NO_ROUTE)
    if len(found) > 1:
        raise KitRuleError(MSG_TWO_ROUTES)
    ((package, route),) = found.items()
    # a signed step that its ``when`` leaves out of a subsystem's traveler signs nothing
    taken = {c.key for c in configure_steps(route, {"kind": KIND_SUBSYSTEM}) if c.included}
    if not any(step.sign and step.key in taken for step in route.steps):
        raise KitRuleError(MSG_NO_SIGN)
    return package, route


def _no_gate(uow: UnitOfWork, cmd: CreateTraveler, **step: str) -> str:
    """The turnover traveler has no gate inspection: no quality word is asked by this command."""
    raise KitRuleError(MSG_GATE)


def handle_create_system(uow: UnitOfWork, cmd: CreateSystem) -> CommandResult:
    """Create one system or subsystem; a subsystem gets its turnover traveler."""
    if not cmd.scope.startswith("project:"):
        raise KitRuleError(MSG_NOT_PROJECT)
    if cmd.key != cmd.key.strip():  # "200 " would be a second system beside "200"
        raise KitRuleError(MSG_KEY_SPACE)
    refuse_id_in("title", cmd.title)  # copied into travelers
    cmd = correlated(cmd)
    conn = uow.conn()
    turnover: tuple[str, RouteDef] | None = None
    if cmd.kind == KIND_SUBSYSTEM:
        if cmd.parent_id is None:
            raise KitRuleError(MSG_NEEDS_PARENT)
        if read_system(conn, cmd.scope, cmd.parent_id).kind != KIND_SYSTEM:
            raise KitRuleError(MSG_NEEDS_PARENT)
        turnover = adopted_route(cmd.scope)
    elif cmd.parent_id is not None:
        raise KitRuleError(MSG_NO_PARENT)
    made = create_module_record(uow, cmd, record_type=SYSTEM, title=cmd.title, key=cmd.key)
    system_id = made.stream_id
    # before the traveler, which reads the row this event makes
    created = uow.append(
        stream_id=system_id,
        stream_type=SYSTEM,
        scope=cmd.scope,
        expected_version=made.version,
        events=[
            NewEvent(
                event_type=SYSTEM_CREATED,
                payload={
                    "record_id": system_id,
                    "kind": cmd.kind,
                    "key": made.key,
                    "parent_id": cmd.parent_id,
                    "title": cmd.title,
                },
            )
        ],
        actor=cmd.actor,
        source=cmd.source,
        correlation_id=cmd.correlation_id,
        causation_id=cmd.causation_id,
    )
    events = [*made.events, *created.events]
    if turnover is not None:
        package, route = turnover
        traveler = create_traveler(
            uow,
            CreateTraveler(
                actor=cmd.actor,
                source=cmd.source,
                scope=cmd.scope,
                correlation_id=cmd.correlation_id,
                causation_id=cmd.causation_id,
                subject_id=system_id,
                route_package=split_package(package)[0],
                route_id=route.id,
                route_version=route.version,
            ),
            planned_package=package,
            plan=_no_gate,  # the internal part of this command, which owns the subject
        )
        events.extend(traveler.events)
    return CommandResult(
        stream_id=system_id, key=made.key, version=created.new_version, events=events
    )
