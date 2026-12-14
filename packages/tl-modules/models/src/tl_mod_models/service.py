"""The Models service: the one path every register, retire, add and viewpoint write takes.

Every id a command is given is checked first: a record the actor may not read (a hidden one),
an absent id, one of another project, a voided one and one of another type all give the same
fixed text (``MSG_UNKNOWN_*``), so a hidden record answers as one that never existed (ADR-0016).
The reading is done as the current viewer, which the door sets from the principal. Nothing here
fetches, resolves or checks an external address. The module appends events and never updates or
deletes one.
"""

from __future__ import annotations

import json
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
)
from sqlalchemy import text
from tl_core import confidentiality
from tl_core.ledger import NewEvent
from tl_core.services.commands import Command, CommandResult
from tl_core.services.errors import RecordNotFoundError
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid

from tl_mod_models.commands import (
    AddModelRevision,
    AddScope,
    RegisterModel,
    RetireModel,
    RetireScope,
)
from tl_mod_models.errors import (
    MSG_NOT_EXTERNAL,
    MSG_RETIRED,
    MSG_UNKNOWN_DOCUMENT,
    MSG_UNKNOWN_MODEL,
    MSG_UNKNOWN_RECORD,
    MSG_UNKNOWN_SCOPE,
    ModelsRuleError,
    ModelsStateError,
)
from tl_mod_models.locator import LocatorError, check_locator
from tl_mod_models.names import (
    DOCUMENT,
    DOCUMENT_REVISION,
    EXTERNAL,
    FEED_NONE,
    MAX_TITLE,
    MODEL,
    MODEL_REGISTERED,
    MODEL_RETIRED,
    MODEL_TABLE,
    RETIRED,
    REVISION,
    REVISION_ADDED,
    REVISION_TABLE,
    SCOPE,
    SCOPE_ADDED,
    SCOPE_RETIRED,
    SCOPE_TABLE,
    STORED,
    VIEWPOINT,
    VIEWPOINT_RECORDED,
)

_ENVELOPE = text("SELECT id, scope, type, voided, version FROM cur_core_record WHERE id = :id")
_MODEL_ROW = text(f"SELECT storage, document_id, lifecycle FROM {MODEL_TABLE} WHERE id = :id")
_SCOPE_ROW = text(f"SELECT model_id, lifecycle FROM {SCOPE_TABLE} WHERE id = :id")
_NEXT_SEQ = text(f"SELECT COALESCE(MAX(seq), 0) + 1 FROM {REVISION_TABLE} WHERE model_id = :m")
_REVISION_OF = text(f"SELECT 1 FROM {REVISION_TABLE} WHERE id = :id AND model_id = :m")
_SCOPE_OF = text(f"SELECT document_id FROM {SCOPE_TABLE} WHERE id = :id AND model_id = :m")
_DOC_REVISION_OF = text("SELECT 1 FROM cur_documents_revision WHERE id = :id AND document_id = :d")

MAX_VIEWPOINT_BYTES = 16 * 1024
MAX_FRAGMENT = 6000
MAX_PLANES = 6
MAX_SELECTION = 200
MAX_GUID = 64


def _created(record_type: str, title: str) -> NewEvent:
    return NewEvent(
        event_type="Record.Created",
        payload={
            "record_type": record_type,
            "key": None,
            "title": title,
            "description": None,
            "psets": {},
        },
    )


