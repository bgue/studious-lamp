"""Assignment reads and one proposal (P2-RT2A S7a, S7b; ADR-0070 decision 7):
``list_assignments``, ``get_assignment`` and ``propose_assignment_offer``.

``propose_assignment_offer`` files a pending proposal of ``OfferAssignment``
(``proposals.submit``): a person with ``assign.offer`` accepts it and is the one who offered. Keys
are resolved as the agent reads them: a traveler key answers as in the traveler tools
(``tl_mod_route.tools``), and a crew key that is not a readable crew of the project answers the one
text of an unknown assignee. No tool accepts, declines, answers or cancels.

The order is: the view word ``assign.view`` of the actor on the project, then the view of
``tl_mod_assign.views`` as ``confidentiality.current_viewer()``, the viewer ``guarded`` sets (the
lowest clearance for an agent), so a hidden assignment answers as a missing one. A null character
is in no key (Postgres refuses it as a parameter). A crew is
read through ``get_register_record``.
"""

from __future__ import annotations

from typing import Annotated, Final, Literal

from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection
from tl_core import confidentiality
from tl_core.auth.module_roles import holder_for_actor, normalise_word, require_word
from tl_core.intent import Intent
from tl_core.services import proposals
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.queries import get_record
from tl_core.uow import UnitOfWork
from tl_mcp.context import McpContext
from tl_mcp.errors import MAX_PART, guarded, resource_name
from tl_mcp.intent_param import IntentParam
from tl_mcp.schedule_read_tools import READ_ONLY
from tl_mcp.write_tools import (  # pyright: ignore[reportPrivateUsage]
    PROPOSES,
    AgentSummary,
    ProposalResult,
    _result,
)
from tl_mod_route.tools import proposing_scope, refuse_ids, traveler_id_of

from tl_mod_assign import MODULE
from tl_mod_assign import views as assign_views
from tl_mod_assign.commands import (
    DATE_PATTERN,
    MAX_ID,
    MAX_LINES,
    MAX_SHORT,
    MAX_TEXT,
    Line,
    OfferAssignment,
)
from tl_mod_assign.errors import (
    MSG_ONE_TRAVELER,
    MSG_STEP_ON_ASSIGNMENT,
    MSG_UNKNOWN_ASSIGNEE,
    MSG_WINDOW,
    AssignRuleError,
    AssignStateError,
)
from tl_mod_assign.names import CREW

#: ``identity.py`` ORs these into ``MCP_ACTIONS``; a tool not listed there is refused.
ASSIGN_MCP_ACTIONS: frozenset[str] = frozenset(
    {"mcp.list_assignments", "mcp.get_assignment", "mcp.propose_assignment_offer"}
)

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


Day = Annotated[str, Field(pattern=DATE_PATTERN, max_length=10, description="YYYY-MM-DD.")]


