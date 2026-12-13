"""``CreateFromFragment`` and ``AttachView``: one unit of work, all or nothing (P2-MOD3 S1).

ADR-0033 decision 3 and 6. The server parses and resolves the fragment again as the reader and
trusts nothing from the page. ``CreateFromFragment`` runs one target command of a closed list in
the caller's unit of work (``tl_core.services.nested.run_nested_command``: the target's own access
word is asked first inside it, as the same person, before any write), saves a ``models.Viewpoint``
(``service.record_viewpoint``) and writes the record's ``xref`` pset through ``SetPsetValues``, so
the ``xref`` guard runs. ``AttachView`` does the same without a target, on an existing record.

A refusal raises before the unit commits and the caller's block rolls back every earlier append.
Every refusal text is fixed and echoes nothing of the input; a hidden model and a missing one give
the one ``REFUSAL_TEXT``. The command models sit here, not in ``commands.py``, because the viewpoint
body type lives in ``service.py``, which ``commands.py`` would import in a circle.
"""

from __future__ import annotations

import json
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from sqlalchemy import text
from tl_core import confidentiality
from tl_core.auth.module_roles import holder_for_actor
from tl_core.locators.fragment import DrawingFragment, parse_fragment
from tl_core.modules import ProposableCommand, module_proposables
from tl_core.services.commands import Command, CommandResult
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.nested import run_nested_command
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid

from tl_mod_models.commands import MAX_ID
from tl_mod_models.errors import MSG_UNKNOWN_RECORD, ModelsRuleError
from tl_mod_models.names import MAX_TITLE
from tl_mod_models.resolve import REFUSAL_TEXT, Resolved, resolve_fragment
from tl_mod_models.service import (
    MAX_FRAGMENT,
    MAX_GUID,
    ViewpointBody,
    ViewpointDraft,
    record_viewpoint,
)
from tl_mod_models.snapshot_attach import attach_snapshot
from tl_mod_models.xref_guard import LOCATION_TEXT_MAX
from tl_mod_models.xref_locator import XREF_TYPES

#: The closed list of target commands (ADR-0033 decision 3). Each is also a ``module_proposables()``
#: row, the key ``run_nested_command`` looks a command up by.
TARGETS: Final = ("RaiseRequisition", "RaisePunchItem", "RaiseTechnical", "PlanInspection")

#: The names of ``target_args`` that are the server's, never the page's (F11: ``psets`` too, the
#: ``xref`` is written only here, through ``SetPsetValues``).
RESERVED_ARGS: Final = frozenset(
    {
        "actor",
        "actor_roles",
        "scope",
        "source",
        "intent",
        "psets",
        "correlation_id",
        "causation_id",
        "idempotency_key",
    }
)

#: The properties of the ``xref`` pset this module writes, in the order of the ADR table.
XREF_KEYS: Final = (
    "kind",
    "document_id",
    "revision_id",
    "scope_id",
    "viewpoint_id",
    "page",
    "fragment",
    "location_text",
)

MSG_TARGET: Final = "that command cannot be created from a place in a model"
MSG_TARGET_ARGS: Final = "the arguments for that command are not valid"
MSG_RESERVED_ARG: Final = "the arguments name a field that the server sets"
MSG_SNAPSHOT_NEEDS_VIEWPOINT: Final = "a snapshot needs a viewpoint"


