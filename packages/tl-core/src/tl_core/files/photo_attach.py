"""Attach the uploaded photos of a create form in the create command's own unit of work.

P2-VP2 S9, ADR-0033 decision 3 step d and decision 7a. ``photo_hooks`` builds the two hooks
``tl_api.commands.run_command`` takes (``before(uow, command)`` and ``after(uow, result)``):

* ``before`` runs after the idempotency check (a replay never gets here: its uploads were released
  by the first delivery) and before the command: the late window, then every upload through
  ``PendingUploads.find`` (kind ``photo`` only); one that is unknown, a snapshot, another
  account's, another project's, expired or released is ``UploadMissing`` and the whole create is
  refused;
* ``after`` runs after the command and before the idempotency result is recorded: each photo is
  registered and completed on slot ``photo`` of the new record through ``FileService`` with its
  bytes streamed from the held store, then the held rows are released.

Any raise rolls back the unit: no record, no file row, the held rows stay. ``free_uploads`` is the
one thing done after a ``TooLate`` refusal, in a unit of its own.

``evidence_hooks`` (P2-RT2A U5) is for a command that names the file ids of an existing record
(``RecordStep``): ``before`` attaches, slotless, and puts the ids on the command; ``after`` releases
the held rows.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from tl_core.confidentiality import Viewer, use_viewer
from tl_core.files import photo_window
from tl_core.files.service import CompleteUpload, FileResult, FileService, RegisterUpload
from tl_core.files.types import ObjectStore
from tl_core.files.uploads import KIND_PHOTO, PendingRow, PendingUploads
from tl_core.services.commands import Command, CommandResult
from tl_core.uow import UnitOfWork

SLOT = "photo"
MAX_PHOTOS = 10
UPLOAD_MISSING = "One of the photos is no longer available. Add it again."
EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
Backend = Callable[[bool], Any]  # ``ctx.backend``: ``backend(readonly)`` is a unit-of-work manager


class UploadMissing(Exception):
    """An upload the create names is not available to this person: the create is refused whole."""

    reason = "upload_missing"

    def __init__(self) -> None:
        super().__init__(UPLOAD_MISSING)


def _find_photo(
    held: PendingUploads, uow: UnitOfWork, *, actor: str, project: str, upload_id: str
) -> PendingRow | None:
    """The held upload as the photo path sees it: a row of another kind (a snapshot) is not found,
    exactly as an unknown id is not (ADR-0033 7a: a snapshot is attached only by its own path)."""
    row = held.find(uow, actor=actor, project=project, upload_id=upload_id)
    return row if row is not None and row.kind == KIND_PHOTO else None


def photo_name(row: PendingRow) -> str:
    """``photo-<first 8 of the upload id>.<jpg|png|webp>``: the name of an attached photo."""
    return f"photo-{row.id[:8]}.{EXTENSIONS.get(row.media_type, 'bin')}"


@dataclass(frozen=True)
class PhotoHooks:
    """The two hooks of ``run_command`` for one create that carries uploads."""

    before: Callable[[UnitOfWork, Command], None]
    after: Callable[[UnitOfWork, CommandResult], None]


def _attach_one(
    files: FileService,
    held: PendingUploads,
    uow: UnitOfWork,
    row: PendingRow,
    *,
    actor: str,
    source: str,
    scope: str,
    record_id: str,
    slot: str | None,
) -> FileResult:
    """Register and complete one held upload on ``record_id``, as a module, from the held bytes."""
    ticket = files.register_upload(
        uow,
        RegisterUpload(
            actor=actor, source=source, scope=scope, record_id=record_id, slot=slot,
            filename=photo_name(row), content_type=row.media_type, size=row.size_bytes,
            sha256=row.content_sha256,
        ),
        by_module=True,
    )  # fmt: skip
    with held.open(row) as data:
        return files.complete_upload(
            uow,
            CompleteUpload(actor=actor, source=source, scope=scope, upload_id=ticket.upload_id),
            data,
            by_module=True,
        )


def evidence_hooks(
    files: FileService,
    store: ObjectStore,
    *,
    actor: str,
    source: str,
    project: str,
    record_id: str,
    upload_ids: Sequence[str],
    viewer: Viewer,
    attached: Callable[[Command, list[str]], None],
) -> PhotoHooks:
    """The hooks for a command by ``actor`` that cites photos of the existing ``record_id``.

    ``before`` runs ahead of the handler (never on a replay): every upload is found (kind photo,
    this account, this project; else ``UploadMissing``), attached to the record with no slot, and
    ``attached(command, file_ids)`` gets the ids without repeats. A file the scan rejects is
    ``UploadMissing``. ``after`` releases the held rows: release deletes the object, so never
    before the command has passed."""
    held = PendingUploads(store)
    ids = list(dict.fromkeys(upload_ids))

    def before(uow: UnitOfWork, command: Command) -> None:
        rows: list[PendingRow] = []
        for upload_id in ids:
            row = _find_photo(held, uow, actor=actor, project=project, upload_id=upload_id)
            if row is None:
                raise UploadMissing
            rows.append(row)
        file_ids: list[str] = []
        with use_viewer(viewer):
            for row in rows:
                made = _attach_one(
                    files, held, uow, row, actor=actor, source=source,
                    scope=f"project:{project}", record_id=record_id, slot=None,
                )  # fmt: skip
                if made.status == "rejected":
                    raise UploadMissing
                file_ids.append(made.file_id)
        attached(command, list(dict.fromkeys(file_ids)))

    def after(uow: UnitOfWork, result: CommandResult) -> None:
        held.release(uow, ids)

    return PhotoHooks(before=before, after=after)


def photo_hooks(
    files: FileService,
    store: ObjectStore,
    *,
    command_name: str,
    actor: str,
    source: str,
    project: str,
    upload_ids: Sequence[str],
    captured_at: datetime | None = None,
    viewer: Viewer | None = None,
) -> PhotoHooks:
    """The hooks for a create of ``command_name`` by ``actor`` in ``project`` that names
    ``upload_ids`` (a repeated id counts once). ``viewer`` is the person's, for the record reads
    of the attach."""
    held = PendingUploads(store)
    ids = list(dict.fromkeys(upload_ids))
    found: list[PendingRow] = []

    def before(uow: UnitOfWork, command: Command) -> None:
        photo_window.check_window(
            uow.conn(), command_name, captured_at=captured_at, uploads=len(ids)
        )
        found.clear()
        for upload_id in ids:
            row = _find_photo(held, uow, actor=actor, project=project, upload_id=upload_id)
            if row is None:
                raise UploadMissing
            found.append(row)

    def after(uow: UnitOfWork, result: CommandResult) -> None:
        scope = f"project:{project}"
        reading: AbstractContextManager[None] = (
            use_viewer(viewer) if viewer is not None else nullcontext()
        )
        with reading:
            for row in found:
                _attach_one(
                    files, held, uow, row, actor=actor, source=source, scope=scope,
                    record_id=result.stream_id, slot=SLOT,
                )  # fmt: skip
        held.release(uow, [row.id for row in found])

    return PhotoHooks(before=before, after=after)


def free_uploads(
    backend: Backend, store: ObjectStore, *, actor: str, project: str, upload_ids: Sequence[str]
) -> int:
    """Free the uploads a refused create names, in a unit of its own (the refusal rolled back the
    create's). Only this account's uploads in this project are found, so only those are freed."""
    held = PendingUploads(store)
    with backend(False) as uow:
        rows = [
            row
            for upload_id in dict.fromkeys(upload_ids)
            if (row := _find_photo(held, uow, actor=actor, project=project, upload_id=upload_id))
        ]
        return held.release(uow, [row.id for row in rows])
