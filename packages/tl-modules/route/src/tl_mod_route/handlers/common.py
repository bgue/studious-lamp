"""Helpers the route handlers share: scope, appends, the viewer-filtered lookups, the ledger reads.

Every id a command is given goes through ``confidentiality.require_visible`` first (ADR-0016): a
record the viewer may not read, one in another project, one of another type and one that does not
exist all answer ``RecordNotFoundError`` with the same text.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.auth.errors import ForbiddenError
from tl_core.ledger import AppendResult, NewEvent
from tl_core.services.commands import Command, CommandResult
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.workflow import TransitionWorkflow, handle_transition_workflow
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid

from tl_mod_route.errors import MSG_EVIDENCE_HIDDEN, MSG_SCOPE, MSG_UNKNOWN, RouteRuleError
from tl_mod_route.names import (
    FEED_NONE,
    STEP_HELD,
    STEP_RECORDED,
    SUBMISSION_TABLE,
    TRAVELER,
)
from tl_mod_route.readiness import TravelerRow, load_row

_AUTHOR_SQL = text(f"SELECT author FROM {SUBMISSION_TABLE} WHERE id = :id")
_VERSION_SQL = text("SELECT version FROM cur_core_record WHERE id = :id")
_STATUS_SQL = text("SELECT status FROM cur_core_record WHERE id = :id")
_RECORD_SQL = text("SELECT id, key, title, scope, type, voided FROM cur_core_record WHERE id = :id")
_FACTS_SQL = text(
    "SELECT event_id, stream_version, payload FROM events "
    "WHERE stream_id = :id AND event_type = :kind ORDER BY stream_version"
)
_HELD_SQL = text(
    "SELECT payload FROM events WHERE stream_id = :id AND event_type = :kind "
    "ORDER BY stream_version DESC"
)


@dataclass(frozen=True)
class RecordRef:
    id: str
    key: str | None
    title: str
    record_type: str


def require_project(cmd: Command) -> None:
    if not cmd.scope.startswith("project:"):
        raise RouteRuleError(MSG_SCOPE)


def correlated[C: Command](cmd: C) -> C:
    """``cmd`` with a correlation id, so every event of the command carries the same one."""
    if cmd.correlation_id is not None:
        return cmd
    return cmd.model_copy(update={"correlation_id": new_ulid()})


def version_of(uow: UnitOfWork, record_id: str) -> int:
    found = uow.conn().execute(_VERSION_SQL, {"id": record_id}).scalar_one_or_none()
    if found is None:
        raise LookupError(f"no record {record_id!r}")
    return int(found)


def record_state(conn: Connection, record_id: str, initial: str) -> str:
    found = conn.execute(_STATUS_SQL, {"id": record_id}).scalar_one_or_none()
    return initial if found is None else str(found)


def append(
    uow: UnitOfWork, cmd: Command, stream_id: str, stream_type: str, events: list[NewEvent]
) -> AppendResult:
    """Append ``events`` to a stream at its current version."""
    return uow.append(
        stream_id=stream_id,
        stream_type=stream_type,
        scope=cmd.scope,
        expected_version=version_of(uow, stream_id),
        events=events,
        actor=cmd.actor,
        source=cmd.source,
        correlation_id=cmd.correlation_id or new_ulid(),
        causation_id=cmd.causation_id,
    )


def silent(payload: dict[str, object]) -> dict[str, object]:
    """``payload`` with the feed policy of the events that make no card."""
    return {**payload, "feed_policy": FEED_NONE}


def load_record(
    uow: UnitOfWork, scope: str, record_id: str, record_types: Collection[str] | None = None
) -> RecordRef:
    """The record ``record_id`` in ``scope`` (of one of ``record_types`` when given);
    ``RecordNotFoundError`` (one text) when it is hidden, absent, in another project, voided or of
    another type."""
    conn = uow.conn()
    try:
        confidentiality.require_visible(conn, record_id)
    except RecordNotFoundError:
        raise RecordNotFoundError(MSG_UNKNOWN) from None
    row = conn.execute(_RECORD_SQL, {"id": record_id}).first()
    if (
        row is None
        or row.scope != scope
        or bool(row.voided)
        or (record_types is not None and row.type not in record_types)
    ):
        raise RecordNotFoundError(MSG_UNKNOWN)
    return RecordRef(
        id=str(row.id),
        key=None if row.key is None else str(row.key),
        title=str(row.title),
        record_type=str(row.type),
    )


def load_traveler(uow: UnitOfWork, scope: str, traveler_id: str) -> TravelerRow:
    """The traveler in ``scope``, read as the current viewer; one text for hidden, absent, voided
    and another project's."""
    load_record(uow, scope, traveler_id, (TRAVELER,))
    row = load_row(uow.conn(), traveler_id)
    if row is None or row.scope != scope:
        raise RecordNotFoundError(MSG_UNKNOWN)
    return row


