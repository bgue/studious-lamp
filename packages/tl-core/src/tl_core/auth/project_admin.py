"""Project administrators (P2-UX2-PA1, owner D1).

A project admin of ``P`` is an active person account, exactly the actor named, holding an explicit
``project_admin`` grant on ``project:P`` for module ``*``. The grant is never derived and the role
holds no access word; the resolver ignores it, so holding it never replaces derived roles and never
counts as an explicit grant for an agent's filing. It lets the holder grant and revoke module roles
on that project and write that project's settings; never a lock, never another project.
"""

from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy import Connection, text

from tl_core.auth import queries as account_queries
from tl_core.auth.errors import AccountNotFoundError
from tl_core.auth.module_roles import ALL_MODULES, PROJECT_ADMIN_ROLE


def is_project_admin(conn: Connection, actor: str, project: str) -> bool:
    """Whether ``actor`` is an admin of ``project`` (a bare id such as ``P1``)."""
    if not actor.startswith("user:") or not project or project == "company":
        return False
    found = account_queries.find_account(conn, username=actor.partition(":")[2])
    if (
        found is None
        or account_queries.actor_of(found) != actor
        or found.kind != "person"
        or found.status != "active"
    ):
        return False
    return (
        conn.execute(
            text(
                "SELECT 1 FROM cur_account_module_role WHERE account_id = :a AND project = :p "
                "AND module = :m AND role = :r"
            ),
            {
                "a": found.account_id,
                "p": f"project:{project}",
                "m": ALL_MODULES,
                "r": PROJECT_ADMIN_ROLE,
            },
        ).first()
        is not None
    )


class PersonRef(BaseModel):
    """What finding a person answers: enough to grant a role, nothing more."""

    account_id: str
    username: str
    display_name: str


#: The one answer to a name that finds no person (unknown, an agent, a service, disabled).
NOT_FOUND = "no such person"


def find_person(conn: Connection, key: str) -> PersonRef:
    """One active person by exact username (which may be an email address); ``AccountNotFoundError``
    with the fixed :data:`NOT_FOUND` for anything else. No search, no list (owner D7)."""
    found = account_queries.find_account(conn, username=key)
    if found is None or found.kind != "person" or found.status != "active":
        raise AccountNotFoundError(NOT_FOUND)
    return PersonRef(
        account_id=found.account_id, username=found.username, display_name=found.display_name
    )
