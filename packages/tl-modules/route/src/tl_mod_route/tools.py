"""Traveler reads (P2-RT2A S7a; ADR-0070 decision 7): ``list_travelers`` and ``get_traveler``.

The order is: the view word ``route.view`` of the actor on the project, then the view of
``tl_mod_route.views`` as ``confidentiality.current_viewer()``, the viewer ``guarded`` sets (the
lowest clearance for an agent), so a hidden traveler answers as a missing one. A null character is
in no key (Postgres refuses it as a parameter). No tool changes or proposes anything.
"""

from __future__ import annotations

from typing import Annotated, Final

from mcp.server.mcpserver import MCPServer
from pydantic import Field
from sqlalchemy import Connection
from tl_core import confidentiality
from tl_core.auth.module_roles import holder_for_actor, normalise_word, require_word
from tl_core.services.errors import RecordNotFoundError
from tl_mcp.context import McpContext
from tl_mcp.errors import MAX_PART, guarded, resource_name
from tl_mcp.schedule_read_tools import READ_ONLY

from tl_mod_route import MODULE
from tl_mod_route import views as route_views

#: ``identity.py`` ORs these into ``MCP_ACTIONS``; a tool not listed there is refused.
ROUTE_MCP_ACTIONS: frozenset[str] = frozenset({"mcp.list_travelers", "mcp.get_traveler"})

#: The access word of every route read, as on the API routes.
VIEW_WORD: Final = "route.view"

Project = Annotated[
    str,
    Field(min_length=1, max_length=MAX_PART, description="The project id, for example `P123`."),
]
Key = Annotated[str, Field(min_length=1, max_length=MAX_PART, description="The traveler's key.")]
Text = Annotated[str | None, Field(min_length=1, max_length=MAX_PART)]
Limit = Annotated[
    int, Field(ge=1, le=route_views.MAX_LIMIT, description="The most rows to list (default 50).")
]


def _require_view(conn: Connection, actor: str, scope: str) -> None:
    require_word(
        conn,
        holder_for_actor(conn, actor),
        scope=scope,
        module=MODULE,
        word=normalise_word(VIEW_WORD),
        what=VIEW_WORD,
    )


def list_travelers_impl(
    ctx: McpContext, *, project: str, state: str | None, subject_key: str | None, limit: int
) -> route_views.TravelerPage:
    if "\0" in project:
        return route_views.TravelerPage(rows=[], total=0)
    scope = f"project:{project}"
    with ctx.factory(True) as uow:
        _require_view(uow.conn(), ctx.actor, scope)
        if subject_key is not None and "\0" in subject_key:
            return route_views.TravelerPage(rows=[], total=0)
        return route_views.traveler_list(
            uow.conn(),
            scope,
            state=state,
            subject_key=subject_key,
            limit=limit,
            viewer=confidentiality.current_viewer(),
        )


def get_traveler_impl(ctx: McpContext, *, project: str, key: str) -> route_views.TravelerDetail:
    """One traveler. Missing, hidden, other-project and (to an agent) the traveler of an issue
    answer the same error."""
    missing = f"no traveler {key}"
    if "\0" in project:
        raise RecordNotFoundError(missing)
    scope = f"project:{project}"
    with ctx.factory(True) as uow:
        _require_view(uow.conn(), ctx.actor, scope)
        found = None
        if "\0" not in key:
            found = route_views.traveler_detail_for(
                uow.conn(), scope, key, ctx.actor, viewer=confidentiality.current_viewer()
            )
    if found is None:
        raise RecordNotFoundError(missing)
    return found


def register_route_tools(server: MCPServer, ctx: McpContext) -> None:
    """Add the two traveler read tools to ``server``."""

    @server.tool(annotations=READ_ONLY)
    def list_travelers(
        project: Project,
        state: Annotated[
            Text, Field(description="Only this state: Open, In progress, Complete, Closed or Void.")
        ] = None,
        subject_key: Annotated[
            Text, Field(description="Only travelers of this record key.")
        ] = None,
        limit: Limit = 50,
    ) -> route_views.TravelerPage:
        """List a project's travelers by key, with the total number of matches.

        Use `get_traveler` for one traveler's steps. Travelers you may not read are left out.
        """
        with guarded(ctx, "list_travelers", resource_name("traveler", project)):
            return list_travelers_impl(
                ctx, project=project, state=state, subject_key=subject_key, limit=limit
            )

    @server.tool(annotations=READ_ONLY)
    def get_traveler(project: Project, key: Key) -> route_views.TravelerDetail:
        """Get one traveler with its steps, their states and the assignment and inspection keys.

        A traveler that does not exist, that you may not read, or that is in another project
        gives the same error.
        """
        with guarded(ctx, "get_traveler", resource_name("traveler", project, key)):
            return get_traveler_impl(ctx, project=project, key=key)
