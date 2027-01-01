"""Traveler reads and proposals (P2-RT2A S7a, S7b; ADR-0070 decision 7).

``list_travelers`` and ``get_traveler`` read. ``propose_traveler``, ``propose_step_record`` and
``propose_traveler_location`` file a pending proposal (``proposals.submit``): the handler runs as
the agent in a unit that is rolled back, and nothing changes until a person with the command's word
accepts it in the review queue, which makes them the one who did it (``recorded_by``). The tools
take record keys, resolved as the agent reads them. An unknown, hidden, other-project or
null-character key, the traveler of a quality issue, and a subject whose traveler only its own
command makes, of a type closed to agents, or with a live traveler the agent may not read, all
answer ``MSG_NO_KEY``. No argument may be shaped like a record id (``refuse_ids``). No tool
confirms, refuses, holds, waives, adds, voids or reconfigures.

The order is: the view word ``route.view`` of the actor on the project, then the view of
``tl_mod_route.views`` as ``confidentiality.current_viewer()``, the viewer ``guarded`` sets (the
lowest clearance for an agent), so a hidden traveler answers as a missing one. A null character is
in no key (Postgres refuses it as a parameter).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Annotated, Final

from mcp.server.mcpserver import MCPServer
from pydantic import Field, TypeAdapter
from sqlalchemy import Connection
from tl_core import confidentiality
from tl_core.auth.module_roles import holder_for_actor, normalise_word, require_word
from tl_core.intent import Intent
from tl_core.ledger import iso_utc
from tl_core.services import agent_scope, proposals
from tl_core.services.commands import Command
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.queries import get_record
from tl_core.uow import UnitOfWork
from tl_core.util import utcnow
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

from tl_mod_route import MODULE
from tl_mod_route import views as route_views
from tl_mod_route.commands import (
    MAX_ID,
    MAX_INPUT_TEXT,
    MAX_INPUTS,
    MAX_KEY,
    MAX_LOCATION,
    MAX_PACKAGE,
    CreateTraveler,
    RecordStep,
    SetTravelerLocation,
)
from tl_mod_route.errors import (
    MSG_ID_VALUE,
    MSG_NO_STEP,
    MSG_UNKNOWN,
    OWNED_TRAVELER,
    RouteRuleError,
)
from tl_mod_route.subjects import subjects

#: ``identity.py`` ORs these into ``MCP_ACTIONS``; a tool not listed there is refused.
ROUTE_MCP_ACTIONS: frozenset[str] = frozenset(
    {
        "mcp.list_travelers",
        "mcp.get_traveler",
        "mcp.propose_traveler",
        "mcp.propose_step_record",
        "mcp.propose_traveler_location",
    }
)

#: The one answer for a key a proposing tool cannot resolve.
MSG_NO_KEY: Final = "no record with that key"

_TIME: Final = TypeAdapter(datetime)
MAX_QUANTITY: Final = 16  # twelve digits, a point and three more
InputValue = Annotated[str, Field(max_length=MAX_INPUT_TEXT)] | int | bool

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


def refuse_ids(*values: object) -> None:
    """Refuse a value shaped like a record id, before anything is looked up. A stored command that
    carries the id of a hidden record is not readable, one with a never-made id is: the filing
    would tell them apart."""
    found: set[str] = set()
    proposals._carried_ids(list(values), found)  # pyright: ignore[reportPrivateUsage]
    if found:
        raise RouteRuleError(MSG_ID_VALUE)


def _traveler_of(uow: UnitOfWork, actor: str, scope: str, key: str) -> route_views.TravelerDetail:
    """The traveler ``actor`` reads under ``key``; ``MSG_NO_KEY`` otherwise."""
    found = None
    if "\0" not in key:
        found = route_views.traveler_detail_for(
            uow.conn(), scope, key, actor, viewer=confidentiality.current_viewer()
        )
    if found is None:
        raise RecordNotFoundError(MSG_NO_KEY)
    return found


def traveler_id_of(uow: UnitOfWork, actor: str, scope: str, key: str) -> str:
    """The id of the traveler ``actor`` reads under ``key``; ``MSG_NO_KEY`` otherwise."""
    return _traveler_of(uow, actor, scope, key).row.id


def proposing_scope(project: str) -> str:
    """The scope of a proposal; a project id with a null character names none."""
    if "\0" in project:
        raise RecordNotFoundError(MSG_NO_KEY)
    return f"project:{project}"


def _subject_id_of(uow: UnitOfWork, scope: str, key: str) -> str:
    """The id of a record ``key`` names that may take a traveler of its own command."""
    found = None if "\0" in key else get_record(uow, scope, key)
    kind = None if found is None else str(found["type"])
    if (
        found is None
        or kind not in subjects()
        or kind in OWNED_TRAVELER
        or kind in agent_scope.closed_record_types()
    ):
        raise RecordNotFoundError(MSG_NO_KEY)
    return str(found["id"])


def _submit(
    ctx: McpContext,
    tool: str,
    command: Command,
    summary: str | None,
    line: Sequence[str | proposals.Free],
) -> ProposalResult:
    view = proposals.submit(
        ctx.factory,
        tool=tool,
        agent=ctx.actor,
        command=command,
        summary=proposals.program_summary(line, summary),
    )
    return _result(view)


def _traveler_line(subject_key: str, command: CreateTraveler) -> list[str | proposals.Free]:
    line: list[str | proposals.Free] = [
        f"Create traveler for {proposals.named(subject_key)}: "
        f"{proposals.named(command.route_id)} v{command.route_version} "
        f"of {proposals.named(command.route_package)}"
    ]
    for number, (name, value) in enumerate(sorted(command.inputs.items())):
        lead = ", inputs " if number == 0 else ", "
        line += [f"{lead}{proposals.named(name)}=", proposals.quoted(value)]
    if command.location_ref is not None:
        line += [", place ", proposals.quoted(command.location_ref)]
    if command.activity_ref is not None:
        line += [", activity ", proposals.quoted(command.activity_ref)]
    return line


def propose_traveler_impl(
    ctx: McpContext,
    *,
    project: str,
    subject_key: str,
    route_package: str,
    route_id: str,
    route_version: int,
    inputs: dict[str, str | int | bool] | None,
    activity_ref: str | None,
    location_ref: str | None,
    summary: str | None,
    intent: Intent | None = None,
) -> ProposalResult:
    refuse_ids(subject_key, route_package, route_id, inputs, activity_ref, location_ref, summary)
    scope = proposing_scope(project)
    with ctx.factory(True) as uow:
        _require_view(uow.conn(), ctx.actor, scope)
        subject_id = _subject_id_of(uow, scope, subject_key)
    # a null character is in no package or route name; Postgres refuses it as a parameter
    command = CreateTraveler(
        actor=ctx.actor,
        source=proposals.source_for(ctx.actor),
        scope=scope,
        subject_id=subject_id,
        route_package=route_package.replace("\0", "?"),
        route_id=route_id.replace("\0", "?"),
        route_version=route_version,
        inputs=inputs or {},
        activity_ref=activity_ref,
        location_ref=location_ref,
        intent=intent,
    )
    line = _traveler_line(subject_key, command)
    try:
        return _submit(ctx, "propose_traveler", command, summary, line)
    except RecordNotFoundError as exc:
        # the subject's live traveler is one the agent may not read: no text of its own
        if str(exc) != MSG_UNKNOWN:
            raise
        raise RecordNotFoundError(MSG_NO_KEY) from None


def propose_step_record_impl(
    ctx: McpContext,
    *,
    project: str,
    traveler_key: str,
    step_key: str,
    quantity: str | None,
    done_at: str | None,
    summary: str | None,
    intent: Intent | None = None,
) -> ProposalResult:
    refuse_ids(traveler_key, step_key, quantity, done_at, summary)
    scope = proposing_scope(project)
    with ctx.factory(True) as uow:
        _require_view(uow.conn(), ctx.actor, scope)
        traveler = _traveler_of(uow, ctx.actor, scope, traveler_key)
    if "\0" in step_key:
        raise RecordNotFoundError(MSG_NO_STEP)
    # what the agent saw; an unknown step has none and the handler says so
    step = next((s for s in traveler.steps if s.step_key == step_key), None)
    command = RecordStep(
        actor=ctx.actor,
        source=proposals.source_for(ctx.actor),
        scope=scope,
        traveler_id=traveler.row.id,
        step_key=step_key,
        quantity=quantity,
        # stored, so the late window counts from the time it was said, not from the accept
        done_at=utcnow() if done_at is None else _TIME.validate_python(done_at),
        attempt=None if step is None else step.attempt,
        route_hash=traveler.route_hash,
        intent=intent,
    )
    assert command.done_at is not None
    try:
        when = iso_utc(command.done_at)
    except OverflowError:  # a year with no UTC form; the handler refuses it as too old or too new
        when = "at the time given"
    default = (
        f"Record step {proposals.named(step_key)} of {proposals.named(traveler_key)}, done {when}"
    )
    if quantity is not None:
        # the unit of now: the agent may have read the step under another route
        unit = None if step is None else step.unit
        default += f", quantity {quantity}" + (f" {unit}" if unit else "")
    default += f", by {proposals.named(traveler.row.route_id)} v{traveler.row.route_version}"
    return _submit(ctx, "propose_step_record", command, summary, [default])


def propose_traveler_location_impl(
    ctx: McpContext,
    *,
    project: str,
    traveler_key: str,
    location_ref: str,
    summary: str | None,
    intent: Intent | None = None,
) -> ProposalResult:
    refuse_ids(traveler_key, location_ref, summary)
    scope = proposing_scope(project)
    with ctx.factory(True) as uow:
        _require_view(uow.conn(), ctx.actor, scope)
        traveler_id = traveler_id_of(uow, ctx.actor, scope, traveler_key)
    command = SetTravelerLocation(
        actor=ctx.actor,
        source=proposals.source_for(ctx.actor),
        scope=scope,
        traveler_id=traveler_id,
        location_ref=location_ref,
        intent=intent,
    )
    line = [
        f"Set the location of {proposals.named(traveler_key)} to ",
        proposals.quoted(command.location_ref),
    ]
    return _submit(ctx, "propose_traveler_location", command, summary, line)


TravelerKey = Annotated[
    str, Field(min_length=1, max_length=MAX_PART, description="The traveler's key.")
]


def _register_proposals(server: MCPServer, ctx: McpContext) -> None:
    @server.tool(annotations=PROPOSES)
    def propose_traveler(
        project: Project,
        subject_key: Annotated[
            str,
            Field(
                min_length=1,
                max_length=MAX_PART,
                description="The key of the record the traveler follows, for example a scope item.",
            ),
        ],
        route_package: Annotated[
            str,
            Field(
                min_length=1,
                max_length=MAX_PACKAGE,
                description="The name of the route package, without a version.",
            ),
        ],
        route_id: Annotated[str, Field(min_length=1, max_length=MAX_KEY)],
        route_version: Annotated[int, Field(ge=1)],
        inputs: Annotated[
            dict[str, InputValue] | None,
            Field(max_length=MAX_INPUTS, description="Extra values the route's steps read."),
        ] = None,
        activity_ref: Annotated[str | None, Field(min_length=1, max_length=MAX_ID)] = None,
        location_ref: Annotated[str | None, Field(min_length=1, max_length=MAX_ID)] = None,
        summary: AgentSummary = None,
        intent: IntentParam = None,
    ) -> ProposalResult:
        """Propose a new traveler for a record from a published route.

        Nothing is made now. A person who may create travelers accepts it in the review queue.

        The input names must fit in 300 characters together; propose less at once.
        """
        with guarded(ctx, "propose_traveler", resource_name("traveler", project)):
            return propose_traveler_impl(
                ctx,
                project=project,
                subject_key=subject_key,
                route_package=route_package,
                route_id=route_id,
                route_version=route_version,
                inputs=inputs,
                activity_ref=activity_ref,
                location_ref=location_ref,
                summary=summary,
                intent=intent,
            )

    @server.tool(annotations=PROPOSES)
    def propose_step_record(
        project: Project,
        traveler_key: TravelerKey,
        step_key: Annotated[str, Field(min_length=1, max_length=MAX_KEY)],
        quantity: Annotated[
            str | None,
            Field(max_length=MAX_QUANTITY, description="A decimal, for example `12.5`."),
        ] = None,
        done_at: Annotated[
            str | None,
            Field(
                max_length=40,
                description="When the step was done: ISO 8601 with a time zone. Left out, it is "
                "the time of this proposal.",
            ),
        ] = None,
        summary: AgentSummary = None,
        intent: IntentParam = None,
    ) -> ProposalResult:
        """Propose the record that one step of a traveler was done.

        Nothing is recorded now. A person who may record steps accepts it in the review queue and is
        then the recorder, so they may not confirm it. No file or form can be cited: a step that
        needs one is refused.
        """
        with guarded(ctx, "propose_step_record", resource_name("traveler", project, traveler_key)):
            return propose_step_record_impl(
                ctx,
                project=project,
                traveler_key=traveler_key,
                step_key=step_key,
                quantity=quantity,
                done_at=done_at,
                summary=summary,
                intent=intent,
            )

    @server.tool(annotations=PROPOSES)
    def propose_traveler_location(
        project: Project,
        traveler_key: TravelerKey,
        location_ref: Annotated[str, Field(min_length=1, max_length=MAX_LOCATION)],
        summary: AgentSummary = None,
        intent: IntentParam = None,
    ) -> ProposalResult:
        """Propose where the thing a traveler follows is now.

        Nothing changes now. A person who may record steps accepts it in the review queue.
        """
        with guarded(
            ctx, "propose_traveler_location", resource_name("traveler", project, traveler_key)
        ):
            return propose_traveler_location_impl(
                ctx,
                project=project,
                traveler_key=traveler_key,
                location_ref=location_ref,
                summary=summary,
                intent=intent,
            )


def register_route_tools(server: MCPServer, ctx: McpContext) -> None:
    """Add the two traveler read tools and the three proposing tools to ``server``."""
    _register_proposals(server, ctx)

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
