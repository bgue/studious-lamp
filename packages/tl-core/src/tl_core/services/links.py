"""Link commands: create, accept, decline, repin, verify, flag, retract (brief 7.1, 7.3).

Each handler runs inside an already-entered unit of work and never commits. A refusal raises a
``ServiceError`` before anything is appended. Links are never deleted: ``RetractLink`` ends a
link's life but keeps its row and history. Which event may happen in which status is decided by
``tl_core.links.lifecycle.next_status``; this module adds the checks that need the records.

A link is its own ledger stream (``core.Link``, stream id = ``link_id``) in the scope of its
``from`` record. The ``to`` record must be in the same scope or in ``company`` (brief 3).
"""

from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any, Literal

from pydantic import Field, field_validator
from sqlalchemy import Connection, text

from tl_core import confidentiality
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, normalise_word, require_word
from tl_core.ledger import Event, NewEvent
from tl_core.links.lifecycle import next_status
from tl_core.links.provider import get_vocabulary
from tl_core.links.vocabulary import LinkSource, default_relation
from tl_core.modules import (
    CORE_OWN_COMMANDS,
    held_links,
    is_module_record_type,
    require_generic,
)
from tl_core.services.commands import Command, CommandResult
from tl_core.services.errors import (
    CrossScopeLinkError,
    DuplicateLinkError,
    LinkNotFoundError,
    NoChangesError,
    RecordNotFoundError,
    RecordVoidedError,
    ReservedLinkSourceError,
    SelfLinkError,
    ServiceError,
    SuggestionDeclinedError,
    UnknownRelationError,
    UnsupportedRecordTypeError,
)
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid

LINK_STREAM_TYPE = "core.Link"
POST_RECORD_TYPE = "core.ActivityPost"
CONSTRAINT_RECORD_TYPE = "core.Constraint"
MSG_HELD_LINK = (
    "a readiness check reads this link: removing it needs the core.constraint.waive access word"
)
MSG_MODULE_LINK = "this link is kept by its module; change it there"
MSG_HELD_PIN = "a pin that a readiness check reads names an issued revision of its document"


class AddLink(Command):
    from_id: str
    to_id: str
    relation: str | None = None  # a forward relation code; None: the default for the two types
    pin: str | None = None  # a revision label; None floats to the current revision
    link_source: LinkSource = "manual"  # how the link arose (``Command.source`` is the caller)
    note: str | None = None


class SuggestLink(AddLink):
    link_source: LinkSource = "key_detected"
    confidence: float | None = Field(default=None, ge=0, le=1)


class _OnLink(Command):
    link_id: str
    expected_version: int | None = None  # None: whatever version the link has now


class AcceptLink(_OnLink):
    note: str | None = None


class DeclineLink(_OnLink):
    reason: str | None = None


class RepinLink(_OnLink):
    pin: str | None = None  # the new revision label; None floats


class VerifyLink(_OnLink):
    note: str | None = None


