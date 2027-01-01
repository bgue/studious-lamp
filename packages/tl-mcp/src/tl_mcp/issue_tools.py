"""The issue tool (P2-QUAL-Q3a): ``propose_issue`` and no other.

It files a pending proposal of ``RaiseIssue`` (``proposals.submit``); nothing is raised until a
person with ``quality.issue.raise`` accepts it (ADR-0050 d7). ``about_key`` is resolved to an id
under the agent's viewer; an unknown or hidden key answers one text. There is no tool that reads,
voids or acts on an issue, and no owner is named by an agent.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from pydantic import Field
from tl_core.intent import Intent
from tl_core.services import proposals
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.queries import get_record
from tl_mod_quality._kit import RaiseIssue

from tl_mcp.context import McpContext
from tl_mcp.errors import MAX_PART, guarded, resource_name
from tl_mcp.intent_param import IntentParam
from tl_mcp.write_tools import (  # pyright: ignore[reportPrivateUsage]
    PROPOSES,
    AgentSummary,
    ProposalResult,
    _result,
)

#: ``identity.py`` ORs this into ``MCP_ACTIONS``; a tool not listed there is refused.
ISSUE_MCP_ACTIONS: frozenset[str] = frozenset({"mcp.propose_issue"})

IssueType = Literal["ncr", "car", "qsr", "deficiency", "calibration"]


def propose_issue_impl(
    ctx: McpContext,
    *,
    project: str,
    title: str,
    fields: dict[str, Any],
    about_key: str | None,
    summary: str | None,
    intent: Intent | None = None,
) -> ProposalResult:
    scope = f"project:{project}"
    about_id: str | None = None
    if about_key is not None:
        with ctx.factory(True) as uow:
            found = get_record(uow, scope, about_key)
        if found is None:
            raise RecordNotFoundError("no record with that key")
        about_id = str(found["id"])
    command = RaiseIssue(
        actor=ctx.actor,
        source=proposals.source_for(ctx.actor),
        scope=scope,
        title=title,
        about_id=about_id,
        intent=intent,
        **{name: value for name, value in fields.items() if value is not None},
    )
    # a deficiency with no category is raised as B (the handler's default)
    category = command.category or ("B" if command.issue_type == "deficiency" else None)
    line: list[str | proposals.Free] = [
        "Raise issue: ",
        proposals.quoted(title),
        f", {command.issue_type}",
        *proposals.details(
            ("severity", command.severity),
            ("category", category),
            ("due", command.due_on),
            ("about", about_key),
            say=proposals.named,
        ),
        *proposals.details(
            ("area", command.area),
            ("system", command.system),
            ("owner", command.owner_ref),
            ("description", command.description),
        ),
    ]
    view = proposals.submit(
        ctx.factory,
        tool="propose_issue",
        agent=ctx.actor,
        command=command,
        summary=proposals.program_summary(line, summary),
    )
    return _result(view)


def register_issue_tools(server: MCPServer, ctx: McpContext) -> None:
    """Add the proposing tool to ``server``."""

    @server.tool(annotations=PROPOSES)
    def propose_issue(
        project: Annotated[
            str,
            Field(min_length=1, max_length=MAX_PART, description="The project id, like `P123`."),
        ],
        issue_type: Annotated[IssueType, Field(description="The kind of issue.")],
        title: Annotated[str, Field(min_length=1, max_length=200, description="The title.")],
        description: Annotated[
            str | None, Field(min_length=1, max_length=1000, description="What is wrong.")
        ] = None,
        about_key: Annotated[
            str | None,
            Field(
                min_length=1,
                max_length=MAX_PART,
                description="The key of the record it is raised against, for example an NCR.",
            ),
        ] = None,
        severity: Annotated[
            Literal["minor", "major", "critical"] | None,
            Field(description="NCR, CAR, QSR and calibration only, where it is required."),
        ] = None,
        category: Annotated[
            Literal["A", "B", "C"] | None,
            Field(description="Deficiency only (default B)."),
        ] = None,
        area: Annotated[
            str | None, Field(min_length=1, max_length=64, description="The area it is in.")
        ] = None,
        system: Annotated[
            str | None,
            Field(min_length=1, max_length=64, description="The system it belongs to."),
        ] = None,
        due_on: Annotated[
            str | None, Field(max_length=10, description="The due date, YYYY-MM-DD.")
        ] = None,
        summary: AgentSummary = None,
        intent: IntentParam = None,
    ) -> ProposalResult:
        """Propose a new quality issue.

        Nothing is raised now. A person who may raise issues accepts it in the review queue.
        """
        fields: dict[str, Any] = {
            "issue_type": issue_type,
            "description": description,
            "severity": severity,
            "category": category,
            "area": area,
            "system": system,
            "due_on": due_on,
        }
        with guarded(ctx, "propose_issue", resource_name("issue", project)):
            return propose_issue_impl(
                ctx,
                project=project,
                title=title,
                fields=fields,
                about_key=about_key,
                summary=summary,
                intent=intent,
            )
