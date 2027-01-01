"""The write tools: five that propose a change and one that posts to the feed (brief 11.3, 21.3).

``create_record``, ``update_psets``, ``link_records`` and ``transition_workflow`` never change a
record, and ``propose_setting_change`` never changes a setting (P0-I8 D3). Each builds the same
command the API would run, has it checked by the handler's own rules
(``tl_core.services.proposals.submit``) and returns the pending proposal; a person accepts it
(``tl proposal accept``, ``POST /proposals/{id}/accept``). Everything done on the agent's behalf
carries ``source`` ``mcp:<id>``. ``post_feed`` writes directly: a post is a message, not a record,
and the feed labels it with the agent's actor (``agent:<id>``).

Every tool runs inside ``guarded`` (identifier parts checked, authorise hook, errors mapped) and
every string and container input is bounded. ``server.py`` calls :func:`register_write_tools`.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Annotated, Any, Literal, cast

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field
from tl_core.feed.types import Importance
from tl_core.intent import Intent
from tl_core.links.vocabulary import default_relation
from tl_core.proposals.types import PROPOSABLE_TOOLS, ProposalView, ToolMode
from tl_core.services import proposals, queries
from tl_core.services.commands import CreateRecord
from tl_core.services.feed import MAX_BODY_LENGTH, PostToFeed, handle_post
from tl_core.services.links import AddLink
from tl_core.services.psets import SetPsetValues
from tl_core.services.settings import ChangeSetting
from tl_core.services.workflow import TransitionWorkflow
from tl_core.settings.layers import parse_layer

from tl_mcp.context import McpContext
from tl_mcp.errors import MAX_PART, guarded, resource_name
from tl_mcp.intent_param import IntentParam
from tl_mcp.tools import resolve_record_id

MAX_TITLE = 500
MAX_DESCRIPTION = 10_000
MAX_NOTE = 1_000
MAX_JSON_CHARS = 64_000  # psets, values: the JSON text of the whole object
MAX_NUMBERING_ITEMS = 20

PROPOSES = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False
)
POSTS = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False
)

Scope = Annotated[
    str,
    Field(min_length=1, max_length=MAX_PART, description="`company` or `project:<id>`."),
]
RecordRef = Annotated[
    str,
    Field(
        min_length=1,
        max_length=MAX_PART,
        description="A record id (ULID), or a record key such as `P123-NCR-0042`.",
    ),
]
ScopeForKey = Annotated[
    str | None,
    Field(max_length=MAX_PART, description="The scope of the key. Required when giving a key."),
]
AgentSummary = Annotated[
    str | None,
    Field(
        max_length=proposals.MAX_SUMMARY,
        description="Your note to the person who reviews the proposal (optional). The program's "
        "own line, which says what the proposal changes, always comes first; yours follows it.",
    ),
]
#: The parameter of a tool whose ``summary`` replaces the program's line (the models viewer tool).
Summary = Annotated[
    str | None,
    Field(
        max_length=proposals.MAX_SUMMARY,
        description="One line for the person who reviews the proposal (default: derived).",
    ),
]
ExpectedVersion = Annotated[
    int | None,
    Field(
        ge=1,
        le=2**31,
        description="The record version you based this on (`version` of get_record). Default: "
        "the version now. If the record changes before a person accepts, the proposal fails.",
    ),
]
IdempotencyKey = Annotated[
    str | None,
    Field(
        description="Optional. Retrying with the same key (same arguments) returns the first "
        "proposal instead of filing another.",
    ),
]


class ProposalResult(BaseModel):
    """What a proposing tool returns: the pending proposal and what happens next."""

    proposal: ProposalView
    message: str


class PostResult(BaseModel):
    """What ``post_feed`` returns."""

    post_id: str
    scope: str
    author: str
    suggested_links: int  # record tags in the post that became suggested `references` links


def check_json(name: str, value: Any) -> None:
    """Raise ``ValueError`` when ``value`` is not JSON or its text exceeds ``MAX_JSON_CHARS``."""
    try:
        size = len(json.dumps(value, ensure_ascii=False))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be JSON data") from exc
    if size > MAX_JSON_CHARS:
        raise ValueError(f"{name} is longer than {MAX_JSON_CHARS} characters as JSON")


def _result(view: ProposalView) -> ProposalResult:
    return ProposalResult(
        proposal=view,
        message=(
            f"Proposal {view.proposal_id} is pending review. Nothing has changed yet: a person "
            "accepts or rejects it in the review queue."
        ),
    )


def _envelope(ctx: McpContext, record: str, scope: str | None) -> dict[str, Any]:
    """The record's envelope (read once, in its own read-only unit of work)."""
    with ctx.factory(True) as uow:
        found = queries.get_record_by_id(uow, resolve_record_id(uow, record, scope))
    assert found is not None
    return found


