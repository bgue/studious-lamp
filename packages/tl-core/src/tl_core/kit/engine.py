"""One handler for every declared command (piece S3). The order of the steps is ``hooks``' text."""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from sqlalchemy import Connection, text
from tl_schema.kit.ir import CommandIR, KitModule, RecordIR

from tl_core import confidentiality
from tl_core.kit.common import correlated, version_of
from tl_core.kit.errors import MSG_STALE, MSG_UNKNOWN, KitErrors
from tl_core.kit.hooks import DECLARED, CommandHooks, Ctx, KitHooks, KitRecord, Step
from tl_core.ledger import NewEvent
from tl_core.modules import ModuleLoadError
from tl_core.services.commands import Command, CommandResult
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.links import AddLink, handle_add_link
from tl_core.services.records import create_module_record
from tl_core.services.workflow import TransitionWorkflow, handle_transition_workflow
from tl_core.uow import UnitOfWork
from tl_core.util import utcnow
from tl_core.workflow.provider import get_workflows

Handler = Callable[[UnitOfWork, Any], CommandResult]

_SQL_NAME = re.compile(r"[a-z][a-z0-9_]*")
_RECORD_SQL = text(
    "SELECT key, title, scope, type, voided, status, version, created_at "
    "FROM cur_core_record WHERE id = :id"
)


@dataclass(frozen=True)
class KitRow:
    """A row of the module's command table (``ModuleSpec.commands`` duck-types it)."""

    model: type[Command]
    handler: Handler
    access: str
    meta: dict[str, str] = field(default_factory=dict[str, str])


def initial_state(record_type: str, scope: str) -> str:
    """The initial state of the type's workflow at ``scope``; "" without a workflow."""
    definition = get_workflows().find(record_type, scope)
    return "" if definition is None else definition.initial_state


def closed_text(record: RecordIR, state: str) -> str:
    return f"{_a(state.lower())} {record.noun} accepts no further change"


def _a(words: str) -> str:
    return f"{'an' if words[:1].lower() in tuple('aeiou') else 'a'} {words}"


def _read(conn: Connection, kit: KitModule, record_id: str, found: Any) -> KitRecord:
    """The ``KitRecord`` of an envelope row. The caller has decided that it may be read."""
    row: dict[str, Any] = {}
    for record in kit.records:
        if record.record_type == found.type:
            if _SQL_NAME.fullmatch(record.table) is None:
                raise ModuleLoadError(f"module {kit.name!r}: a record has an unusable table name")
            typed = conn.execute(
                text(f"SELECT * FROM {record.table} WHERE id = :id"), {"id": record_id}
            ).mappings()
            got = typed.first()
            if got is None:
                raise LookupError(f"no {record.table} row for {record_id}")
            row = dict(got)
    state = found.status
    return KitRecord(
        id=record_id,
        key="" if found.key is None else str(found.key),
        title=str(found.title),
        record_type=str(found.type),
        state=initial_state(str(found.type), str(found.scope)) if state is None else str(state),
        version=int(found.version),
        created_on=str(found.created_at)[:10],
        row=row,
    )


def _load(
    conn: Connection, kit: KitModule, scope: str, record_id: str, types: Collection[str]
) -> KitRecord:
    """The record the viewer may read, in ``scope`` and of one of ``types``. Hidden, absent,
    voided, another project and another type answer alike."""
    try:
        confidentiality.require_visible(conn, record_id)
    except RecordNotFoundError:
        raise RecordNotFoundError(MSG_UNKNOWN) from None
    found = conn.execute(_RECORD_SQL, {"id": record_id}).first()
    if found is None or found.scope != scope or bool(found.voided) or found.type not in types:
        raise RecordNotFoundError(MSG_UNKNOWN)
    return _read(conn, kit, record_id, found)