class OfferLine(BaseModel):
    """One line of a proposed offer: a step of a traveler, or a piece of work in words."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    kind: Literal["step", "work"]
    traveler_key: str | None = Field(default=None, min_length=1, max_length=MAX_PART)
    step_key: str | None = Field(default=None, min_length=1, max_length=MAX_PART)
    text: str | None = Field(default=None, min_length=1, max_length=MAX_TEXT)
    qty: str | None = Field(default=None, max_length=16)
    unit: str | None = Field(default=None, max_length=16)


def _assignee_id(uow: UnitOfWork, scope: str, assignee: str) -> tuple[str, str]:
    """``(assignee kind, assignee id)``. A ``user:`` name is checked by the handler; anything else
    is a crew key. Unknown, not a crew, and a null character are one text."""
    if "\0" not in assignee:
        if assignee.startswith("user:"):
            return "person", assignee
        found = get_record(uow, scope, assignee)
        if found is not None and found["type"] == CREW:
            return "crew", str(found["id"])
    raise AssignRuleError(MSG_UNKNOWN_ASSIGNEE)


def _offer_line(
    assignee: str, command: OfferAssignment, lines: list[OfferLine]
) -> list[str | proposals.Free]:
    """What the offer says: who (a crew by its key), when, the traveler and its steps, how many
    lines are work in words, the shift and where. Every value is the one the
    agent sent, and it read the traveler and the crew to file it."""
    said = (
        f"Offer work to {proposals.named(assignee)}, {command.window_start} to {command.window_end}"
    )
    steps = [x for x in lines if x.kind == "step"]
    if steps:
        keys = ", ".join(proposals.named(str(x.step_key)) for x in steps)
        said += f": {proposals.named(str(steps[0].traveler_key))} steps {keys}"
    if words := len(lines) - len(steps):
        said += f"; {words} {'line' if words == 1 else 'lines'} of work in words"
    found: list[str | proposals.Free] = [said]
    for name, value in (
        ("shift", command.shift),
        ("place", command.place),
        ("location", command.location_ref),
    ):
        if value is not None:
            found += [f"; {name} ", proposals.quoted(value)]
    return found


def propose_assignment_offer_impl(
    ctx: McpContext,
    *,
    project: str,
    assignee: str,
    window_start: str,
    window_end: str,
    lines: list[OfferLine],
    shift: str | None,
    place: str | None,
    location_ref: str | None,
    summary: str | None,
    intent: Intent | None = None,
) -> ProposalResult:
    refuse_ids(
        assignee,
        window_start,
        window_end,
        [line.model_dump() for line in lines],
        shift,
        place,
        location_ref,
        summary,
    )
    scope = proposing_scope(project)
    with ctx.factory(True) as uow:
        _require_view(uow.conn(), ctx.actor, scope)
        # the lines and the window are checked before the assignee is looked up, so that a wrong
        # offer answers alike for a name that is an assignee and one that is not
        travelers = {
            line.traveler_key: traveler_id_of(uow, ctx.actor, scope, line.traveler_key)
            for line in lines
            if line.traveler_key is not None
        }
        command = OfferAssignment(
            actor=ctx.actor,
            source=proposals.source_for(ctx.actor),
            scope=scope,
            assignee_id="user:",  # replaced below, once the offer itself is sound
            window_start=window_start,
            window_end=window_end,
            shift=shift,
            place=place,
            location_ref=location_ref,
            lines=[
                Line(
                    kind=line.kind,
                    traveler_id=None if line.traveler_key is None else travelers[line.traveler_key],
                    # a null character is in no step key; Postgres refuses it as a parameter
                    step_key=None if line.step_key is None else line.step_key.replace("\0", "?"),
                    text=line.text,
                    qty=line.qty,
                    unit=line.unit,
                )
                for line in lines
            ],
            intent=intent,
        )
        if command.window_end < command.window_start:
            raise AssignRuleError(MSG_WINDOW)
        if len(set(travelers.values())) > 1:
            raise AssignRuleError(MSG_ONE_TRAVELER)
        steps = [(x.traveler_id, x.step_key) for x in command.lines if x.kind == "step"]
        if len(set(steps)) != len(steps):
            raise AssignStateError(MSG_STEP_ON_ASSIGNMENT)
        kind, assignee_id = _assignee_id(uow, scope, assignee)
    command = command.model_copy(
        update={
            "assignee_kind": "crew" if kind == "crew" else "person",
            "assignee_id": assignee_id,
        }
    )
    line = _offer_line(assignee, command, lines)
    view = proposals.submit(
        ctx.factory,
        tool="propose_assignment_offer",
        agent=ctx.actor,
        command=command,
        summary=proposals.program_summary(line, summary),
    )
    return _result(view)


def _register_proposals(server: MCPServer, ctx: McpContext) -> None:
    @server.tool(annotations=PROPOSES)
    def propose_assignment_offer(
        project: Project,
        assignee: Annotated[
            str,
            Field(
                min_length=1,
                max_length=MAX_ID,
                description="`user:<name>` of a person, or the key of a crew.",
            ),
        ],
        window_start: Day,
        window_end: Day,
        lines: Annotated[
            list[OfferLine],
            Field(
                min_length=1,
                max_length=MAX_LINES,
                description="Each a step (`traveler_key`, `step_key`) or work in words (`text`, "
                "`qty`, `unit`). The step lines are of one traveler.",
            ),
        ],
        shift: Annotated[str | None, Field(min_length=1, max_length=MAX_SHORT)] = None,
        place: Annotated[str | None, Field(min_length=1, max_length=MAX_TEXT)] = None,
        location_ref: Annotated[str | None, Field(min_length=1, max_length=MAX_ID)] = None,
        summary: AgentSummary = None,
        intent: IntentParam = None,
    ) -> ProposalResult:
        """Propose an offer of work to a person or a crew.

        Nothing is offered now. A person who may offer work accepts it in the review queue and is
        then the one who offered it.

        The keys of the steps must fit in 300 characters together; propose less at once.
        """
        with guarded(ctx, "propose_assignment_offer", resource_name("assignment", project)):
            return propose_assignment_offer_impl(
                ctx,
                project=project,
                assignee=assignee,
                window_start=window_start,
                window_end=window_end,
                lines=lines,
                shift=shift,
                place=place,
                location_ref=location_ref,
                summary=summary,
                intent=intent,
            )


def register_assign_tools(server: MCPServer, ctx: McpContext) -> None:
    """Add the two assignment read tools and the proposing tool to ``server``."""
    _register_proposals(server, ctx)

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
