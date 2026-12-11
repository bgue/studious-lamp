"""Agent tools of the certified schedule (P2-SCH2): four read-only tools over ``certified.py``.

The tools return the models of ``tl_mod_schedule.certified`` unchanged, so an agent, a route and
the CLI see the same rows. The actions in ``CERTIFIED_MCP_ACTIONS`` are in
``tl_mcp.identity.MCP_ACTIONS`` (owner decision Q9, 2026-12-11: agents read certified schedules).
``guarded`` is the entry check on the action; then each tool asks the module word
``schedule.view`` the agent holds on the project, as the routes do (``routes_certified_tables``),
before any read: an agent reads what a person holding that word on that project may read. No
tool writes, and none is a resource or a prompt.
"""

from __future__ import annotations

from typing import Annotated, Final, Literal

from mcp.server.mcpserver import MCPServer
from pydantic import Field
from tl_core.auth.module_roles import holder_for_actor, normalise_word, require_word
from tl_core.uow import UnitOfWork
from tl_mcp.context import McpContext
from tl_mcp.errors import MAX_PART, guarded, resource_name
from tl_mcp.schedule_read_tools import READ_ONLY, Project, Schedule

from tl_mod_schedule import MODULE, certified

#: The ``mcp.<tool>`` actions the four tools ask the authorizer about. ``identity.py`` ORs them
#: into ``MCP_ACTIONS``; a tool not listed there is refused.
CERTIFIED_MCP_ACTIONS: Final[frozenset[str]] = frozenset(
    {
        "mcp.list_certified_schedules",
        "mcp.get_certified_schedule",
        "mcp.list_certified_activities",
        "mcp.list_certified_relationships",
    }
)

Number = Annotated[int, Field(ge=1, le=10**9, description="The certification's number, `3`.")]
Limit = Annotated[
    int,
    Field(ge=1, le=certified.MAX_ROWS, description="The most rows to return (1 to 5000)."),
]
Offset = Annotated[
    int,
    Field(ge=0, le=certified.MAX_OFFSET, description="Rows to skip."),
]


VIEW_WORD = "schedule.view"


def _scope(project: str) -> str:
    return f"project:{project}"


def _require_view(ctx: McpContext, uow: UnitOfWork, project: str) -> None:
    """The module word ``schedule.view`` on the project for the server's actor, before any read.

    The same question the routes ask (``require_word``): an agent holds what its account's grants
    and roles give, at most the agent roles. A refusal is a ``ForbiddenError`` with one text per
    project, whatever the tool, and nothing is read.
    """
    require_word(
        uow.conn(),
        holder_for_actor(uow.conn(), ctx.actor),
        scope=_scope(project),
        module=MODULE,
        word=normalise_word(VIEW_WORD),
        what=VIEW_WORD,
    )


def list_certified_schedules_impl(
    ctx: McpContext,
    *,
    project: str,
    schedule: str | None,
    kind: str | None,
    status: Literal["current", "past", "all"],
    as_of: str | None,
    limit: int,
    offset: int,
) -> certified.CertifiedList:
    """The certifications of the project, the same rows the routes give."""
    with ctx.factory(True) as uow:
        _require_view(ctx, uow, project)
        return certified.certified_list(
            uow.conn(),
            _scope(project),
            schedule=schedule,
            kind=kind,
            status=status,
            as_of=as_of,
            limit=limit,
            offset=offset,
        )


def get_certified_schedule_impl(
    ctx: McpContext, *, project: str, schedule: str, number: int
) -> certified.CertifiedScheduleView:
    """One certification's header."""
    with ctx.factory(True) as uow:
        _require_view(ctx, uow, project)
        return certified.certified_header(uow.conn(), _scope(project), schedule, number)


def list_certified_activities_impl(
    ctx: McpContext, *, project: str, schedule: str, number: int, limit: int, offset: int
) -> certified.ActivityTable:
    """A page of the activities of one certification."""
    with ctx.factory(True) as uow:
        _require_view(ctx, uow, project)
        return certified.certified_activities(
            uow.conn(), _scope(project), schedule, number, limit=limit, offset=offset
        )