class _Strict(Command):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class ViewpointInput(BaseModel):
    """The viewpoint of a place: the BCF fields and the viewer's id; the title defaults to the
    resolved label of the place."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    title: str | None = Field(default=None, min_length=1, max_length=MAX_TITLE)
    body: ViewpointBody
    guid: str | None = Field(default=None, min_length=1, max_length=MAX_GUID)


class CreateFromFragment(_Strict):
    """Run ``target_command`` with ``target_args`` for the place ``fragment`` names, save its
    viewpoint and write the new record's ``xref``: all or nothing.

    ``actor``, ``scope`` and ``source`` of the target are those of this command; ``target_args``
    never names them, nor ``intent``, ``psets`` or any reserved field. ``snapshot_upload_id`` is the
    id the web upload route answered for a snapshot; it needs a ``viewpoint``.
    """

    target_command: str = Field(min_length=1, max_length=MAX_ID)
    target_args: dict[str, Any] = Field(default_factory=dict)
    fragment: str = Field(min_length=1, max_length=MAX_FRAGMENT)
    viewpoint: ViewpointInput | None = None
    snapshot_upload_id: str | None = Field(default=None, min_length=1, max_length=MAX_ID)

    @field_validator("target_command")
    @classmethod
    def _target(cls, value: str) -> str:
        if value not in TARGETS:
            raise ValueError(MSG_TARGET)
        return value

    @field_validator("target_args")
    @classmethod
    def _args(cls, value: dict[str, Any]) -> dict[str, Any]:
        if not RESERVED_ARGS.isdisjoint(value):
            raise ValueError(MSG_RESERVED_ARG)
        return value

    @model_validator(mode="after")
    def _snapshot(self) -> CreateFromFragment:
        if self.snapshot_upload_id is not None and self.viewpoint is None:
            raise ValueError(MSG_SNAPSHOT_NEEDS_VIEWPOINT)
        return self


class AttachView(_Strict):
    """Put the place ``fragment`` names, and its viewpoint, on the record ``record_id`` (the record
    of the page shown): the ``xref`` of the record is replaced. One place per record in v1."""

    record_id: str = Field(min_length=1, max_length=MAX_ID)
    fragment: str = Field(min_length=1, max_length=MAX_FRAGMENT)
    viewpoint: ViewpointInput | None = None
    snapshot_upload_id: str | None = Field(default=None, min_length=1, max_length=MAX_ID)

    @model_validator(mode="after")
    def _snapshot(self) -> AttachView:
        if self.snapshot_upload_id is not None and self.viewpoint is None:
            raise ValueError(MSG_SNAPSHOT_NEEDS_VIEWPOINT)
        return self


_RECORD = text(
    "SELECT scope, type, voided, version, psets_json FROM cur_core_record WHERE id = :id"
)


def _target_row(name: str) -> ProposableCommand:
    row = next((p for p in module_proposables().values() if p.model.__name__ == name), None)
    if row is None or name not in TARGETS:
        raise ModelsRuleError(MSG_TARGET)
    return row


def _check_target_args(cmd: CreateFromFragment, row: ProposableCommand) -> None:
    """The arguments are the target's own command model with nothing else; reads nothing."""
    data = {**cmd.target_args, "actor": cmd.actor, "scope": cmd.scope, "source": cmd.source}
    try:
        row.model.model_validate(data)
    except ValidationError:
        raise ModelsRuleError(MSG_TARGET_ARGS) from None


def _resolve(uow: UnitOfWork, scope: str, fragment: str) -> Resolved:
    """The place as the current reader reads it; the one refusal for every other case."""
    found = resolve_fragment(uow, scope, fragment, viewer=confidentiality.current_viewer())
    if found is None:
        raise ModelsRuleError(REFUSAL_TEXT)
    return found


def _save_viewpoint(
    uow: UnitOfWork,
    ctx: Command,
    found: Resolved,
    viewpoint: ViewpointInput | None,
    snapshot_upload_id: str | None,
) -> CommandResult | None:
    """Step 4: the viewpoint of a model place. A drawing opens by its PDF page and takes none."""
    if viewpoint is None or found.kind == "drawing":
        return None
    draft = ViewpointDraft(
        model_id=found.model.id,
        title=viewpoint.title or found.label,
        viewpoint=viewpoint.body,
        guid=viewpoint.guid,
        fragment=found.fragment,
        revision_id=found.revision_id,
        model_scope_id=None if found.scope is None else found.scope.id,
    )
    saved = record_viewpoint(uow, ctx, draft)
    if snapshot_upload_id is not None:
        attach_snapshot(uow, ctx, str(saved.stream_id), snapshot_upload_id)
    return saved


