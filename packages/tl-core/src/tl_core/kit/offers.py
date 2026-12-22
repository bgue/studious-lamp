"""Which declared commands a viewer may run on a record now (piece S3; ``tl_core.actions``)."""

from __future__ import annotations

from sqlalchemy import Connection
from tl_schema.kit.ir import InputIR, KitModule

from tl_core.actions import ActionsHook
from tl_core.auth.module_roles import Holder
from tl_core.kit.hooks import KitHooks


def actions_hook(kit: KitModule, record: str, hooks: KitHooks | None = None) -> ActionsHook:
    """Offers the acts on ``record`` whose ``states`` hold the record's state and whose table word
    the viewer holds, in the order of ``kit.commands``. State and word only: a ``check`` hook is
    the command's to refuse. A voided or closed record is offered nothing."""
    raise NotImplementedError("S3")


def readable_types(conn: Connection, holder: Holder, field: InputIR, scope: str) -> tuple[str, ...]:
    """The types of a ``record`` input whose owning module's ``read`` table word ``holder`` holds at
    ``scope``; a core type has no module and is kept. A picker never lists a register the person
    may not open, even when the command's own word lets them name one of its records."""
    raise NotImplementedError("S3")