def _create_line(command: CreateRecord) -> list[str | proposals.Free]:
    line: list[str | proposals.Free] = [
        "Create ",
        proposals.named(command.record_type),
        " ",
        proposals.quoted(command.title),
        " in ",
        proposals.named(command.scope),
    ]
    line += proposals.details(("key", command.key), say=proposals.named)
    line += proposals.details(("description", command.description))
    for pset, values in sorted(command.psets.items()):
        if not isinstance(values, dict):
            line += [", ", proposals.named(pset), "=", proposals.quoted(values)]
            continue
        for name, value in sorted(cast("dict[str, Any]", values).items()):
            line += [", ", proposals.named(pset), ".", proposals.named(name), "="]
            line.append(proposals.quoted(value))
    for name, value in sorted(command.numbering.items()):
        line += [", numbering ", proposals.named(name), "=", proposals.quoted(value)]
    return line


def create_record_impl(
    ctx: McpContext,
    *,
    scope: str,
    title: str,
    record_type: str,
    description: str | None,
    key: str | None,
    psets: dict[str, Any] | None,
    numbering: dict[str, str] | None,
    summary: str | None,
    intent: Intent | None = None,
    idempotency_key: str | None = None,
) -> ProposalResult:
    check_json("psets", psets or {})
    command = CreateRecord(
        actor=ctx.actor,
        source=proposals.source_for(ctx.actor),
        scope=scope,
        record_type=record_type,
        title=title,
        description=description,
        key=key,
        psets=psets or {},
        numbering=numbering or {},
        intent=intent,
        idempotency_key=idempotency_key,
    )
    view = proposals.submit(
        ctx.factory,
        tool="create_record",
        agent=ctx.actor,
        command=command,
        summary=proposals.program_summary(_create_line(command), summary),
    )
    return _result(view)


def update_psets_impl(
    ctx: McpContext,
    *,
    record: str,
    scope: str | None,
    pset: str,
    layer: Literal["standard", "custom", "project"],
    values: dict[str, Any],
    expected_version: int | None,
    summary: str | None,
    intent: Intent | None = None,
    idempotency_key: str | None = None,
) -> ProposalResult:
    check_json("values", values)
    found = _envelope(ctx, record, scope)
    command = SetPsetValues(
        actor=ctx.actor,
        source=proposals.source_for(ctx.actor),
        scope=found["scope"],
        stream_id=found["id"],
        expected_version=expected_version if expected_version is not None else found["version"],
        pset=pset,
        layer=layer,
        values=values,
        intent=intent,
        idempotency_key=idempotency_key,
    )
    label = proposals.named(str(found["key"] or found["id"]))
    line: list[str | proposals.Free] = [
        "Set ",
        proposals.named(pset),
        f" ({layer}) on {label}",
    ]
    for number, (name, value) in enumerate(sorted(values.items())):
        line += [", " if number else ": ", proposals.named(name), "=", proposals.quoted(value)]
    view = proposals.submit(
        ctx.factory,
        tool="update_psets",
        agent=ctx.actor,
        command=command,
        summary=proposals.program_summary(line, summary),
    )
    return _result(view)


