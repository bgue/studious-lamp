"""Agent tools of the Models module (P2-MOD2 S5, P2-MOD3 T6): three read-only tools and a proposal.

``get_locations`` answers where a record sits, ``list_models`` and ``get_model`` read the Models
rows. Each tool is the same function the routes call (``locations.locations_for``,
``views.list_models``, ``views.get_model``), so an agent, a route and the CLI see the same rows and
the same texts. The actions in ``MODELS_MCP_ACTIONS`` are in ``tl_mcp.identity.MCP_ACTIONS``
(owner principle 2026-12-11: an agent reads as a person holding the same word does).

Every tool first asks the module word ``models.view`` on the project for the server's actor
(``require_word``, as the routes do and ``certified_tools`` does for ``schedule.view``) and reads
nothing before it answers. ``guarded`` sets the viewer from the actor (an agent reads as the lowest
clearance): a hidden model, a hidden record and a hidden hit answer as ones that never existed. No
hit opens in the viewer pane over MCP (no pane link is passed). No tool writes; the proposing tool
``propose_create_from_fragment`` files a pending proposal only.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Annotated, Any, Final, Literal

from mcp.server.mcpserver import MCPServer
from pydantic import Field
from tl_core import confidentiality
from tl_core.auth.module_roles import holder_for_actor, normalise_word, require_word
from tl_core.intent import Intent
from tl_core.locators.contract import Kind
from tl_core.services import proposals
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.queries import get_record
from tl_core.uow import UnitOfWork
from tl_mcp.context import McpContext
from tl_mcp.errors import MAX_PART, guarded, resource_name
from tl_mcp.intent_param import IntentParam
from tl_mcp.schedule_read_tools import READ_ONLY, Project
from tl_mcp.write_tools import (  # pyright: ignore[reportPrivateUsage]
    PROPOSES,
    ProposalResult,
    Summary,
    _result,
)

from tl_mod_models import MODULE, views
from tl_mod_models.create_from_fragment import CreateFromFragment, ViewpointInput
from tl_mod_models.locations import LocationsAnswer, locations_for
from tl_mod_models.names import VIEW
from tl_mod_models.resolve import REFUSAL_TEXT, resolve_fragment
from tl_mod_models.routes import ModelBody, ModelDetail, RevisionBody, ScopeBody
from tl_mod_models.service import MAX_FRAGMENT

#: The ``mcp.<tool>`` actions the three tools ask the authorizer about. ``identity.py`` ORs them
#: into ``MCP_ACTIONS``; a tool not listed there is refused.
MODELS_MCP_ACTIONS: Final[frozenset[str]] = frozenset(
    {"mcp.get_locations", "mcp.list_models", "mcp.get_model", "mcp.propose_create_from_fragment"}
)

VIEW_WORD: Final = VIEW
LIST_LIMIT: Final = 50
LOCATIONS_DEFAULT: Final = 20
CURSOR_MAX: Final = 4096
NO_MODEL: Final = "no such model"
NO_RECORD: Final = "no record with that key"

RecordKey = Annotated[
    str,
    Field(min_length=1, max_length=MAX_PART, description="The record's key, for example `RFI-12`."),
]
ModelId = Annotated[str, Field(min_length=1, max_length=MAX_PART, description="The model's id.")]
Kinds = Annotated[
    list[Literal["drawing", "model"]] | None,
    Field(max_length=2, description="Only these kinds of place; empty or omitted is both."),
]
TargetCommand = Literal["RaiseRequisition", "RaisePunchItem", "RaiseTechnical", "PlanInspection"]
Fragment = Annotated[
    str,
    Field(min_length=1, max_length=MAX_FRAGMENT, description="The place: a `tlf:1` fragment."),
]
Limit = Annotated[int, Field(ge=1, le=50, description="The most hits to return (1 to 50).")]
Cursor = Annotated[
    str | None,
    Field(max_length=CURSOR_MAX, description="`next_cursor` of the previous page."),
]


def _scope(project: str) -> str:
    return f"project:{project}"


def _require_view(ctx: McpContext, uow: UnitOfWork, project: str) -> None:
    """The module word ``models.view`` on the project for the server's actor, before any read.

    The same question the routes ask (``require_word``): an agent holds what its account's grants
    and roles give. A refusal is a ``ForbiddenError`` with one text per project, whatever the tool,
    and nothing is read.
    """
    require_word(
        uow.conn(),
        holder_for_actor(uow.conn(), ctx.actor),
        scope=_scope(project),
        module=MODULE,
        word=normalise_word(VIEW_WORD),
        what=VIEW_WORD,
    )


def _model_body(row: views.ModelRow) -> ModelBody:
    return ModelBody(**asdict(row), notice=row.notice)


def get_locations_impl(
    ctx: McpContext,
    *,
    project: str,
    record_key: str,
    kinds: list[Kind] | None,
    limit: int,
    cursor: str | None,
) -> LocationsAnswer:
    """Where the record sits, as the viewer of ``guarded`` reads it; no person, so no pane link."""
    with ctx.factory(True) as uow:
        _require_view(ctx, uow, project)
        found = get_record(uow, _scope(project), record_key)  # a hidden key is an unknown one
        if found is None:
            raise RecordNotFoundError(NO_RECORD)
        return locations_for(
            uow,
            confidentiality.current_viewer(),
            None,
            str(found["id"]),
            kinds or (),
            limit,
            cursor,
        )


def list_models_impl(
    ctx: McpContext,
    *,
    project: str,
    status: Literal["active", "retired"] | None,
    storage: Literal["stored", "external"] | None,
    after: str | None,
) -> list[ModelBody]:
    """A page of the project's models the viewer may read, oldest first."""
    with ctx.factory(True) as uow:
        _require_view(ctx, uow, project)
        rows = views.list_models(
            uow.conn(),
            _scope(project),
            viewer=confidentiality.current_viewer(),
            status=status,
            storage=storage,
            limit=LIST_LIMIT,
            after=after,
        )
    return [_model_body(row) for row in rows]


