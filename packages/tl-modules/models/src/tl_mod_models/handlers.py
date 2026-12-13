"""The command handlers: each is the service function of its command."""

from __future__ import annotations

from tl_core.services.commands import CommandResult
from tl_core.uow import UnitOfWork

from tl_mod_models import service
from tl_mod_models.commands import (
    AddModelRevision,
    AddScope,
    RegisterModel,
    RetireModel,
    RetireScope,
)
from tl_mod_models.create_from_fragment import (
    AttachView,
    CreateFromFragment,
    attach_view,
    create_from_fragment,
)


def handle_register_model(uow: UnitOfWork, cmd: RegisterModel) -> CommandResult:
    return service.register_model(uow, cmd)


def handle_add_model_revision(uow: UnitOfWork, cmd: AddModelRevision) -> CommandResult:
    return service.add_model_revision(uow, cmd)


def handle_retire_model(uow: UnitOfWork, cmd: RetireModel) -> CommandResult:
    return service.retire_model(uow, cmd)


def handle_add_scope(uow: UnitOfWork, cmd: AddScope) -> CommandResult:
    return service.add_scope(uow, cmd)


def handle_retire_scope(uow: UnitOfWork, cmd: RetireScope) -> CommandResult:
    return service.retire_scope(uow, cmd)


def handle_create_from_fragment(uow: UnitOfWork, cmd: CreateFromFragment) -> CommandResult:
    return create_from_fragment(uow, cmd)


def handle_attach_view(uow: UnitOfWork, cmd: AttachView) -> CommandResult:
    return attach_view(uow, cmd)
