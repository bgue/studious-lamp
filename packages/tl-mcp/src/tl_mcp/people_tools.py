"""The names of the people on a project (P2-UX1-U1b): one read, closed to agents.

The tool exists so the MCP face has the same read as the API and the embedded client, and so the
walks prove it answers a hidden project exactly as a missing one. ``mcp.list_project_people`` is in
``CLOSED_MCP_ACTIONS``, not in ``MCP_ACTIONS``: the role authorizer refuses it to every agent until
a person adds it to the allow-list (AGENTS.md: authorization is closed for agents; APPROVALS).
"""

from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import MCPServer
from pydantic import Field
from tl_core.auth.project_people import PersonView, project_people

from tl_mcp.context import McpContext
from tl_mcp.errors import MAX_PART, guarded, resource_name
from tl_mcp.schedule_read_tools import READ_ONLY

#: Registered tools that no agent may call. ``test_mcp_identity`` checks they exist and that the
#: agent authorizer refuses each one.
CLOSED_MCP_ACTIONS: frozenset[str] = frozenset({"mcp.list_project_people"})

Project = Annotated[
    str,
    Field(min_length=1, max_length=MAX_PART, description="The project id, for example `P123`."),
]


def list_project_people_impl(ctx: McpContext, *, project: str) -> list[PersonView]:
    """The caller's view of ``project``'s people; the caller alone for a hidden or missing one."""
    with ctx.factory(True) as uow:
        return project_people(uow.conn(), actor=ctx.actor, project=project)


def register_people_tools(server: MCPServer, ctx: McpContext) -> None:
    """Add the project people read to ``server``."""

    @server.tool(annotations=READ_ONLY)
    def list_project_people(project: Project) -> list[PersonView]:
        """List the names of the people on a project: actor id and display name only.

        A project you are not on answers exactly as a project that does not exist: yourself alone.
        Agents may not call this tool.
        """
        with guarded(ctx, "list_project_people", resource_name("people", project)):
            return list_project_people_impl(ctx, project=project)