class FlagLink(_OnLink):
    status: Literal["stale", "broken"]
    reason: str

    @field_validator("reason")
    @classmethod
    def _reason_given(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("reason must not be blank")
        return value


class RetractLink(_OnLink):
    reason: str

    @field_validator("reason")
    @classmethod
    def _reason_given(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("reason must not be blank")
        return value


class AdminFlagLink(FlagLink):
    """Admin: flag any link stale or broken, including one a module wrote by rule (recovery)."""


class AdminRetractLink(RetractLink):
    """Admin: retract any link, including one a module wrote by rule (recovery)."""


class MarkPinsStale(Command):
    """A new revision of ``record_id`` was issued: flag active links pinned to another revision."""

    record_id: str
    current_pin: str  # the revision label just issued


_RECORD_SQL = text("SELECT id, key, scope, type, voided FROM cur_core_record WHERE id = :id")
_POST_SQL = text(
    "SELECT item_id, scope, retracted FROM cur_feed_items "
    "WHERE item_id = :id AND item_type = 'post'"
)
_LINK_SQL = text(
    "SELECT link_id, scope, status, pin, version, from_id, to_id, source, relation "
    "FROM cur_links WHERE link_id = :id"
)
#: The live links of one record, for carrying the held ones to another.
_FROM_SQL = text(
    "SELECT l.scope, l.to_id, l.relation, l.status, l.pin, l.source, l.note, l.confidence, "
    "f.type AS from_type, t.type AS to_type FROM cur_links l "
    "JOIN cur_core_record f ON f.id = l.from_id LEFT JOIN cur_core_record t ON t.id = l.to_id "
    "WHERE l.from_id = :id AND l.status <> 'retracted' ORDER BY l.created_at, l.link_id"
)
MSG_CARRIED = "carried from the package it replaces"
_ENDS_SQL = text("SELECT from_id, to_id FROM cur_links WHERE link_id = :id")
_TYPE_SQL = text("SELECT type FROM cur_core_record WHERE id = :id")
#: The generic command that makes each link event (ADR-0010 addendum: the life of a link).
_COMMAND_OF = {
    "Link.Accepted": "AcceptLink",
    "Link.Declined": "DeclineLink",
    "Link.Repinned": "RepinLink",
    "Link.Verified": "VerifyLink",
    "Link.Flagged": "FlagLink",
    "Link.Retracted": "RetractLink",
}
#: A relation only a module may write onto a module record: the module's own commands say
#: "this replaces that"; a person cannot claim it with a generic link.
RESERVED_RELATION = "supersedes"
#: A relation only the derivation pipeline writes onto a derived document: the publication's
#: `derived_from` link is the trusted record of what a publication made (ADR-0014), so a generic
#: link of that relation to a derived document is refused (security review of P1-I3, finding 9).
PIPELINE_OWNED_TARGETS: dict[str, frozenset[str]] = {
    "derived_from": frozenset({"documents.DerivedDocument"})
}
#: Record types a link may only point to through the module's own command, because that command
#: checks what the target stands for and bounds what people hang on it: a link to an activity
#: reference is made by `LinkActivity` (it checks the activity exists and caps the links per
#: activity), not by a generic `AddLink` or `SuggestLink` (security review of P1-I4, finding 9).
MODULE_COMMAND_TARGETS: frozenset[str] = frozenset({"schedule.ActivityRef"})
#: Link sources only the system may claim: a rule, an enricher, an import, a mapping and a thread
#: dispatch write links no person made, and a link of such a source is kept by the module that wrote
#: it. A client that could claim one would make a link nobody can retract (P1-I2 security review;
#: ``thread_dispatch`` joined with P1-I7, ADR-0017). ``module``: a link a module keeps through its
#: own commands (ADR-0090 d4).
SYSTEM_LINK_SOURCES = frozenset(
    {"rule", "enricher", "import", "mapping", "thread_dispatch", "module"}
)
_SAME_ENDS_SQL = text(
    "SELECT link_id, status, declined FROM cur_links "
    "WHERE from_id = :from_id AND to_id = :to_id AND relation = :relation"
)
_PINNED_SQL = text(
    "SELECT link_id, scope, version FROM cur_links "
    "WHERE to_id = :id AND status = 'active' AND pin IS NOT NULL AND pin <> :pin "
    "ORDER BY created_at, link_id"
)


def _record(uow: UnitOfWork, record_id: str, *, allow_post: bool = False) -> Any:
    """The current row of a record (id, key, scope, type, voided); missing raises.

    With ``allow_post`` a feed post also counts as a record (type ``core.ActivityPost``, no key,
    "voided" once retracted). Only the ``from`` end of a link may be a post: a post references
    records (brief 21.2), records do not reference posts.
    """
    row = uow.conn().execute(_RECORD_SQL, {"id": record_id}).first()
    if row is None and allow_post:
        post = uow.conn().execute(_POST_SQL, {"id": record_id}).first()
        if post is not None:
            clause, params = confidentiality.not_hidden_item("CAST(:_post_id AS TEXT)")
            visible = uow.conn().execute(
                text(f"SELECT 1 WHERE {clause}"), {"_post_id": record_id, **params}
            )
            if visible.first() is None:  # a post that tags a hidden record does not exist
                raise RecordNotFoundError(f"no record {record_id!r}")
            return SimpleNamespace(
                id=post.item_id,
                key=None,
                scope=post.scope,
                type=POST_RECORD_TYPE,
                voided=bool(post.retracted),
            )
    if row is None or confidentiality.is_hidden(uow.conn(), record_id):
        raise RecordNotFoundError(f"no record {record_id!r}")
    return row


def _require_constraint_word(
    uow: UnitOfWork, actor: str, scope: str, word: str, refusal: str | None = None
) -> None:
    """The actor holds a constraint access word on ``scope``; ``refusal`` replaces the text."""
    # imported here: the constraints package imports this module
    from tl_core.constraints.commands import ACCESS_MODULE

    try:
        require_word(
            uow.conn(),
            holder_for_actor(uow.conn(), actor),
            scope=scope,
            module=ACCESS_MODULE,
            word=normalise_word(word),
            what=word,
        )
    except ForbiddenError:
        if refusal is None:
            raise
        raise ForbiddenError(refusal) from None


def _require_constraint_edit(uow: UnitOfWork, actor: str, scope: str) -> None:
    """A link that starts at a constraint is part of it: ``core.constraint.edit`` (P2-REQ1-C3)."""
    from tl_core.constraints.commands import EDIT_WORD

    _require_constraint_word(uow, actor, scope, EDIT_WORD)


def _create(
    uow: UnitOfWork,
    cmd: AddLink,
    event_type: str,
    extra: dict[str, Any],
    *,
    by_module: bool = False,
    system_source: LinkSource | None = None,
    via_module_command: bool = False,
) -> CommandResult:
    """Shared body of ``handle_add_link`` and ``handle_suggest_link``."""
    if (
        cmd.link_source in SYSTEM_LINK_SOURCES
        and not by_module
        and cmd.link_source != system_source
    ):
        raise ReservedLinkSourceError(
            f"link source {cmd.link_source!r} is for links the system writes; "
            "a person's or an agent's link is manual"
        )
    source = _record(uow, cmd.from_id, allow_post=True)
    if not by_module:
        require_generic(
            uow.conn(),
            source.type,
            "SuggestLink" if event_type == "Link.Suggested" else "AddLink",
            source.id,
            actor=cmd.actor,
        )
    if source.type == POST_RECORD_TYPE and cmd.relation != "references":
        raise UnknownRelationError(
            f"a feed post can only reference records; relation {cmd.relation or 'default'!r} "
            "is not allowed from a post"
        )
    if source.scope != cmd.scope:
        raise RecordNotFoundError(f"no record {cmd.from_id!r} in scope {cmd.scope!r}")
    if not by_module and source.type == CONSTRAINT_RECORD_TYPE:
        _require_constraint_edit(uow, cmd.actor, source.scope)
    target = _record(uow, cmd.to_id)
    if cmd.from_id == cmd.to_id:
        raise SelfLinkError("a record cannot be linked to itself")
    if target.scope not in (cmd.scope, "company"):
        raise CrossScopeLinkError(
            f"{target.key or cmd.to_id} is in {target.scope}; "
            "links may only point to the same scope or to company records"
        )
    for end in (source, target):
        if end.voided:
            raise RecordVoidedError(f"record {end.key or end.id} is voided and cannot be linked")

    relation = cmd.relation or default_relation(source.type, target.type)
    get_vocabulary().get(relation)  # raises UnknownRelationError for an unknown or inverse code
    if relation == RESERVED_RELATION and not by_module and is_module_record_type(target.type):
        raise UnsupportedRecordTypeError(
            f"a {relation} link to a {target.type} record is made by that module's own "
            "commands (a rename, a split, a merge, a supersession), not by a generic link"
        )

    if not (by_module or via_module_command) and target.type in MODULE_COMMAND_TARGETS:
        raise UnsupportedRecordTypeError(
            f"a link to a {target.type} record is made by that module's own command, "
            "not by a generic link"
        )
    if not by_module and target.type in PIPELINE_OWNED_TARGETS.get(relation, frozenset()):
        raise UnsupportedRecordTypeError(
            f"a {relation} link to a {target.type} record is written by the derivation pipeline "
            "when it publishes, not by a generic link"
        )

    link_id = new_ulid()
    same_ends = (
        uow.conn()
        .execute(_SAME_ENDS_SQL, {"from_id": cmd.from_id, "to_id": cmd.to_id, "relation": relation})
        .all()
    )
    for prior in same_ends:
        if event_type == "Link.Suggested" and prior.declined:
            raise SuggestionDeclinedError(
                f"this suggestion ({relation}) was declined before; add the link by hand instead"
            )
        if prior.status != "retracted":
            raise DuplicateLinkError(
                f"a {relation} link already exists between these records "
                f"({prior.status}, {prior.link_id})"
            )

    result = uow.append(
        stream_id=link_id,
        stream_type=LINK_STREAM_TYPE,
        scope=cmd.scope,
        expected_version=0,
        events=[
            NewEvent(
                event_type=event_type,
                payload={
                    "link_id": link_id,
                    "from_ref": cmd.from_id,
                    "to_ref": cmd.to_id,
                    "relation": relation,
                    "pin": cmd.pin,
                    "source": cmd.link_source,
                    "note": cmd.note,
                    **extra,
                },
            )
        ],
        actor=cmd.actor,
        source=cmd.source,
        correlation_id=cmd.correlation_id or new_ulid(),
        causation_id=cmd.causation_id,
    )
    return CommandResult(
        stream_id=link_id,
        key=None,
        version=result.new_version,
        events=result.events,
    )


@dataclass(frozen=True)
class HeldRow:
    """One live link of a record that a readiness check reads."""

    scope: str
    to_id: str
    to_type: str | None
    relation: str
    status: str
    pin: str | None
    source: str
    note: str | None
    confidence: float | None


def held_rows(conn: Connection, from_id: str) -> list[HeldRow]:
    """The live links from ``from_id`` that a readiness check reads (``ModuleSpec.held_links``).

    It reads with no viewer filter: a module uses it to keep a hold, never to show a link."""
    return [
        HeldRow(
            scope=str(r.scope),
            to_id=str(r.to_id),
            to_type=None if r.to_type is None else str(r.to_type),
            relation=str(r.relation),
            status=str(r.status),
            pin=None if r.pin is None else str(r.pin),
            source=str(r.source),
            note=None if r.note is None else str(r.note),
            confidence=None if r.confidence is None else float(r.confidence),
        )
        for r in conn.execute(_FROM_SQL, {"id": from_id}).all()
        if held_links(str(r.from_type), str(r.relation), r.to_type)
    ]


def carry_link(uow: UnitOfWork, cmd: Command, row: HeldRow, from_id: str) -> list[Event]:
    """Write ``row`` again from ``from_id``, in the state it has, as a module's own path.

    For a module that replaces a record (a split): the new record is held as the old one was. The
    target is not checked, so a hidden, voided or missing one is kept too. The caller must not
    show the events of a target the actor may not read."""
    link_id = new_ulid()
    suggested = row.status == "suggested"
    payload: dict[str, Any] = {
        "link_id": link_id,
        "from_ref": from_id,
        "to_ref": row.to_id,
        "relation": row.relation,
        "pin": row.pin,
        "source": row.source,
        "note": row.note,
    }
    if suggested:
        payload["confidence"] = row.confidence
    events = [NewEvent(event_type="Link.Suggested" if suggested else "Link.Added", payload=payload)]
    if row.status in ("stale", "broken"):
        flagged = {"link_id": link_id, "status": row.status, "reason": MSG_CARRIED}
        events.append(NewEvent(event_type="Link.Flagged", payload=flagged))
    result = uow.append(
        stream_id=link_id,
        stream_type=LINK_STREAM_TYPE,
        scope=row.scope,
        expected_version=0,
        events=events,
        actor=cmd.actor,
        source=cmd.source,
        correlation_id=cmd.correlation_id or new_ulid(),
        causation_id=cmd.causation_id,
    )
    return list(result.events)


def require_link_visible(
    uow: UnitOfWork,
    link: Any,
    link_id: str,
    scope: str,
    error: type[ServiceError] = LinkNotFoundError,
) -> None:
    """Raise ``LinkNotFoundError`` when an end of the link is a record the viewer must not read:
    a link to a hidden record does not exist for them (ADR-0016), and the answer is the one for a
    link that was never made (``error`` is the class that caller raises for a missing link).
    ``link`` is the loaded link row (its ends are read again by id)."""
    ends = uow.conn().execute(_ENDS_SQL, {"id": link_id}).first()
    if ends is not None and confidentiality.hidden_among(
        uow.conn(), [str(ends.from_id), str(ends.to_id)]
    ):
        raise error(f"no link {link_id!r} in scope {scope!r}")


def _act(
    uow: UnitOfWork,
    cmd: _OnLink,
    event_type: str,
    payload: dict[str, Any],
    *,
    flag: str | None = None,
    same_pin_is_noop: bool = False,
    by_module: bool = False,
) -> CommandResult:
    """Shared body of the six lifecycle handlers."""
    link = uow.conn().execute(_LINK_SQL, {"id": cmd.link_id}).first()
    if link is None or link.scope != cmd.scope:
        raise LinkNotFoundError(f"no link {cmd.link_id!r} in scope {cmd.scope!r}")
    if not by_module:
        require_link_visible(uow, link, cmd.link_id, cmd.scope)
        if link.source == "module":
            raise UnsupportedRecordTypeError(MSG_MODULE_LINK)
        _require_owner_allows(uow, link, event_type, cmd.actor, payload.get("pin"))
    next_status(link.status, event_type, flag=flag)  # raises InvalidLinkTransitionError
    if same_pin_is_noop and link.status == "active" and link.pin == payload["pin"]:
        raise NoChangesError(f"link {cmd.link_id} already has that pin")

    expected = cmd.expected_version if cmd.expected_version is not None else link.version
    result = uow.append(
        stream_id=cmd.link_id,
        stream_type=LINK_STREAM_TYPE,
        scope=cmd.scope,
        expected_version=expected,
        events=[NewEvent(event_type=event_type, payload={"link_id": cmd.link_id, **payload})],
        actor=cmd.actor,
        source=cmd.source,
        correlation_id=cmd.correlation_id or new_ulid(),
        causation_id=cmd.causation_id,
    )
    return CommandResult(
        stream_id=cmd.link_id,
        key=None,
        version=result.new_version,
        events=result.events,
    )


def _require_owner_allows(
    uow: UnitOfWork, link: Any, event_type: str, actor: str, pin: str | None
) -> None:
    """The record a link starts at must allow the generic command, and a rule's link is kept.

    A link belongs to the record it starts at (ADR-0010 addendum). Phase 1 has no per-record
    access lists, so this is about the record *type* and the link's origin, not about who owns it.
    A link a module wrote by rule (``source`` rule, from a module record or a core type with its
    own commands) is flagged, retracted or re-pinned only by those commands. A link that a
    readiness check reads is taken away only with the waive word (``_require_held_allows``).
    """
    owner = uow.conn().execute(_TYPE_SQL, {"id": link.from_id}).scalar_one_or_none()
    if owner is None:  # a feed post is the start of a reference, not a module record
        return
    require_generic(uow.conn(), owner, _COMMAND_OF[event_type], link.from_id, actor=actor)
    if owner == CONSTRAINT_RECORD_TYPE:
        _require_constraint_edit(uow, actor, link.scope)
    if (
        link.source == "rule"
        and event_type in ("Link.Flagged", "Link.Retracted", "Link.Repinned")
        and (is_module_record_type(owner) or owner in CORE_OWN_COMMANDS)
    ):
        raise UnsupportedRecordTypeError(
            f"this link was written by a rule of the module that owns {owner}; "
            "it changes through that module's commands"
        )
    _require_held_allows(uow, link, owner, event_type, actor, pin)


def _require_held_allows(
    uow: UnitOfWork, link: Any, owner: str, event_type: str, actor: str, pin: str | None
) -> None:
    """A person takes a link a readiness check reads away only with ``core.constraint.waive``,
    whether or not a hold stands now, and re-pins it only to what its module allows."""
    target = uow.conn().execute(_TYPE_SQL, {"id": link.to_id}).scalar_one_or_none()
    rows = held_links(owner, link.relation, target)
    if not rows:
        return
    takes_away = event_type in ("Link.Flagged", "Link.Retracted") or (
        event_type == "Link.Declined" and any(row.suggested for row in rows)
    )
    if takes_away:
        from tl_core.constraints.commands import WAIVE_WORD

        _require_constraint_word(uow, actor, link.scope, WAIVE_WORD, MSG_HELD_LINK)
    if event_type == "Link.Repinned" and any(
        row.pin_allowed is not None and not row.pin_allowed(uow.conn(), str(link.to_id), pin)
        for row in rows
    ):
        raise UnsupportedRecordTypeError(MSG_HELD_PIN)


def handle_add_link(
    uow: UnitOfWork,
    cmd: AddLink,
    *,
    by_module: bool = False,
    system_source: LinkSource | None = None,
    via_module_command: bool = False,
) -> CommandResult:
    """Create an active link. Emits ``Link.Added``.

    ``via_module_command`` is for the command of the module that owns the target type
    (``MODULE_COMMAND_TARGETS``): the allow-list of the source still applies, and the target check
    is the caller's.

    ``by_module`` is for a module or service path: its own command makes the link, so the type's
    generic-command allow-list, the reserved ``supersedes`` relation and the system link sources
    (``rule``, ``enricher``, ``import``, ``mapping``, ``thread_dispatch``, ``module``) do not
    apply. It is a
    Python argument, not a field of the command, so no client can set it.

    ``system_source`` is the narrow form for automation (P1-I7, ADR-0017): it lets the command
    carry that one system link source and nothing else is lifted, so the allow-list, the guards
    and the reserved relations still apply to the rule, endpoint or dispatch that uses it.
    """
    return _create(
        uow,
        cmd,
        "Link.Added",
        {},
        by_module=by_module,
        system_source=system_source,
        via_module_command=via_module_command,
    )


def handle_suggest_link(
    uow: UnitOfWork,
    cmd: SuggestLink,
    *,
    by_module: bool = False,
    system_source: LinkSource | None = None,
) -> CommandResult:
    """Create a suggested link that waits for accept or decline. Emits ``Link.Suggested``.

    Raises ``SuggestionDeclinedError`` when a person declined the same suggestion before.
    ``system_source`` is as for :func:`handle_add_link`.
    """
    return _create(
        uow,
        cmd,
        "Link.Suggested",
        {"confidence": cmd.confidence},
        by_module=by_module,
        system_source=system_source,
    )


def handle_accept_link(
    uow: UnitOfWork, cmd: AcceptLink, *, by_module: bool = False
) -> CommandResult:
    """Suggested to active. Emits ``Link.Accepted``."""
    return _act(uow, cmd, "Link.Accepted", {"note": cmd.note}, by_module=by_module)


def handle_decline_link(
    uow: UnitOfWork, cmd: DeclineLink, *, by_module: bool = False
) -> CommandResult:
    """Suggested to retracted, remembered as declined. Emits ``Link.Declined``."""
    return _act(uow, cmd, "Link.Declined", {"reason": cmd.reason}, by_module=by_module)


def handle_repin_link(uow: UnitOfWork, cmd: RepinLink, *, by_module: bool = False) -> CommandResult:
    """Set the pin and bring a stale link back to active. Emits ``Link.Repinned``.

    Raises ``NoChangesError`` for an active link that already has that pin.
    """
    return _act(
        uow, cmd, "Link.Repinned", {"pin": cmd.pin}, same_pin_is_noop=True, by_module=by_module
    )


def handle_verify_link(
    uow: UnitOfWork, cmd: VerifyLink, *, by_module: bool = False
) -> CommandResult:
    """Mark an active link verified by the actor. Emits ``Link.Verified``."""
    return _act(uow, cmd, "Link.Verified", {"note": cmd.note}, by_module=by_module)


def handle_flag_link(uow: UnitOfWork, cmd: FlagLink, *, by_module: bool = False) -> CommandResult:
    """Flag a link stale or broken with a reason. Emits ``Link.Flagged``."""
    return _act(
        uow,
        cmd,
        "Link.Flagged",
        {"status": cmd.status, "reason": cmd.reason},
        flag=cmd.status,
        by_module=by_module,
    )


def handle_retract_link(
    uow: UnitOfWork, cmd: RetractLink, *, by_module: bool = False
) -> CommandResult:
    """End a link's life with a reason. The row and history stay. Emits ``Link.Retracted``."""
    return _act(uow, cmd, "Link.Retracted", {"reason": cmd.reason}, by_module=by_module)


def _admin_sees(uow: UnitOfWork, cmd: _OnLink) -> None:
    """The admin recovery commands skip the owner rule, not the confidentiality rule."""
    link = uow.conn().execute(_LINK_SQL, {"id": cmd.link_id}).first()
    if link is not None and link.scope == cmd.scope:
        require_link_visible(uow, link, cmd.link_id, cmd.scope)


def handle_admin_flag_link(uow: UnitOfWork, cmd: AdminFlagLink) -> CommandResult:
    """Flag a link whatever its source or owner. The API gates it to an admin (ADR-0011)."""
    _admin_sees(uow, cmd)
    return handle_flag_link(uow, cmd, by_module=True)


def handle_admin_retract_link(uow: UnitOfWork, cmd: AdminRetractLink) -> CommandResult:
    """Retract a link whatever its source or owner. The API gates it to an admin (ADR-0011)."""
    _admin_sees(uow, cmd)
    return handle_retract_link(uow, cmd, by_module=True)


def handle_mark_pins_stale(uow: UnitOfWork, cmd: MarkPinsStale) -> CommandResult:
    """Flag every active link that points to ``record_id`` with a pin other than ``current_pin``.

    One ``Link.Flagged`` (stale, reason ``revision <current_pin> issued``) per link, in creation
    order. Floating links (no pin) are untouched. Raises ``NoChangesError`` when nothing matches.
    The result's ``stream_id`` is the record; ``version`` is 0 (no record event is written).
    """
    target = _record(uow, cmd.record_id)
    if target.scope != cmd.scope:
        raise RecordNotFoundError(f"no record {cmd.record_id!r} in scope {cmd.scope!r}")
    pinned = uow.conn().execute(_PINNED_SQL, {"id": cmd.record_id, "pin": cmd.current_pin}).all()
    if not pinned:
        raise NoChangesError(f"no active link to {target.key or cmd.record_id} has an older pin")

    correlation_id = cmd.correlation_id or new_ulid()
    events: list[Event] = []
    for link in pinned:
        result = uow.append(
            stream_id=link.link_id,
            stream_type=LINK_STREAM_TYPE,
            scope=link.scope,
            expected_version=link.version,
            events=[
                NewEvent(
                    event_type="Link.Flagged",
                    payload={
                        "link_id": link.link_id,
                        "status": "stale",
                        "reason": f"revision {cmd.current_pin} issued",
                    },
                )
            ],
            actor=cmd.actor,
            source=cmd.source,
            correlation_id=correlation_id,
            causation_id=cmd.causation_id,
        )
        events.extend(result.events)
    return CommandResult(
        stream_id=cmd.record_id,
        key=target.key,
        version=0,
        events=events,
    )
