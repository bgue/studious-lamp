"""Who may write which settings layer (owner ruling D5, P2-TOOLS-SW1).

"Platform admins change company-wide settings. Project admins can change project-wide settings.
Everyone else: personal." So:

* ``company`` (and with it a lock or unlock, which is the company layer's): a platform admin
  (an active person account with the ``admin`` role) and nobody else;
* ``project:<id>``: whoever :func:`may_administer_project` says. There is no project-administrator
  role in the access model yet (the owner is asked), so today that is a platform admin only. It is
  the one function a real project-admin rule widens;
* ``user:<id>``: the person themself, for the keys the user layer allows (the service still checks
  ``ui.*``/``tui.*``);
* an ``agent:`` actor: never; an agent proposes and a person accepts (the accepting person's rights
  decide).

One refusal for every key and every layer: :class:`~tl_core.auth.errors.ForbiddenError` with
:data:`REFUSED`. It names neither the key nor the project, so a project the person cannot see
answers exactly like one that does not exist. Reads are not gated here.

Every write path calls :func:`require_layer_writer` before it looks at the key: the API routes, the
embedded client, the CLI and the ``ChangeSetting`` command (also what accepting a proposal runs).
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Connection

from tl_core.auth import queries as account_queries
from tl_core.auth.errors import ForbiddenError
from tl_core.settings.layers import COMPANY, LayerRef, parse_layer

REFUSED = "you may not change settings at this layer"


def is_platform_admin(conn: Connection, actor: str) -> bool:
    """An active person account whose own actor is ``actor`` and which holds ``admin``."""
    if not actor.startswith("user:"):
        return False
    found = account_queries.find_account(conn, username=actor.partition(":")[2])
    return (
        found is not None
        and account_queries.actor_of(found) == actor
        and found.kind == "person"
        and found.status == "active"
        and "admin" in found.roles
    )


def may_administer_project(
    conn: Connection,  # noqa: ARG001 - the rule that widens this reads the ledger
    actor: str,  # noqa: ARG001
    project: str,  # noqa: ARG001
    *,
    admin: bool,
) -> bool:
    """Whether ``actor`` administers ``project`` for settings.

    No project-administrator notion exists yet, so only a platform admin does. Widen here, and
    nowhere else, when the owner defines one.
    """
    return admin


def may_write_layer(
    conn: Connection, actor: str, layer: str | LayerRef, *, admin: bool | None = None
) -> bool:
    """Whether ``actor`` may change settings at ``layer``. ``admin`` (when the caller already knows
    it, as the CLI does) replaces the account lookup."""
    ref = parse_layer(layer) if isinstance(layer, str) else layer
    if actor.startswith("agent:") or not actor.startswith("user:"):
        return False
    is_admin = is_platform_admin(conn, actor) if admin is None else admin
    if ref.kind == "company":
        return is_admin
    if ref.kind == "project":
        assert ref.ident is not None
        return may_administer_project(conn, actor, ref.ident, admin=is_admin)
    return ref.ident == actor.partition(":")[2]  # user layer: your own, nobody else's


def require_layer_writer(
    conn: Connection, actor: str, layer: str | LayerRef, *, admin: bool | None = None
) -> LayerRef:
    """Raise ``ForbiddenError`` (:data:`REFUSED`) unless ``actor`` may change ``layer``."""
    ref = parse_layer(layer) if isinstance(layer, str) else layer
    if not may_write_layer(conn, actor, ref, admin=admin):
        raise ForbiddenError(REFUSED)
    return ref


def require_lock_writer(conn: Connection, actor: str, *, admin: bool | None = None) -> None:
    """Locking and unlocking a key is a write of the company layer."""
    require_layer_writer(conn, actor, COMPANY, admin=admin)


@dataclass(frozen=True)
class WritableLayers:
    """What the signed-in person may write: the answer the forms are built from."""

    company: bool
    project: bool
    user: str | None  # the personal layer's name (`user:<name>`), None when there is none
    lock: bool


def writable_layers(
    conn: Connection, actor: str, *, project: str | None = None, admin: bool | None = None
) -> WritableLayers:
    """The layers ``actor`` may write; ``project`` is the one in view (None: no project)."""
    person = actor.startswith("user:")
    mine = f"user:{actor.partition(':')[2]}" if person else None
    is_admin = is_platform_admin(conn, actor) if admin is None else admin
    return WritableLayers(
        company=person and is_admin,
        project=person
        and project is not None
        and may_administer_project(conn, actor, project, admin=is_admin),
        user=mine,
        lock=person and is_admin,
    )
