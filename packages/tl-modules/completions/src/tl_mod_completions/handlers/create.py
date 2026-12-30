"""CreateSystem: a system, or a subsystem with its turnover traveler (ADR-0090 d1, d10).

The unit of work: the kind and parent rules (the parent read as the viewer: hidden, absent,
voided, of another project or type are one missing record), for a subsystem the route of the one
package in force, then the record, ``System.Created`` and the traveler, which reads the row.
The dispatcher asks ``completions.system.edit`` and no route word is asked here: the traveler is an
internal part of this command (``create_traveler``, not ``CreateTraveler``'s own door).
"""

from __future__ import annotations

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.kit.common import correlated
from tl_core.kit.errors import MSG_UNKNOWN, KitRuleError
from tl_core.ledger import NewEvent
from tl_core.routes import RouteDef
from tl_core.schema_provider import get_provider
from tl_core.services.commands import CommandResult
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.records import create_module_record
from tl_core.uow import UnitOfWork
from tl_mod_route.commands import CreateTraveler
from tl_mod_route.handlers.create import create_traveler
from tl_schema.registry import PackageError

from tl_mod_completions._kit import CreateSystem
from tl_mod_completions.errors import (
    MSG_GATE,
    MSG_KEY_SPACE,
    MSG_NEEDS_PARENT,
    MSG_NO_PARENT,
    MSG_NO_ROUTE,
    MSG_NOT_PROJECT,
    MSG_TWO_ROUTES,
)
from tl_mod_completions.names import (
    KIND_SUBSYSTEM,
    KIND_SYSTEM,
    SYSTEM,
    SYSTEM_CREATED,
    SYSTEM_TABLE,
    TURNOVER_ROUTE,
)

_PARENT_SQL = text(
    f"SELECT s.kind, r.scope, r.voided FROM {SYSTEM_TABLE} s "
    "JOIN cur_core_record r ON r.id = s.id WHERE s.id = :id"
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
    return next(iter(found.items()))


def _require_system(conn: Connection, scope: str, parent_id: str) -> None:
    """``parent_id`` is a system of ``scope`` that the viewer may read."""
    if confidentiality.is_hidden(conn, parent_id):
        raise RecordNotFoundError(MSG_UNKNOWN)
    row = conn.execute(_PARENT_SQL, {"id": parent_id}).first()
    if row is None or row.scope != scope or bool(row.voided):
        raise RecordNotFoundError(MSG_UNKNOWN)
    if row.kind != KIND_SYSTEM:
        raise KitRuleError(MSG_NEEDS_PARENT)


def _no_gate(uow: UnitOfWork, cmd: CreateTraveler, **step: str) -> str:
    """The turnover traveler has no gate inspection: no quality word is asked by this command."""
    raise KitRuleError(MSG_GATE)


def handle_create_system(uow: UnitOfWork, cmd: CreateSystem) -> CommandResult:
    """Create one system or subsystem; a subsystem gets its turnover traveler."""
    if not cmd.scope.startswith("project:"):
        raise KitRuleError(MSG_NOT_PROJECT)
    if cmd.key != cmd.key.strip():  # "200 " would be a second system beside "200"
        raise KitRuleError(MSG_KEY_SPACE)
    cmd = correlated(cmd)
    conn = uow.conn()
    turnover: tuple[str, RouteDef] | None = None
    if cmd.kind == KIND_SUBSYSTEM:
        if cmd.parent_id is None:
            raise KitRuleError(MSG_NEEDS_PARENT)
        _require_system(conn, cmd.scope, cmd.parent_id)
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
                route_package=package,
                route_id=route.id,
                route_version=route.version,
            ),
            plan=_no_gate,  # the internal part of this command, which owns the subject
        )
        events.extend(traveler.events)
    return CommandResult(
        stream_id=system_id, key=made.key, version=created.new_version, events=events
    )