def get_model_impl(ctx: McpContext, *, project: str, model_id: str) -> ModelDetail:
    """One model with its revisions and scopes; a hidden model is an unknown one."""
    scope = _scope(project)
    viewer = confidentiality.current_viewer()
    with ctx.factory(True) as uow:
        _require_view(ctx, uow, project)
        conn = uow.conn()
        row = views.get_model(conn, scope, model_id, viewer=viewer)
        if row is None:
            raise RecordNotFoundError(NO_MODEL)
        revisions = views.revisions_of(conn, scope, model_id, viewer=viewer)
        scopes = views.list_scopes(conn, scope, model_id=model_id, viewer=viewer)
    return ModelDetail(
        model=_model_body(row),
        revisions=[RevisionBody(**asdict(rev), notice=rev.notice) for rev in revisions],
        scopes=[ScopeBody(**asdict(sc), notice=sc.notice) for sc in scopes],
    )


def propose_create_from_fragment_impl(
    ctx: McpContext,
    *,
    project: str,
    target_command: str,
    target_args: dict[str, Any],
    fragment: str,
    viewpoint: ViewpointInput | None,
    intent: Intent | None,
    summary: str | None,
) -> ProposalResult:
    """File a proposal to create a record at a place; nothing is written until a person accepts.

    The fragment is resolved once here, as the agent reads it, so a hidden or missing model gives
    the one refusal text and no proposal. The target's own checks and the resolve run again when a
    person accepts (the command runs as that person).
    """
    with ctx.factory(True) as uow:
        _require_view(ctx, uow, project)
        resolved = resolve_fragment(
            uow, _scope(project), fragment, viewer=confidentiality.current_viewer()
        )
        if resolved is None:
            raise ValueError(REFUSAL_TEXT)
    # ``model_validate`` runs the command's own checks: a target outside the four, a reserved
    # name in ``target_args`` or an over-cap viewpoint is a ``ValueError`` with the fixed text.
    command = CreateFromFragment.model_validate(
        {
            "actor": ctx.actor,
            "source": proposals.source_for(ctx.actor),
            "scope": _scope(project),
            "intent": intent,
            "target_command": target_command,
            "target_args": target_args,
            "fragment": fragment,
            "viewpoint": viewpoint,
        }
    )
    view = proposals.submit(
        ctx.factory,
        tool="propose_create_from_fragment",
        agent=ctx.actor,
        command=command,
        summary=summary or f"Create {target_command} at {resolved.label}",
    )
    return _result(view)