def _locator(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        return check_locator(value)
    except LocatorError as exc:
        raise ModelsRuleError(str(exc)) from None


def _load(uow: UnitOfWork, scope: str, record_id: str, record_type: str, message: str) -> Any:
    """The envelope row of a record of ``record_type`` the viewer may read in ``scope``; the one
    ``message`` for a hidden, absent, foreign, voided or other-typed one."""
    conn = uow.conn()
    try:
        confidentiality.require_visible(conn, record_id)
    except RecordNotFoundError:
        raise RecordNotFoundError(message) from None
    env = conn.execute(_ENVELOPE, {"id": record_id}).first()
    if env is None or env.scope != scope or bool(env.voided) or env.type != record_type:
        raise RecordNotFoundError(message)
    return env


def _document(uow: UnitOfWork, scope: str, document_id: str) -> None:
    _load(uow, scope, document_id, DOCUMENT, MSG_UNKNOWN_DOCUMENT)


def _live_model(uow: UnitOfWork, scope: str, model_id: str) -> tuple[Any, Any]:
    """The model's envelope and typed row; refused when it is retired."""
    env = _load(uow, scope, model_id, MODEL, MSG_UNKNOWN_MODEL)
    row = uow.conn().execute(_MODEL_ROW, {"id": model_id}).first()
    if row is None:
        raise RecordNotFoundError(MSG_UNKNOWN_MODEL)
    if row.lifecycle == RETIRED:
        raise ModelsStateError(MSG_RETIRED)
    return env, row


def _append(
    uow: UnitOfWork,
    cmd: Command,
    stream_id: str,
    stream_type: str,
    version: int,
    events: list[NewEvent],
) -> Any:
    return uow.append(
        stream_id=stream_id,
        stream_type=stream_type,
        scope=cmd.scope,
        expected_version=version,
        events=events,
        actor=cmd.actor,
        source=cmd.source,
        correlation_id=cmd.correlation_id or new_ulid(),
        causation_id=cmd.causation_id,
    )


def _event(event_type: str, payload: dict[str, Any]) -> NewEvent:
    return NewEvent(event_type=event_type, payload={**payload, "feed_policy": FEED_NONE})


def _new_revision(
    uow: UnitOfWork, cmd: Command, model_id: str, seq: int, locator: str, note: str | None
) -> Any:
    revision_id = new_ulid()
    return _append(
        uow,
        cmd,
        revision_id,
        REVISION,
        0,
        [
            _created(REVISION, f"Revision {seq}"),
            _event(
                REVISION_ADDED,
                {
                    "record_id": revision_id,
                    "model_id": model_id,
                    "seq": seq,
                    "locator": locator,
                    "note": note,
                },
            ),
        ],
    )


def register_model(uow: UnitOfWork, cmd: RegisterModel) -> CommandResult:
    """Register a model. Stored: the document must be one the viewer reads. External: the address
    is recorded as revision 1 in the same unit of work."""
    locator = _locator(cmd.locator)
    if cmd.storage == STORED:
        assert cmd.document_id is not None
        _document(uow, cmd.scope, cmd.document_id)
    model_id = new_ulid()
    made = _append(
        uow,
        cmd,
        model_id,
        MODEL,
        0,
        [
            _created(MODEL, cmd.title),
            _event(
                MODEL_REGISTERED,
                {"record_id": model_id, "storage": cmd.storage, "document_id": cmd.document_id},
            ),
        ],
    )
    events = list(made.events)
    if locator is not None:
        events += _new_revision(uow, cmd, model_id, 1, locator, cmd.note).events
    return CommandResult(stream_id=model_id, key=None, version=made.new_version, events=events)


def add_model_revision(uow: UnitOfWork, cmd: AddModelRevision) -> CommandResult:
    """Record a new address of an external, active model as the next revision."""
    locator = _locator(cmd.locator)
    assert locator is not None
    _, row = _live_model(uow, cmd.scope, cmd.model_id)
    if row.storage != EXTERNAL:
        raise ModelsStateError(MSG_NOT_EXTERNAL)
    seq = int(uow.conn().execute(_NEXT_SEQ, {"m": cmd.model_id}).scalar_one())
    made = _new_revision(uow, cmd, cmd.model_id, seq, locator, cmd.note)
    revision_id = made.events[0].stream_id
    return CommandResult(
        stream_id=revision_id, key=None, version=made.new_version, events=made.events
    )


def retire_model(uow: UnitOfWork, cmd: RetireModel) -> CommandResult:
    """Take an active model out of use; its scopes then answer as retired (a read, not an event)."""
    env, _ = _live_model(uow, cmd.scope, cmd.model_id)
    done = _append(
        uow,
        cmd,
        cmd.model_id,
        MODEL,
        int(env.version),
        [_event(MODEL_RETIRED, {"record_id": cmd.model_id, "reason": cmd.reason})],
    )
    return CommandResult(
        stream_id=cmd.model_id, key=None, version=done.new_version, events=done.events
    )


def add_scope(uow: UnitOfWork, cmd: AddScope) -> CommandResult:
    """Add a scope to an active model. A stored scope names a document the viewer reads; ``link_id``
    names a record of this project the viewer reads."""
    locator = _locator(cmd.locator)
    _live_model(uow, cmd.scope, cmd.model_id)
    if cmd.storage == STORED:
        assert cmd.document_id is not None
        _document(uow, cmd.scope, cmd.document_id)
    if cmd.link_id is not None:
        _linked(uow, cmd.scope, cmd.link_id)
    scope_id = new_ulid()
    made = _append(
        uow,
        cmd,
        scope_id,
        SCOPE,
        0,
        [
            _created(SCOPE, cmd.title),
            _event(
                SCOPE_ADDED,
                {
                    "record_id": scope_id,
                    "model_id": cmd.model_id,
                    "storage": cmd.storage,
                    "document_id": cmd.document_id,
                    "locator": locator,
                    "link_id": cmd.link_id,
                },
            ),
        ],
    )
    return CommandResult(stream_id=scope_id, key=None, version=made.new_version, events=made.events)


def _linked(uow: UnitOfWork, scope: str, record_id: str) -> None:
    """The record a scope stands for: one the viewer reads in this project."""
    conn = uow.conn()
    try:
        confidentiality.require_visible(conn, record_id)
    except RecordNotFoundError:
        raise RecordNotFoundError(MSG_UNKNOWN_RECORD) from None
    env = conn.execute(_ENVELOPE, {"id": record_id}).first()
    if env is None or env.scope != scope or bool(env.voided):
        raise RecordNotFoundError(MSG_UNKNOWN_RECORD)


def retire_scope(uow: UnitOfWork, cmd: RetireScope) -> CommandResult:
    """Take an active scope of an active model out of use."""
    env = _load(uow, cmd.scope, cmd.scope_id, SCOPE, MSG_UNKNOWN_SCOPE)
    row = uow.conn().execute(_SCOPE_ROW, {"id": cmd.scope_id}).first()
    if row is None:
        raise RecordNotFoundError(MSG_UNKNOWN_SCOPE)
    model = uow.conn().execute(_MODEL_ROW, {"id": row.model_id}).first()
    if row.lifecycle == RETIRED or model is None or model.lifecycle == RETIRED:
        raise ModelsStateError(MSG_RETIRED)
    done = _append(
        uow,
        cmd,
        cmd.scope_id,
        SCOPE,
        int(env.version),
        [_event(SCOPE_RETIRED, {"record_id": cmd.scope_id, "reason": cmd.reason})],
    )
    return CommandResult(
        stream_id=cmd.scope_id, key=None, version=done.new_version, events=done.events
    )


# --- the viewpoint writer: no command in the door; the later CreateFromFragment is the caller ----


class _Vec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: float
    y: float
    z: float


class _Camera(BaseModel):
    model_config = ConfigDict(extra="forbid")
    camera_view_point: _Vec
    camera_direction: _Vec
    camera_up_vector: _Vec


class _Perspective(_Camera):
    field_of_view: float = Field(gt=0, lt=180)


class _Orthogonal(_Camera):
    view_to_world_scale: float = Field(gt=0)


class _Plane(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location: _Vec
    direction: _Vec


class _Components(BaseModel):
    model_config = ConfigDict(extra="forbid")
    selection: list[Annotated[str, StringConstraints(min_length=1, max_length=MAX_GUID)]] = Field(
        default_factory=list[str], max_length=MAX_SELECTION
    )

    @field_validator("selection")
    @classmethod
    def _ids(cls, value: list[str]) -> list[str]:
        if any(g != g.strip() or " " in g for g in value):
            raise ValueError("a GlobalId is 1 to 64 characters with no space")
        return value


class ViewpointBody(BaseModel):
    """The viewpoint JSON after the BCF viewpoint fields; at most one camera."""

    model_config = ConfigDict(extra="forbid")
    perspective_camera: _Perspective | None = None
    orthogonal_camera: _Orthogonal | None = None
    clipping_planes: list[_Plane] = Field(default_factory=list[_Plane], max_length=MAX_PLANES)
    components: _Components = Field(default_factory=_Components)


class ViewpointDraft(BaseModel):
    """What a viewpoint writer is given. Not a command: nothing in the door takes it."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    model_id: str = Field(min_length=1, max_length=40)
    title: str = Field(min_length=1, max_length=MAX_TITLE)
    viewpoint: ViewpointBody
    guid: str | None = Field(default=None, min_length=1, max_length=MAX_GUID)
    fragment: str | None = Field(default=None, min_length=1, max_length=MAX_FRAGMENT)
    revision_id: str | None = Field(default=None, min_length=1, max_length=40)
    model_scope_id: str | None = Field(default=None, min_length=1, max_length=40)


def viewpoint_json(body: ViewpointBody) -> str:
    """The canonical viewpoint text (sorted keys, no nulls); over 16 KiB is ``ModelsRuleError``."""
    text_ = json.dumps(body.model_dump(exclude_none=True), sort_keys=True, separators=(",", ":"))
    if len(text_.encode()) > MAX_VIEWPOINT_BYTES:
        raise ModelsRuleError("a viewpoint is at most 16 KiB")
    return text_


def record_viewpoint(uow: UnitOfWork, ctx: Command, draft: ViewpointDraft) -> CommandResult:
    """Write a viewpoint of a model the viewer reads, inside the caller's unit of work.

    The viewpoint takes the class of its model by the subject row ``models.Viewpoint`` and of its
    pinned scope's own document by ``ALSO_SUBJECT_LINKS``; the document id is copied from the scope
    (an id, not a class). A scope must be one of the model, a pinned revision one of the model
    (external) or of the model's document (stored). Any other id answers as an unknown record.
    """
    try:
        body = ViewpointDraft.model_validate(draft.model_dump())
    except ValidationError:
        raise ModelsRuleError("the viewpoint fields are not valid") from None
    if body.viewpoint.perspective_camera and body.viewpoint.orthogonal_camera:
        raise ModelsRuleError("a viewpoint has one camera")
    json_text = viewpoint_json(body.viewpoint)
    conn = uow.conn()
    env = _load(uow, ctx.scope, body.model_id, MODEL, MSG_UNKNOWN_MODEL)
    del env
    model = conn.execute(_MODEL_ROW, {"id": body.model_id}).first()
    if model is None:
        raise RecordNotFoundError(MSG_UNKNOWN_MODEL)
    scope_document_id: str | None = None
    if body.model_scope_id is not None:
        _load(uow, ctx.scope, body.model_scope_id, SCOPE, MSG_UNKNOWN_SCOPE)
        pinned = conn.execute(_SCOPE_OF, {"id": body.model_scope_id, "m": body.model_id}).first()
        if pinned is None:
            raise RecordNotFoundError(MSG_UNKNOWN_SCOPE)
        scope_document_id = pinned.document_id  # the scope's own, never the caller's
    if body.revision_id is not None:
        kind = REVISION if model.storage == EXTERNAL else DOCUMENT_REVISION
        _load(uow, ctx.scope, body.revision_id, kind, MSG_UNKNOWN_RECORD)
        found = (
            conn.execute(_REVISION_OF, {"id": body.revision_id, "m": body.model_id}).first()
            if model.storage == EXTERNAL
            else conn.execute(
                _DOC_REVISION_OF, {"id": body.revision_id, "d": model.document_id}
            ).first()
        )
        if found is None:
            raise RecordNotFoundError(MSG_UNKNOWN_RECORD)
    viewpoint_id = new_ulid()
    made = _append(
        uow,
        ctx,
        viewpoint_id,
        VIEWPOINT,
        0,
        [
            _created(VIEWPOINT, body.title),
            _event(
                VIEWPOINT_RECORDED,
                {
                    "record_id": viewpoint_id,
                    "model_id": body.model_id,
                    "revision_id": body.revision_id,
                    "model_scope_id": body.model_scope_id,
                    "scope_document_id": scope_document_id,
                    "guid": body.guid,
                    "fragment": body.fragment,
                    "viewpoint": json_text,
                },
            ),
        ],
    )
    return CommandResult(
        stream_id=viewpoint_id, key=None, version=made.new_version, events=made.events
    )
