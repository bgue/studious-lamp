"""The layer check of the CLI's settings writes (owner ruling D5; ``tl_core.settings.permission``).

The caller is a platform admin when the stored session says so. With no session, on a ledger file
in a dev, test or ci setup, the caller is the file's owner and is not checked (as
``integration_support.admin_gate`` does: they can write the file anyway); a database server always
needs the session's roles. The refusal is the core one: ``error: you may not change settings at
this layer``.
"""

from __future__ import annotations

from tl_adapters.db import DbTarget, is_postgres
from tl_core.auth.env import dev_tokens_allowed
from tl_core.settings.permission import require_layer_writer, require_lock_writer
from tl_core.uow import UnitOfWork

from tl_cli.session import current_principal


def _owner(db: DbTarget) -> bool:
    """No session, on a dev, test or ci ledger file: the file's owner."""
    return current_principal(db) is None and dev_tokens_allowed() and not is_postgres(db)


def _admin(db: DbTarget) -> bool:
    principal = current_principal(db)
    return principal is not None and principal.is_admin and principal.kind == "person"


def require_layer(db: DbTarget, uow: UnitOfWork, actor: str, layer: str) -> None:
    """Refuse (``ForbiddenError``) unless ``actor`` may write ``layer``."""
    if not _owner(db):
        require_layer_writer(uow.conn(), actor, layer, admin=_admin(db))


def require_lock(db: DbTarget, uow: UnitOfWork, actor: str) -> None:
    if not _owner(db):
        require_lock_writer(uow.conn(), actor, admin=_admin(db))