def move(uow: UnitOfWork, cmd: Command, record_id: str, transition: str) -> CommandResult:
    """Run workflow transition ``transition`` of a record as the module (no roles guard)."""
    return handle_transition_workflow(
        uow,
        TransitionWorkflow(
            actor=cmd.actor,
            source=cmd.source,
            scope=cmd.scope,
            correlation_id=cmd.correlation_id,
            causation_id=cmd.causation_id,
            stream_id=record_id,
            expected_version=version_of(uow, record_id),
            transition=transition,
            reason=None,
        ),
        by_module=True,
    )


# --- the ledger, read for who did what (never the projection cache alone) -----------------------


@dataclass(frozen=True)
class Fact:
    """One ``Step.Recorded`` event as the ledger holds it."""

    event_id: str
    version: int
    step_key: str
    attempt: int
    recorded_by: str
    proposer: str | None
    quantity: str | None
    lot_ids: frozenset[str]
    assignment_id: str | None
    done_at: str | None = None
    submission_id: str | None = None
    file_ids: tuple[str, ...] = ()


def _payload(value: Any) -> dict[str, Any]:
    parsed = json.loads(value) if isinstance(value, str | bytes) else value
    return dict(parsed)


def facts_of(conn: Connection, traveler_id: str) -> list[Fact]:
    """Every ``Step.Recorded`` event of the traveler's stream, oldest first."""
    found: list[Fact] = []
    for row in conn.execute(_FACTS_SQL, {"id": traveler_id, "kind": STEP_RECORDED}).mappings():
        payload = _payload(row["payload"])
        evidence = payload.get("evidence") or {}
        proposal = payload.get("proposal") or {}
        found.append(
            Fact(
                event_id=str(row["event_id"]),
                version=int(row["stream_version"]),
                step_key=str(payload["step_key"]),
                attempt=int(payload["attempt"]),
                recorded_by=str(payload["recorded_by"]),
                proposer=None if not proposal else str(proposal.get("proposer") or "") or None,
                quantity=None if payload.get("quantity") is None else str(payload["quantity"]),
                lot_ids=frozenset(str(i) for i in evidence.get("lot_ids") or ()),
                assignment_id=payload.get("assignment_id"),
                done_at=None if payload.get("done_at") is None else str(payload["done_at"]),
                submission_id=evidence.get("submission_id"),
                file_ids=tuple(str(i) for i in evidence.get("file_ids") or ()),
            )
        )
    return found


def attempt_facts(facts: Sequence[Fact], step_key: str, attempt: int) -> list[Fact]:
    return [f for f in facts if f.step_key == step_key and f.attempt == attempt]


def doer_set(facts: Sequence[Fact], step_key: str, attempt: int) -> set[str]:
    """The doers of an attempt: every ``recorded_by`` of its facts and the proposer of each fact
    an accepted proposal wrote. Read from the ledger events, never from the body."""
    doers: set[str] = set()
    for fact in attempt_facts(facts, step_key, attempt):
        doers.add(fact.recorded_by)
        if fact.proposer is not None:
            doers.add(fact.proposer)
    return doers


def sheet_authors(conn: Connection, facts: Sequence[Fact], *, must_read: bool) -> set[str]:
    """The authors of the check sheets ``facts`` name: doers too (ADR-0090 d6). The author of a
    sheet hidden from the viewer is never read: ``must_read`` (a confirm, a waiver) such a sheet
    refuses the act, as its author may be the actor; a refusal stays free."""
    authors: set[str] = set()
    for sheet in {f.submission_id for f in facts if f.submission_id}:
        if not confidentiality.is_hidden(conn, sheet):
            authors.add(str(conn.execute(_AUTHOR_SQL, {"id": sheet}).scalar_one_or_none()))
        elif must_read:
            raise ForbiddenError(MSG_EVIDENCE_HIDDEN)
    return authors


def same_quantity(first: str | None, other: str | None) -> bool:
    if first is None or other is None:
        return first is other
    try:
        return Decimal(first) == Decimal(other)
    except InvalidOperation:
        return first == other


def last_holder(conn: Connection, traveler_id: str, step_key: str, attempt: int) -> str | None:
    """Who held the attempt, from the latest ``Step.Held`` event of the ledger."""
    for row in conn.execute(_HELD_SQL, {"id": traveler_id, "kind": STEP_HELD}).mappings():
        payload = _payload(row["payload"])
        if payload.get("step_key") == step_key and int(payload["attempt"]) == attempt:
            return str(payload["held_by"])
    return None
