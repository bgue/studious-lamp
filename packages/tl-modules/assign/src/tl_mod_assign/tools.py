"""Assignment reads (P2-RT2A S7a; ADR-0070 decision 7): ``list_assignments`` and
``get_assignment``.

The order is: the view word ``assign.view`` of the actor on the project, then the view of
``tl_mod_assign.views`` as ``confidentiality.current_viewer()``, the viewer ``guarded`` sets (the
lowest clearance for an agent), so a hidden assignment answers as a missing one. A null character
is in no key (Postgres refuses it as a parameter). No tool changes or proposes anything; a crew is
read through ``get_register_record``.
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

from tl_mod_assign import MODULE
from tl_mod_assign import views as assign_views

#: ``identity.py`` ORs these into ``MCP_ACTIONS``; a tool not listed there is refused.
ASSIGN_MCP_ACTIONS: frozenset[str] = frozenset({"mcp.list_assignments", "mcp.get_assignment"})

#: The access word of every assign read, as on the API routes.
VIEW_WORD: Final = "assign.view"

Project = Annotated[
    str,
    Field(min_length=1, max_length=MAX_PART, description="The project id, for example `P123`."),
]
Key = Annotated[str, Field(min_length=1, max_length=MAX_PART, description="The assignment's key.")]
Text = Annotated[str | None, Field(min_length=1, max_length=MAX_PART)]
Limit = Annotated[
    int, Field(ge=1, le=assign_views.MAX_LIMIT, description="The most rows to list (default 50).")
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


def list_assignments_impl(
    ctx: McpContext,
    *,
    project: str,
    state: str | None,
    assignee: str | None,
    on: str | None,
    limit: int,
) -> assign_views.AssignmentPage:
    if "\0" in project:
        return assign_views.AssignmentPage(rows=[], total=0)
    scope = f"project:{project}"
    with ctx.factory(True) as uow:
        _require_view(uow.conn(), ctx.actor, scope)
        if assignee is not None and "\0" in assignee:
            return assign_views.AssignmentPage(rows=[], total=0)
        return assign_views.assignment_list(
            uow.conn(),
            scope,
            state=state,
            assignee_id=assignee,
            on=on,
            limit=limit,
            viewer=confidentiality.current_viewer(),
        )


def get_assignment_impl(
    ctx: McpContext, *, project: str, key: str
) -> assign_views.AssignmentDetail:
    """One assignment. Missing, hidden and other-project answer the same error."""
    missing = f"no assignment {key}"
    if "\0" in project:
        raise RecordNotFoundError(missing)
    scope = f"project:{project}"
    with ctx.factory(True) as uow:
        _require_view(uow.conn(), ctx.actor, scope)
        found = None
        if "\0" not in key:
            found = assign_views.assignment_detail(
                uow.conn(), scope, key, viewer=confidentiality.current_viewer()
            )
    if found is None:
        raise RecordNotFoundError(missing)
    return found


def register_assign_tools(server: MCPServer, ctx: McpContext) -> None:
    """Add the two assignment read tools to ``server``."""

    @server.tool(annotations=READ_ONLY)
    def list_assignments(
        project: Project,
        state: Annotated[
            Text,
            Field(
                description="Only this state: Offered, Countered, Declined, Accepted, On the way, "
                "On site, Missed, Done, Confirmed or Cancelled."
            ),
        ] = None,
        assignee: Annotated[
            Text, Field(description="Only this assignee, for example `user:rob`.")
        ] = None,
        on: Annotated[
            Text, Field(description="Only windows that hold this day, YYYY-MM-DD.")
        ] = None,
        limit: Limit = 50,
    ) -> assign_views.AssignmentPage:
        """List a project's assignments by key, with the total number of matches.

        Use `get_assignment` for one assignment's lines. Assignments you may not read are left
        out.
        """
        with guarded(ctx, "list_assignments", resource_name("assignment", project)):
            return list_assignments_impl(
                ctx, project=project, state=state, assignee=assignee, on=on, limit=limit
            )

    @server.tool(annotations=READ_ONLY)
    def get_assignment(project: Project, key: Key) -> assign_views.AssignmentDetail:
        """Get one assignment with its lines, window, assignee and state.

        An assignment that does not exist, that you may not read, or that is in another project
        gives the same error.
        """
        with guarded(ctx, "get_assignment", resource_name("assignment", project, key)):
            return get_assignment_impl(ctx, project=project, key=key)