def _require_state(record: RecordIR, command: CommandIR, state: str, errors: KitErrors) -> None:
    if state in record.closed:
        raise errors.state(closed_text(record, state))
    if state not in command.states:
        raise errors.state(
            f"{_a(record.noun)} that is {state} does not take {command.name}; "
            f"it needs {' or '.join(command.states)}"
        )


def _require_input_states(command: CommandIR, ctx: Ctx[Any]) -> None:
    for item in command.inputs:
        ref = ctx.refs.get(item.name)
        if ref is not None and item.record_states and ref.state not in item.record_states:
            raise ctx.errors.rule(
                f"{item.label} is {ref.state}; it must be {' or '.join(item.record_states)}"
            )


def _check_step(kit: KitModule, command: CommandIR, step: Step) -> None:
    """A hook that returns other fields or events than declared is a programming error."""
    if set(step.values) != set(command.computed):
        raise LookupError(f"{command.name}: prepare must return exactly the computed fields")
    declared = {e.event_type for e in kit.events}
    if any(event_type not in declared for event_type, _ in step.more_events):
        raise LookupError(f"{command.name}: prepare returned an undeclared event type")


def _events(
    kit: KitModule, command: CommandIR, cmd: Command, record_id: str, step: Step
) -> list[NewEvent]:
    policies = {e.event_type: e.feed_policy for e in kit.events}
    dumped = cmd.model_dump(mode="json")
    declared = {**{name: dumped[name] for name in command.payload}, **step.values}
    made: list[NewEvent] = []
    for event_type, values in ((command.event, declared), *step.more_events):
        payload = {"record_id": record_id, **values}
        if policies[event_type]:
            payload["feed_policy"] = policies[event_type]
        made.append(NewEvent(event_type=event_type, payload=payload))
    return made


def _run(
    uow: UnitOfWork,
    cmd: Any,
    kit: KitModule,
    command: CommandIR,
    hooks: CommandHooks,
    errors: KitErrors,
) -> CommandResult:
    record = kit.record(command.record)
    if not cmd.scope.startswith("project:"):
        raise errors.scope(f"{record.plural} belong to a project; the scope is {cmd.scope!r}")
    cmd = correlated(cmd)
    conn = uow.conn()

    target = None
    if command.kind == "act":
        target = _load(conn, kit, cmd.scope, getattr(cmd, command.target), (record.record_type,))
    refs: dict[str, KitRecord] = {}
    for item in command.inputs:
        value = getattr(cmd, item.name) if item.kind == "record" else None
        if value is not None:
            refs[item.name] = _load(conn, kit, cmd.scope, value, item.record_types)
    if target is not None:
        _require_state(record, command, target.state, errors)
        expected = cmd.expected_version
        if expected is not None and version_of(conn, target.id) != expected:
            raise errors.stale(MSG_STALE)

    ctx: Ctx[Any] = Ctx(
        uow=uow,
        cmd=cmd,
        command=command,
        record=record,
        target=target,
        refs=refs,
        now=utcnow(),
        errors=errors,
    )
    if hooks.check is not None:
        hooks.check(ctx)
    _require_input_states(command, ctx)
    step = Step() if hooks.prepare is None else hooks.prepare(ctx)
    _check_step(kit, command, step)

    created: CommandResult | None = None
    if target is None:
        title = getattr(cmd, command.title) if command.title else step.title
        if title is None:
            raise LookupError(f"{command.name}: a create needs a title")
        created = create_module_record(
            uow,
            cmd,
            record_type=record.record_type,
            title=title,
            key=step.key,
            composed_key=step.key is not None,
        )
        record_id, key = created.stream_id, created.key
        state = initial_state(record.record_type, cmd.scope)
    else:
        record_id, key, state = target.id, target.key, target.state

    appended = uow.append(
        stream_id=record_id,
        stream_type=record.record_type,
        scope=cmd.scope,
        expected_version=version_of(conn, record_id),
        events=_events(kit, command, cmd, record_id, step),
        actor=cmd.actor,
        source=cmd.source,
        correlation_id=cmd.correlation_id,
        causation_id=cmd.causation_id,
    )
    version = appended.new_version
    events = [*step.made, *(created.events if created else ()), *appended.events]

    transition = step.transition
    if transition == DECLARED:
        transition = dict(command.transitions).get(state)
    if transition is not None:
        moved = handle_transition_workflow(
            uow,
            TransitionWorkflow(
                actor=cmd.actor,
                source=cmd.source,
                scope=cmd.scope,
                correlation_id=cmd.correlation_id,
                causation_id=cmd.causation_id,
                stream_id=record_id,
                expected_version=version_of(conn, record_id),
                transition=transition,
                reason=None,
            ),
            by_module=True,
        )
        version = moved.version
        events.extend(moved.events)

    if target is None:
        for link in command.links:
            end = refs.get(link.to)
            if end is None:
                continue
            linked = handle_add_link(
                uow,
                AddLink(
                    actor=cmd.actor,
                    source=cmd.source,
                    scope=cmd.scope,
                    correlation_id=cmd.correlation_id,
                    causation_id=cmd.causation_id,
                    from_id=record_id,
                    to_id=end.id,
                    relation=link.relation,
                    link_source="rule",
                ),
                by_module=True,
            )
            events.extend(linked.events)

    if hooks.after is not None:
        if target is None:  # just made by this command: no lookup on the viewer's behalf
            found = conn.execute(_RECORD_SQL, {"id": record_id}).one()
            ctx = replace(ctx, target=_read(conn, kit, record_id, found))
        hooks.after(ctx)
    return CommandResult(stream_id=record_id, key=key, version=version, events=events)