def _xref_values(found: Resolved, viewpoint_id: str | None) -> dict[str, Any]:
    """The ``xref`` the place leaves on a record (ADR-0033 decision 6); no key holds ``None``."""
    parsed = parse_fragment(found.fragment)
    values: dict[str, Any] = {
        "kind": found.kind,
        "document_id": found.model.id,
        # a floating revision (``~``) is empty: the fragment says which, the column does not pin
        "revision_id": None if parsed.rev == "~" else parsed.rev,
        "scope_id": None if found.scope is None else found.scope.id,
        "viewpoint_id": viewpoint_id,
        "page": parsed.page if isinstance(parsed, DrawingFragment) else None,
        "fragment": found.fragment,
        "location_text": found.label[:LOCATION_TEXT_MAX],
    }
    return {key: value for key, value in values.items() if value is not None}


def _write_xref(
    uow: UnitOfWork,
    ctx: Command,
    record_id: str,
    version: int,
    values: dict[str, Any],
    clear: tuple[str, ...] = (),
) -> CommandResult:
    """Step 5: ``SetPsetValues`` through the service, so the ``xref`` guard and the record's own
    allowance for the command run. ``clear`` names keys of an older ``xref`` to unset."""
    given = {**{key: None for key in clear if key not in values}, **values}
    return handle_set_pset_values(
        uow,
        SetPsetValues(
            actor=ctx.actor,
            source=ctx.source,
            scope=ctx.scope,
            correlation_id=ctx.correlation_id,
            causation_id=ctx.causation_id,
            stream_id=record_id,
            expected_version=version,
            pset="xref",
            layer="standard",
            values=given,
        ),
    )


def create_from_fragment(uow: UnitOfWork, cmd: CreateFromFragment) -> CommandResult:
    """The target's ``CommandResult`` (the stream is the new record) with the viewpoint's and the
    ``xref``'s events appended and the version of the record after them."""
    row = _target_row(cmd.target_command)
    _check_target_args(cmd, row)
    ctx = cmd.model_copy(update={"correlation_id": cmd.correlation_id or new_ulid()})
    found = _resolve(uow, ctx.scope, ctx.fragment)  # 1: before anything else is read or written
    made = run_nested_command(  # 2 and 3: the target's word first inside, then the command
        uow,
        command_type=ctx.target_command,
        args=ctx.target_args,
        actor=ctx.actor,
        scope=ctx.scope,
        source=ctx.source,
        causation_id=ctx.causation_id,
        correlation_id=ctx.correlation_id,
        holder=holder_for_actor(uow.conn(), ctx.actor),
    )
    saved = _save_viewpoint(uow, ctx, found, ctx.viewpoint, ctx.snapshot_upload_id)  # 4
    marked = _write_xref(  # 5
        uow,
        ctx,
        str(made.stream_id),
        made.version,
        _xref_values(found, None if saved is None else str(saved.stream_id)),
    )
    events = [*made.events, *(saved.events if saved else []), *marked.events]
    return CommandResult(
        stream_id=made.stream_id, key=made.key, version=marked.version, events=events
    )


def attach_view(uow: UnitOfWork, cmd: AttachView) -> CommandResult:
    """The ``xref`` write's ``CommandResult`` on ``record_id``; an older ``xref`` is replaced."""
    conn = uow.conn()
    record = conn.execute(_RECORD, {"id": cmd.record_id}).first()
    if (
        record is None
        or record.scope != cmd.scope
        or bool(record.voided)
        or record.type not in XREF_TYPES
        or confidentiality.is_hidden(conn, cmd.record_id)
    ):
        raise RecordNotFoundError(MSG_UNKNOWN_RECORD)  # one text: unknown, hidden, foreign, other
    ctx = cmd.model_copy(update={"correlation_id": cmd.correlation_id or new_ulid()})
    found = _resolve(uow, ctx.scope, ctx.fragment)
    saved = _save_viewpoint(uow, ctx, found, ctx.viewpoint, ctx.snapshot_upload_id)
    stored: Any = json.loads(record.psets_json)
    older: Any = stored.get("xref") if isinstance(stored, dict) else None
    return _write_xref(
        uow,
        ctx,
        cmd.record_id,
        int(record.version),
        _xref_values(found, None if saved is None else str(saved.stream_id)),
        tuple(k for k in XREF_KEYS if isinstance(older, dict) and k in older),
    )
