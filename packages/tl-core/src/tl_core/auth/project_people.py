"""Who is on a project, by name: the read behind ``ui.people_source = members`` (P2-UX1-U1b).

``project_people`` answers ``[{actor, display_name}]`` and nothing else: no email, no role, no
class, no account id. The people are the active human accounts that hold an explicit module role
grant on the project (``cur_account_module_role``; a grant on ``*`` counts), plus the caller.

Hidden looks exactly like missing: a caller who is not on the project (and is not an active admin)
gets the same answer a project nobody has ever heard of gets, which is the caller alone. The
caller is always in the answer, so a remote session learns its own name from this read. An agent,
a service or an actor with no active account is answered with nothing at all; the routes and the
tool close agents before this function is reached, and this is the second layer.

The project is a bare id (``P123``); ``company`` reads the grants made on ``company``.
Module roles never filter records and give no clearance (ADR-0016 is unchanged).
"""

from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy import Connection, text

from tl_core.auth.names import username_key
from tl_core.settings.views import get_view

#: The setting that says where screens get people's names; ``admin`` closes this read.
SOURCE_KEY = "ui.people_source"


class PersonView(BaseModel):
    """One person: the actor id screens key names by, and the name to show. Nothing else."""

    actor: str
    display_name: str


def scope_of(project: str) -> str:
    """The grant scope of a project id: ``company`` stays, anything else is ``project:<id>``."""
    return project if project == "company" else f"project:{project}"


def project_people(conn: Connection, *, actor: str, project: str) -> list[PersonView]:
    """The named people the caller may see for ``project`` (see the module text).

    Ordered by display name then username, so two callers on the same project read the same
    order. A person with an empty display name is left out: there is nothing to show.
    """
    if not actor.startswith("user:"):
        return []
    me = (
        conn.execute(
            text(
                "SELECT account_id, username, display_name, is_admin FROM cur_account "
                "WHERE username = :u AND status = 'active' AND kind <> 'agent'"
            ),
            {"u": username_key(actor.partition(":")[2])},
        )
        .mappings()
        .first()
    )
    if me is None:
        return []
    mine = PersonView(actor=f"user:{me['username']}", display_name=str(me["display_name"]))
    own = [mine] if mine.display_name else []
    scope = scope_of(project)
    admin = bool(me["is_admin"])
    if not admin and get_view(conn, SOURCE_KEY).effective.value == "admin":
        return own  # the setting names an administrator's list: nobody else reads names here
    on_it = bool(
        conn.execute(
            text(
                "SELECT EXISTS (SELECT 1 FROM cur_account_module_role "
                "WHERE account_id = :a AND project = :scope)"
            ),
            {"a": str(me["account_id"]), "scope": scope},
        ).scalar_one()
    )
    if not (on_it or admin):
        return own  # one indexed lookup, then the same answer a project that does not exist gets
    members = (
        conn.execute(
            text(
                "SELECT DISTINCT a.account_id, a.username, a.display_name FROM cur_account a "
                "JOIN cur_account_module_role g ON g.account_id = a.account_id "
                "WHERE g.project = :scope AND a.status = 'active' AND a.kind <> 'agent' "
                "ORDER BY a.display_name, a.username"
            ),
            {"scope": scope},
        )
        .mappings()
        .all()
    )
    listed = [
        PersonView(actor=f"user:{row['username']}", display_name=str(row["display_name"]))
        for row in members
        if str(row["display_name"])
    ]
    return listed if any(p.actor == mine.actor for p in listed) else listed + own