def handler_for(kit: KitModule, command: CommandIR, hooks: KitHooks, errors: KitErrors) -> Handler:
    if command.kind == "custom":
        return hooks.handlers[command.name]
    mine = hooks.commands.get(command.name, CommandHooks())

    def handle(uow: UnitOfWork, cmd: Any) -> CommandResult:
        return _run(uow, cmd, kit, command, mine, errors)

    return handle


def _check_hooks(kit: KitModule, hooks: KitHooks) -> None:
    """Every declared hook is given and no other is."""
    declared = {(c.name, h) for c in kit.commands for h in c.hooks}
    given = {
        (name, h)
        for name, mine in hooks.commands.items()
        for h in ("check", "prepare", "after")
        if getattr(mine, h) is not None
    }
    declared |= {(c.name, "handler") for c in kit.commands if c.kind == "custom"}
    given |= {(name, "handler") for name in hooks.handlers}
    declared |= {(e.event_type, "apply") for e in kit.events if e.custom}
    given |= {(name, "apply") for name in hooks.events}
    for what, wrong in (
        ("a declared hook is missing", declared - given),
        ("a hook is given that is not declared", given - declared),
    ):
        if wrong:
            names = ", ".join(sorted(f"{name}.{hook}" for name, hook in wrong))
            raise ModuleLoadError(f"module {kit.name!r}: {what}: {names}")


def command_rows(
    kit: KitModule,
    models: Sequence[type[Command]],
    hooks: KitHooks | None = None,
    errors: KitErrors | None = None,
) -> tuple[KitRow, ...]:
    """One row per ``CommandIR``, in order, with ``meta={"delegation": ...}``.

    ``ModuleLoadError`` when a declared hook is missing, a given one is not declared, or the models
    and the commands do not match one to one by name.
    """
    hooks = hooks or KitHooks()
    errors = errors or KitErrors()
    _check_hooks(kit, hooks)
    by_name = {model.__name__: model for model in models}
    names = [c.name for c in kit.commands]
    if len(models) != len(names) or set(by_name) != set(names):
        raise ModuleLoadError(f"module {kit.name!r}: the models and the commands do not match")
    return tuple(
        KitRow(
            model=by_name[c.name],
            handler=handler_for(kit, c, hooks, errors),
            access=c.word,
            meta={"delegation": c.delegation},
        )
        for c in kit.commands
    )
