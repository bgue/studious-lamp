"""The only code a kit module writes: its real rules (ADR-0046 decision 4).

The engine runs one command in this order, in one unit of work: project scope, correlation id, the
target and every ``record`` input read as the viewer (hidden equals missing, one text), state,
version, ``check``, the declared states of the ``record`` inputs (after ``check``, so a module may
refuse in its own words), ``prepare``, the module event with any extra ones, the workflow
transition, links, ``after``. Access is decided before the engine runs, never in a hook.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import Connection
from tl_schema.kit.ir import CommandIR, RecordIR

from tl_core.kit.errors import KitErrors
from tl_core.ledger import Event
from tl_core.services.commands import Command
from tl_core.uow import UnitOfWork


@dataclass(frozen=True)
class KitRecord:
    """A record the viewer may read: its envelope, its state and its typed row."""

    id: str
    key: str
    title: str
    record_type: str
    state: str  # the workflow's initial state when it has not moved; "" without a workflow
    version: int
    created_on: str  # YYYY-MM-DD
    row: Mapping[str, Any]  # empty when the type has no table known to the kit


@dataclass(frozen=True)
class Ctx[C: Command]:
    uow: UnitOfWork
    cmd: C  # with a correlation id
    command: CommandIR
    record: RecordIR
    target: KitRecord | None  # the record acted on; None in a create until ``after``
    refs: Mapping[str, KitRecord]  # the loaded ``record`` inputs that were given, by input name
    now: datetime
    errors: KitErrors

    @property
    def conn(self) -> Connection:
        return self.uow.conn()

    @property
    def on(self) -> KitRecord:
        """The target of an act."""
        if self.target is None:
            raise LookupError(f"{self.command.name} has no target yet")
        return self.target


#: ``Step.transition`` when the hook leaves the move to the declaration.
DECLARED = "<declared>"


@dataclass(frozen=True)
class Step:
    """What ``prepare`` decided. ``values`` holds exactly the ``computed`` fields of the event."""

    values: Mapping[str, Any] = field(default_factory=dict[str, Any])
    more_events: tuple[tuple[str, Mapping[str, Any]], ...] = ()  # after the declared event
    transition: str | None = DECLARED  # a name replaces the declared move; None: no move
    title: str | None = None  # create with no title input
    key: str | None = None  # create: a key the module composed; None: the allocator gives one
    made: tuple[Event, ...] = ()  # events of records ``prepare`` made; first in the result


@dataclass(frozen=True)
class CommandHooks:
    """``check`` refuses and writes nothing, so a screen may also run it to see if an action is
    worth offering. ``prepare`` computes, and may make other records through core services."""

    check: Callable[[Ctx[Any]], None] | None = None
    prepare: Callable[[Ctx[Any]], Step] | None = None
    after: Callable[[Ctx[Any]], None] | None = None


#: ``(conn, event)``: the module's own projection of an event marked ``custom``.
ApplyHook = Callable[[Connection, Event], None]


@dataclass(frozen=True)
class KitHooks:
    commands: Mapping[str, CommandHooks] = field(default_factory=dict[str, CommandHooks])
    events: Mapping[str, ApplyHook] = field(default_factory=dict[str, ApplyHook])
    #: ``custom`` commands: the whole handler, ``(uow, cmd) -> CommandResult``
    handlers: Mapping[str, Any] = field(default_factory=dict[str, Any])