def register_models_tools(server: MCPServer, ctx: McpContext) -> None:
    """Add the three read-only Models tools and the one proposing tool."""

    @server.tool(annotations=READ_ONLY)
    def get_locations(
        project: Project,
        record_key: RecordKey,
        kinds: Kinds = None,
        limit: Limit = LOCATIONS_DEFAULT,
        cursor: Cursor = None,
    ) -> LocationsAnswer:
        """Get where a record sits: the drawing regions and model places it refers to.

        Each hit has a fragment, a label, the external notice when the model is outside the
        platform, and how it opens. There is no count: use `next_cursor` for the next page. A
        record that does not exist, that you may not read or that is in another project gives the
        same error; a place you may not read is not listed.
        """
        with guarded(
            ctx,
            "get_locations",
            resource_name("locations", project, record_key),
            parts=(("project", project), ("record_key", record_key)),
        ):
            return get_locations_impl(
                ctx,
                project=project,
                record_key=record_key,
                kinds=kinds,
                limit=limit,
                cursor=cursor,
            )

    @server.tool(annotations=READ_ONLY)
    def list_models(
        project: Project,
        status: Annotated[
            Literal["active", "retired"] | None, Field(description="Only models in this state.")
        ] = None,
        storage: Annotated[
            Literal["stored", "external"] | None,
            Field(description="Only models that live here: `stored` or `external`."),
        ] = None,
        after: Annotated[
            str | None,
            Field(max_length=64, description="The id of the last row of the previous page."),
        ] = None,
    ) -> list[ModelBody]:
        """List a project's models, oldest first, 50 to a page. Use `after` for the next page.

        A model you may not read is left out. An external model carries the notice that the
        platform does not enforce access to it.
        """
        with guarded(ctx, "list_models", resource_name("models", project)):
            return list_models_impl(
                ctx, project=project, status=status, storage=storage, after=after
            )

    @server.tool(annotations=READ_ONLY)
    def get_model(project: Project, model_id: ModelId) -> ModelDetail:
        """Get one model with its revisions (external addresses) and its scopes.

        A model that does not exist, that you may not read or that is in another project gives the
        same error.
        """
        with guarded(
            ctx,
            "get_model",
            resource_name("models", project, model_id),
            parts=(("project", project), ("model_id", model_id)),
        ):
            return get_model_impl(ctx, project=project, model_id=model_id)

    @server.tool(annotations=PROPOSES)
    def propose_create_from_fragment(
        project: Project,
        target_command: TargetCommand,
        target_args: Annotated[
            dict[str, Any],
            Field(description="The fields of the target command, as its own tool takes them."),
        ],
        fragment: Fragment,
        viewpoint: ViewpointInput | None = None,
        intent: IntentParam = None,
        summary: Summary = None,
    ) -> ProposalResult:
        """Propose creating a record at a place in a model (a requisition, punch item, technical
        query or inspection plan, with a viewpoint saved for the place).

        Nothing is written now. A person who may annotate models and the target's own word accepts
        it in the review queue, and that person becomes the actor of the new record. No photo or
        snapshot is attached: agents attach none in v1. A place you may not read or that does not
        exist gives one error and no proposal.
        """
        with guarded(ctx, "propose_create_from_fragment", resource_name("models", project)):
            return propose_create_from_fragment_impl(
                ctx,
                project=project,
                target_command=target_command,
                target_args=target_args,
                fragment=fragment,
                viewpoint=viewpoint,
                intent=intent,
                summary=summary,
            )