def link_records_impl(
    ctx: McpContext,
    *,
    from_record: str,
    to_record: str,
    scope: str | None,
    relation: str | None,
    note: str | None,
    summary: str | None,
    intent: Intent | None = None,
    idempotency_key: str | None = None,
) -> ProposalResult:
    with ctx.factory(True) as uow:
        from_id = resolve_record_id(uow, from_record, scope)
        to_id = resolve_record_id(uow, to_record, scope)
        source_record = queries.get_record_by_id(uow, from_id)
        target_record = queries.get_record_by_id(uow, to_id)
    assert source_record is not None and target_record is not None
    command = AddLink(
        actor=ctx.actor,
        source=proposals.source_for(ctx.actor),
        scope=source_record["scope"],
        from_id=from_id,
        to_id=to_id,
        relation=relation,
        note=note,
        intent=intent,
        idempotency_key=idempotency_key,
    )
    # the relation the handler takes when none is given
    taken = relation or default_relation(source_record["type"], target_record["type"])
    # the proposal is filed in the source's scope: a target elsewhere is said to be
    away = target_record["scope"] != source_record["scope"]
    line: list[str | proposals.Free] = [
        "Link ",
        proposals.named(str(source_record["key"] or from_id)),
        " to ",
        proposals.named(str(target_record["key"] or to_id)),
        f" in {proposals.named(str(target_record['scope']))}" if away else "",
        " (",
        proposals.named(taken),
        ")",
        *proposals.details(("note", note)),
    ]
    view = proposals.submit(
        ctx.factory,
        tool="link_records",
        agent=ctx.actor,
        command=command,
        summary=proposals.program_summary(line, summary),
    )
    return _result(view)


def transition_workflow_impl(
    ctx: McpContext,
    *,
    record: str,
    scope: str | None,
    transition: str,
    expected_version: int | None,
    reason: str | None,
    summary: str | None,
    intent: Intent | None = None,
    idempotency_key: str | None = None,
) -> ProposalResult:
    found = _envelope(ctx, record, scope)
    command = TransitionWorkflow(
        actor=ctx.actor,
        source=proposals.source_for(ctx.actor),
        scope=found["scope"],
        stream_id=found["id"],
        expected_version=expected_version if expected_version is not None else found["version"],
        transition=transition,
        reason=reason,
        intent=intent,
        idempotency_key=idempotency_key,
    )
    label = proposals.named(str(found["key"] or found["id"]))
    line: list[str | proposals.Free] = [
        "Run transition ",
        proposals.quoted(transition),
        f" on {label}",
        *proposals.details(("reason", reason)),
    ]
    view = proposals.submit(
        ctx.factory,
        tool="transition_workflow",
        agent=ctx.actor,
        command=command,
        summary=proposals.program_summary(line, summary),
    )
    return _result(view)


def propose_setting_change_impl(
    ctx: McpContext,
    *,
    key: str,
    layer: str,
    value: Any,
    reset: bool,
    reason: str | None,
    applies_at: str | None,
    summary: str | None,
    intent: Intent | None = None,
    idempotency_key: str | None = None,
) -> ProposalResult:
    check_json("value", value)
    ref = parse_layer(layer)
    when: datetime | None = None
    if applies_at is not None:
        try:
            when = datetime.fromisoformat(applies_at)
        except ValueError as exc:
            raise ValueError("applies_at must be an ISO 8601 time with a Z or an offset") from exc
    command = ChangeSetting(
        actor=ctx.actor,
        source=proposals.source_for(ctx.actor),
        scope=ref.scope,
        key=key,
        layer=ref.name,
        value=None if reset else value,
        reset=reset,
        reason=reason,
        applies_at=when,
        intent=intent,
        idempotency_key=idempotency_key,
    )
    line: list[str | proposals.Free] = [
        "Change setting ",
        proposals.named(key),
        " at ",
        proposals.named(ref.name),
    ]
    line += [": reset"] if reset else [": set to ", proposals.quoted(value)]
    if when is not None:
        line += [", from ", proposals.named(when.isoformat())]
    line += proposals.details(("reason", reason))
    view = proposals.submit(
        ctx.factory,
        tool="propose_setting_change",
        agent=ctx.actor,
        command=command,
        summary=proposals.program_summary(line, summary),
    )
    return _result(view)


def post_feed_impl(ctx: McpContext, *, scope: str, body: str, importance: Importance) -> PostResult:
    command = PostToFeed(
        actor=ctx.actor,
        source=proposals.source_for(ctx.actor),
        scope=scope,
        body=body,
        importance=importance,
    )
    with ctx.factory(False) as uow:
        result = handle_post(uow, command)
    return PostResult(
        post_id=result.stream_id,
        scope=scope,
        author=ctx.actor,
        suggested_links=sum(1 for e in result.events if e.event_type == "Link.Suggested"),
    )