def list_certified_relationships_impl(
    ctx: McpContext, *, project: str, schedule: str, number: int, limit: int, offset: int
) -> certified.RelationshipTable:
    """A page of the relationships of one certification."""
    with ctx.factory(True) as uow:
        _require_view(ctx, uow, project)
        return certified.certified_relationships(
            uow.conn(), _scope(project), schedule, number, limit=limit, offset=offset
        )


def register_certified_tools(server: MCPServer, ctx: McpContext) -> None:
    """Add the four read-only certified-schedule tools."""

    @server.tool(annotations=READ_ONLY)
    def list_certified_schedules(
        project: Project,
        schedule: Annotated[
            Schedule | None, Field(description="Only this schedule's certifications.")
        ] = None,
        kind: Annotated[
            str | None, Field(max_length=MAX_PART, description="Only this kind of certification.")
        ] = None,
        status: Annotated[
            Literal["current", "past", "all"],
            Field(description="Current (default), past or all of them."),
        ] = "current",
        as_of: Annotated[
            str | None,
            Field(
                max_length=10,
                description="A day, `YYYY-MM-DD`: what was in force that day (ignores status).",
            ),
        ] = None,
        limit: Limit = certified.DEFAULT_ROWS,
        offset: Offset = 0,
    ) -> certified.CertifiedList:
        """List a project's certified schedules by schedule code, kind, then number, newest first.

        `status` picks current, past or all; `as_of` gives what was in force on that day. A limit
        above 5000 is refused, not cut down. A schedule that does not exist gives the same error
        as a missing certification.
        """
        with guarded(ctx, "list_certified_schedules", resource_name("certified_schedule", project)):
            return list_certified_schedules_impl(
                ctx,
                project=project,
                schedule=schedule,
                kind=kind,
                status=status,
                as_of=as_of,
                limit=limit,
                offset=offset,
            )

    @server.tool(annotations=READ_ONLY)
    def get_certified_schedule(
        project: Project,
        schedule: Schedule,
        number: Number,
    ) -> certified.CertifiedScheduleView:
        """Get one certified schedule's header: its status, kind, certifier and source file.

        A certification that does not exist, that is in another project or that is unknown gives
        the same error.
        """
        with guarded(
            ctx,
            "get_certified_schedule",
            resource_name("certified_schedule", project, schedule, str(number)),
        ):
            return get_certified_schedule_impl(
                ctx, project=project, schedule=schedule, number=number
            )

    @server.tool(annotations=READ_ONLY)
    def list_certified_activities(
        project: Project,
        schedule: Schedule,
        number: Number,
        limit: Limit = certified.DEFAULT_ROWS,
        offset: Offset = 0,
    ) -> certified.ActivityTable:
        """List a page of the activities of one certified schedule, with the header and total.

        A limit above 5000 is refused, not cut down. Use `next_offset` for the next page.
        """
        with guarded(
            ctx,
            "list_certified_activities",
            resource_name("certified_schedule", project, schedule, str(number)),
        ):
            return list_certified_activities_impl(
                ctx, project=project, schedule=schedule, number=number, limit=limit, offset=offset
            )

    @server.tool(annotations=READ_ONLY)
    def list_certified_relationships(
        project: Project,
        schedule: Schedule,
        number: Number,
        limit: Limit = certified.DEFAULT_ROWS,
        offset: Offset = 0,
    ) -> certified.RelationshipTable:
        """List a page of the relationships of one certified schedule, with the header and total.

        A limit above 5000 is refused, not cut down. Use `next_offset` for the next page.
        """
        with guarded(
            ctx,
            "list_certified_relationships",
            resource_name("certified_schedule", project, schedule, str(number)),
        ):
            return list_certified_relationships_impl(
                ctx, project=project, schedule=schedule, number=number, limit=limit, offset=offset
            )
