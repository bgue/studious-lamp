"""``CertifyScheduleSnapshot``: a person signs that a published snapshot is the schedule of record.

One new record, ``schedule.Certification``, and one event, ``Certification.Made``; nothing is
appended to the snapshot or the schedule (a certification is an act about a snapshot, not a change
to it). A certification is never withdrawn: a newer certification of the same kind makes it past
(``certified_rules``). The kind is a word of the setting ``schedule.certification_kinds``
(project, then company, then platform). The time is not written here: the projector stamps it.

Who may run it: the holder of the access word ``schedule.certify`` (the document controller or the
admin; ADR-0015 section 7, ADR-0021), checked at the entry point. An agent never certifies. Every
refusal is fixed text and echoes neither a file's content nor the note.
"""

from __future__ import annotations

from pydantic import ConfigDict
from tl_core.ledger import NewEvent
from tl_core.services.commands import Command, CommandResult
from tl_core.services.records import create_module_record
from tl_core.settings.layers import project_of_scope
from tl_core.settings.resolver import value_of
from tl_core.text import MESSAGE, clean_text
from tl_core.uow import UnitOfWork

from tl_mod_schedule import limits, registry
from tl_mod_schedule.common import correlated
from tl_mod_schedule.errors import (
    InvalidScheduleError,
    ScheduleNotFoundError,
    SnapshotStateError,
)
from tl_mod_schedule.handlers.snapshots import load_snapshot
from tl_mod_schedule.names import (
    CERTIFICATION,
    CERTIFICATION_MADE,
    KIND_MAX,
    KINDS_MAX_WORDS,
    KINDS_SETTING,
    NOTE_MAX,
    PUBLISHED,
    SUPERSEDED,
    VALID,
)


class CertifyScheduleSnapshot(Command):
    """Certify a published snapshot as one kind of certification of its schedule."""

    model_config = ConfigDict(extra="forbid")

    snapshot_id: str
    kind: str
    note: str | None = None


def allowed_kinds(uow: UnitOfWork, scope: str) -> list[str]:
    """The words a certifier may pick in ``scope``: the first ``KINDS_MAX_WORDS`` of the effective
    setting. The definition cannot bound a list, so a longer one never blocks certifying and its
    extra words are not accepted."""
    value = value_of(uow.conn(), KINDS_SETTING, project=project_of_scope(scope))
    return [str(word) for word in list(value)[:KINDS_MAX_WORDS]]


def _kind(uow: UnitOfWork, cmd: CertifyScheduleSnapshot) -> str:
    allowed = allowed_kinds(uow, cmd.scope)
    refusal = InvalidScheduleError(f"kind must be one of: {', '.join(allowed)}")
    try:
        kind = clean_text(cmd.kind).lower()
    except ValueError:
        raise refusal from None
    if len(kind) > KIND_MAX:
        raise refusal
    if kind not in allowed:
        raise refusal
    return kind


def _note(note: str | None) -> str | None:
    if note is None:
        return None
    try:
        note = clean_text(note)
    except ValueError:
        raise InvalidScheduleError(MESSAGE) from None
    if len(note) > NOTE_MAX:
        raise InvalidScheduleError(f"note is longer than {NOTE_MAX} characters")
    return note.strip() or None


def handle_certify_schedule_snapshot(
    uow: UnitOfWork, cmd: CertifyScheduleSnapshot
) -> CommandResult:
    """Certify. Raises ``SnapshotNotFoundError`` (unknown, or of another project),
    ``SnapshotStateError`` (not Published or Superseded, or already the current certification of
    the kind), ``InvalidScheduleError`` (kind, note, or the cap)."""
    cmd = correlated(cmd)
    conn = uow.conn()
    snapshot = load_snapshot(uow, cmd, cmd.snapshot_id)
    if snapshot.state not in (PUBLISHED, SUPERSEDED):
        raise SnapshotStateError(
            f"snapshot {snapshot.key} is {snapshot.state}; "
            + (
                "publish it first"
                if snapshot.state == VALID
                else "only a Published or Superseded snapshot can be certified"
            )
        )
    kind = _kind(uow, cmd)
    note = _note(cmd.note)
    schedule = registry.get_schedule(conn, snapshot.schedule_id)
    if schedule is None:
        raise ScheduleNotFoundError(f"no schedule {snapshot.schedule_id!r}")
    held = registry.certifications_of(conn, schedule.id)
    latest = max((r for r in held if r.kind == kind), key=lambda r: r.number, default=None)
    if latest is not None and latest.snapshot_id == snapshot.id:
        raise SnapshotStateError(
            f"snapshot {snapshot.key} is already the current {kind} certification"
        )
    if len(held) >= limits.MAX_CERTIFICATIONS_PER_SCHEDULE:
        raise InvalidScheduleError(
            f"schedule {schedule.code} already has {limits.MAX_CERTIFICATIONS_PER_SCHEDULE} "
            "certifications"
        )
    number = registry.next_certification_number(conn, schedule.id)
    made = create_module_record(
        uow,
        cmd,
        record_type=CERTIFICATION,
        title=f"{schedule.title} certification {number}",
        key=f"{schedule.code}#C{number}",
        composed_key=True,
    )
    # The event names its record (the catalog requires ``record_id``); the record's id is made
    # inside ``create_module_record``, so the event is a second append on the same stream.
    done = uow.append(
        stream_id=made.stream_id,
        stream_type=CERTIFICATION,
        scope=cmd.scope,
        expected_version=made.version,
        events=[
            NewEvent(
                event_type=CERTIFICATION_MADE,
                payload={
                    "record_id": made.stream_id,
                    "schedule_id": schedule.id,
                    "snapshot_id": snapshot.id,
                    "snapshot_number": snapshot.number,
                    "number": number,
                    "kind": kind,
                    "note": note,
                    "data_date": snapshot.data_date,
                    "source_sha256": snapshot.source_sha256,
                    "typed_sha256": snapshot.typed_sha256,
                    "feed_policy": "none",
                },
            )
        ],
        actor=cmd.actor,
        source=cmd.source,
        correlation_id=cmd.correlation_id,
        causation_id=cmd.causation_id,
    )
    return CommandResult(
        stream_id=made.stream_id,
        key=made.key,
        version=done.new_version,
        events=[*made.events, *done.events],
    )
