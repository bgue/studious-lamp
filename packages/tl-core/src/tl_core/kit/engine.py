"""One handler for every declared command (piece S3). The order of the steps is ``hooks``' text."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from tl_schema.kit.ir import CommandIR, KitModule

from tl_core.kit.errors import KitErrors
from tl_core.kit.hooks import KitHooks
from tl_core.services.commands import Command, CommandResult
from tl_core.uow import UnitOfWork

Handler = Callable[[UnitOfWork, Any], CommandResult]


@dataclass(frozen=True)
class KitRow:
    """A row of the module's command table (``ModuleSpec.commands`` duck-types it)."""

    model: type[Command]
    handler: Handler
    access: str
    meta: dict[str, str] = field(default_factory=dict[str, str])


def handler_for(kit: KitModule, command: CommandIR, hooks: KitHooks, errors: KitErrors) -> Handler:
    raise NotImplementedError("S3")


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
    raise NotImplementedError("S3")