def register_write_tools(server: MCPServer, ctx: McpContext, modes: dict[str, ToolMode]) -> None:
    """Add the six write tools to ``server``. ``modes`` is ``resolve_tool_modes()``'s answer."""
    # the modules' proposable tools are registered by their own tool modules (derivation_tools)
    assert set(PROPOSABLE_TOOLS) <= set(modes) and set(modes.values()) == {"propose"}

    @server.tool(annotations=PROPOSES)
    def create_record(
        scope: Scope,
        title: Annotated[str, Field(min_length=1, max_length=MAX_TITLE)],
        record_type: Annotated[
            str, Field(min_length=1, max_length=MAX_PART, description="Phase 0: `core.Record`.")
        ] = "core.Record",
        description: Annotated[str | None, Field(max_length=MAX_DESCRIPTION)] = None,
        key: Annotated[
            str | None,
            Field(max_length=MAX_PART, description="Leave empty to let numbering assign one."),
        ] = None,
        psets: Annotated[
            dict[str, Any] | None,
            Field(description="Initial property sets: `{pset: {property: value}}`."),
        ] = None,
        numbering: Annotated[
            dict[
                Annotated[str, Field(max_length=MAX_PART)],
                Annotated[str, Field(max_length=MAX_PART)],
            ]
            | None,
            Field(
                max_length=MAX_NUMBERING_ITEMS,
                description="Values for other numbering pattern fields, e.g. `{discipline: PIP}`.",
            ),
        ] = None,
        intent: IntentParam = None,
        summary: AgentSummary = None,
        idempotency_key: IdempotencyKey = None,
    ) -> ProposalResult:
        """Propose a new record. A person must accept the proposal before the record exists.

        The property and numbering names must fit in 300 characters together; propose less at once.

        The proposal is checked now with the rules that apply when it is accepted (duplicate key,
        unknown property set, scope), so an error here means it could not be applied.
        """
        with guarded(ctx, "create_record", resource_name("scope", scope)):
            return create_record_impl(
                ctx,
                scope=scope,
                title=title,
                record_type=record_type,
                description=description,
                key=key,
                psets=psets,
                numbering=numbering,
                summary=summary,
                intent=intent,
                idempotency_key=idempotency_key,
            )

    @server.tool(annotations=PROPOSES)
    def update_psets(
        record: RecordRef,
        pset: Annotated[
            str,
            Field(
                min_length=1, max_length=MAX_PART, description="Property set, e.g. `valve_data`."
            ),
        ],
        values: Annotated[
            dict[str, Any],
            Field(min_length=1, description="`{property: value}`; `null` clears a property."),
        ],
        scope: ScopeForKey = None,
        layer: Annotated[
            Literal["standard", "custom", "project"],
            Field(description="Which layer of the property set the values belong to."),
        ] = "standard",
        expected_version: ExpectedVersion = None,
        intent: IntentParam = None,
        summary: AgentSummary = None,
        idempotency_key: IdempotencyKey = None,
    ) -> ProposalResult:
        """Propose property values for a record. A person must accept before anything changes.

        The property names must fit in 300 characters together; propose less at once. A proposal
        is filed against the record as it is now: file the next part after the first is accepted.

        Pass `expected_version` (from get_record) to say what you based the values on; the proposal
        fails on acceptance if the record changed since.
        """
        with guarded(ctx, "update_psets", resource_name("record", record)):
            return update_psets_impl(
                ctx,
                record=record,
                scope=scope,
                pset=pset,
                layer=layer,
                values=values,
                expected_version=expected_version,
                summary=summary,
                intent=intent,
                idempotency_key=idempotency_key,
            )

    @server.tool(annotations=PROPOSES)
    def link_records(
        from_record: RecordRef,
        to_record: RecordRef,
        scope: ScopeForKey = None,
        relation: Annotated[
            str | None,
            Field(
                max_length=MAX_PART,
                description="Forward relation code (`requires`, `references`); default: by type.",
            ),
        ] = None,
        note: Annotated[str | None, Field(max_length=MAX_NOTE)] = None,
        intent: IntentParam = None,
        summary: AgentSummary = None,
        idempotency_key: IdempotencyKey = None,
    ) -> ProposalResult:
        """Propose a link between two records. A person must accept before the link exists."""
        with guarded(ctx, "link_records", resource_name("record", from_record)):
            return link_records_impl(
                ctx,
                from_record=from_record,
                to_record=to_record,
                scope=scope,
                relation=relation,
                note=note,
                summary=summary,
                intent=intent,
                idempotency_key=idempotency_key,
            )

    @server.tool(annotations=PROPOSES)
    def transition_workflow(
        record: RecordRef,
        transition: Annotated[str, Field(min_length=1, max_length=MAX_PART)],
        scope: ScopeForKey = None,
        expected_version: ExpectedVersion = None,
        reason: Annotated[str | None, Field(max_length=MAX_NOTE)] = None,
        intent: IntentParam = None,
        summary: AgentSummary = None,
        idempotency_key: IdempotencyKey = None,
    ) -> ProposalResult:
        """Propose a workflow transition. A person must accept before the record moves.

        Guards other than role checks are evaluated now; role guards are evaluated for the person
        who accepts, with the roles they hold.
        """
        with guarded(ctx, "transition_workflow", resource_name("record", record)):
            return transition_workflow_impl(
                ctx,
                record=record,
                scope=scope,
                transition=transition,
                expected_version=expected_version,
                reason=reason,
                summary=summary,
                intent=intent,
                idempotency_key=idempotency_key,
            )

    @server.tool(annotations=PROPOSES)
    def propose_setting_change(
        key: Annotated[
            str,
            Field(min_length=1, max_length=MAX_PART, description="e.g. `feed.reactions.enabled`."),
        ],
        layer: Annotated[
            str,
            Field(
                min_length=1,
                max_length=MAX_PART,
                description="`company`, `project:<id>` or `user:<id>` (user is for `ui.*` keys).",
            ),
        ],
        value: Annotated[
            Any,
            Field(description="The new value, as JSON of the setting's type. Ignored on reset."),
        ] = None,
        reset: Annotated[
            bool, Field(description="True: take the layer's own value away so it inherits.")
        ] = False,
        reason: Annotated[
            str | None,
            Field(max_length=MAX_NOTE, description="Required for `advanced` and `dangerous` keys."),
        ] = None,
        applies_at: Annotated[
            str | None,
            Field(
                max_length=64,
                description="ISO 8601 time (Z or offset) in the future: schedules the change.",
            ),
        ] = None,
        intent: IntentParam = None,
        summary: AgentSummary = None,
        idempotency_key: IdempotencyKey = None,
    ) -> ProposalResult:
        """Propose a settings change. A person must accept before the setting changes.

        The proposal is checked now with the rules that apply when it is accepted (the key exists,
        the layer allows it, the value fits, the company has not locked it, a reason for an
        advanced or dangerous key). For a dangerous key the person who accepts confirms the risk.
        """
        with guarded(ctx, "propose_setting_change", resource_name("setting", key)):
            return propose_setting_change_impl(
                ctx,
                key=key,
                layer=layer,
                value=value,
                reset=reset,
                reason=reason,
                applies_at=applies_at,
                summary=summary,
                intent=intent,
                idempotency_key=idempotency_key,
            )

    @server.tool(annotations=POSTS)
    def post_feed(
        scope: Scope,
        body: Annotated[
            str,
            Field(
                min_length=1,
                max_length=MAX_BODY_LENGTH,
                description="Text with `#tags` and `@mentions`; `#<record key>` suggests a link.",
            ),
        ],
        importance: Annotated[
            Importance, Field(description="`low`, `normal` or `high`.")
        ] = "normal",
    ) -> PostResult:
        """Post to a project's feed, labelled as you. This writes directly, no review.

        A post is a message, not a record: hashtags never change a record. A record tag only
        suggests a `references` link that a person accepts or declines.
        """
        with guarded(ctx, "post_feed", resource_name("scope", scope)):
            return post_feed_impl(ctx, scope=scope, body=body, importance=importance)
