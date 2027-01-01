"""``propose_system`` and ``propose_members`` (P2-COMPLETIONS-S5; ADR-0090 d11).

Each only files a pending proposal that a person accepts. A tag is checked by the command alone.
"""

from __future__ import annotations

from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from pydantic import Field
from tl_core.intent import Intent
from tl_core.kit.fields import KitCommand
from tl_core.services import proposals
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.queries import get_record
from tl_mod_completions._kit import AssignMembers, CreateSystem
from tl_mod_completions.names import SYSTEM

from tl_mcp.context import McpContext
from tl_mcp.errors import MAX_PART, guarded, resource_name
from tl_mcp.intent_param import IntentParam
from tl_mcp.write_tools import (  # pyright: ignore[reportPrivateUsage]
    PROPOSES,
    AgentSummary,
    ProposalResult,
    _result,
)

COMPLETIONS_MCP_ACTIONS: frozenset[str] = frozenset({"mcp.propose_system", "mcp.propose_members"})

# not blank, and no comma or line end: the command would read two tags
TagNumber = Annotated[str, Field(max_length=MAX_PART, pattern=r"^[^,\r\n]*[^,\s][^,\r\n]*$")]
Project = Annotated[
    str, Field(min_length=1, max_length=MAX_PART, description="The project id, like `P123`.")
]


def _system_id(ctx: McpContext, scope: str, key: str) -> str:
    """The id of the system or subsystem ``key`` of ``scope``, read as the agent."""
    with ctx.factory(True) as uow:
        found = get_record(uow, scope, key)
    if found is None or found["voided"] or found["type"] != SYSTEM:
        raise RecordNotFoundError("no record with that key")
    return str(found["id"])


def _file(
    ctx: McpContext,
    tool: str,
    command: KitCommand,
    summary: str | None,
    line: list[str | proposals.Free],
) -> ProposalResult:
    view = proposals.submit(
        ctx.factory,
        tool=tool,
        agent=ctx.actor,
        command=command,
        summary=proposals.program_summary(line, summary),
    )
    return _result(view)


def propose_system_impl(
    ctx: McpContext,
    *,
    project: str,
    kind: Literal["system", "subsystem"],
    key: str,
    title: str,
    parent_key: str | None,
    summary: str | None,
    intent: Intent | None = None,
) -> ProposalResult:
    scope = f"project:{project}"
    command = CreateSystem(
        actor=ctx.actor,
        source=proposals.source_for(ctx.actor),
        scope=scope,
        kind=kind,
        key=key,
        title=title,
        parent_id=None if parent_key is None else _system_id(ctx, scope, parent_key),
        intent=intent,
    )
    line: list[str | proposals.Free] = [
        f"Create {kind}: ",
        proposals.named(key),
        " ",
        proposals.quoted(title),
        *proposals.details(("in", parent_key), say=proposals.named),
    ]
    return _file(ctx, "propose_system", command, summary, line)


def propose_members_impl(
    ctx: McpContext,
    *,
    project: str,
    system_key: str,
    tags: list[str],
    summary: str | None,
    intent: Intent | None = None,
) -> ProposalResult:
    scope = f"project:{project}"
    command = AssignMembers(
        actor=ctx.actor,
        source=proposals.source_for(ctx.actor),
        scope=scope,
        system=_system_id(ctx, scope, system_key),
        tags="\n".join(tags),
        intent=intent,
    )
    once = list(dict.fromkeys(number.strip() for number in tags))  # the command takes a repeat once
    line: list[str | proposals.Free] = [f"Assign {len(once)} tags to ", proposals.named(system_key)]
    for count, number in enumerate(once):
        line += [", " if count else ": ", proposals.named(number)]
    return _file(ctx, "propose_members", command, summary, line)


def register_completions_tools(server: MCPServer, ctx: McpContext) -> None:
    """Add the two proposing tools to ``server``."""

    @server.tool(annotations=PROPOSES)
    def propose_system(
        project: Project,
        kind: Annotated[Literal["system", "subsystem"], Field(description="Which of the two.")],
        key: Annotated[str, Field(min_length=1, max_length=64, description="The client's number.")],
        title: Annotated[str, Field(min_length=1, max_length=200, description="The title.")],
        parent_key: Annotated[
            str | None,
            Field(
                min_length=1,
                max_length=MAX_PART,
                description="The key of the system a subsystem belongs to.",
            ),
        ] = None,
        summary: AgentSummary = None,
        intent: IntentParam = None,
    ) -> ProposalResult:
        """Propose a new system or subsystem.

        Nothing is made now. A person who may edit systems accepts it in the review queue.
        """
        with guarded(ctx, "propose_system", resource_name("system", project)):
            return propose_system_impl(
                ctx,
                project=project,
                kind=kind,
                key=key,
                title=title,
                parent_key=parent_key,
                summary=summary,
                intent=intent,
            )

    @server.tool(annotations=PROPOSES)
    def propose_members(
        project: Project,
        system_key: Annotated[
            str,
            Field(min_length=1, max_length=MAX_PART, description="The key of the subsystem."),
        ],
        tags: Annotated[
            list[TagNumber],
            Field(min_length=1, max_length=100, description="The tag numbers to put in it."),
        ],
        summary: AgentSummary = None,
        intent: IntentParam = None,
    ) -> ProposalResult:
        """Propose tags as members of a subsystem.

        Nothing is made now. A person who may edit systems accepts it in the review queue.

        The tag numbers must fit in 300 characters together; propose less at once.
        """
        with guarded(ctx, "propose_members", resource_name("system", project)):
            return propose_members_impl(
                ctx,
                project=project,
                system_key=system_key,
                tags=tags,
                summary=summary,
                intent=intent,
            )
