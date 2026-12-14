"""Where a snapshot joins a viewpoint, in the unit of work of the command (P2-MOD3 S2).

``CreateFromFragment`` and ``AttachView`` take a ``snapshot_upload_id``: the id the web upload route
answered for a snapshot, which the server has already re-encoded (``tl_api.preview.snapshot``) and
holds like a photo (``tl_core.files.uploads``). ``attach_snapshot`` finds that held upload as the
same account in the same project with kind ``snapshot``, writes it as a file of the new viewpoint
in slot ``snapshot`` (``schema/fixtures/files/models-viewpoint.yaml``) and releases the held row.
The file is never put on the target record, and it takes the class of its viewpoint, which is the
class of its model (ADR-0033 decision 7 and Sec rows S4, S7).

A command handler has the signature ``(uow, command)`` and no object store, so a process says once
which file service and object store hold its files: :func:`configure` (or :func:`use_files` for the
length of a block, in tests), the way the derivation pipeline does. A process that did not say
refuses a snapshot whole with ``SNAPSHOT_NOT_AVAILABLE`` and writes nothing.

An upload that is unknown, removed, expired, of another account or project, or not a snapshot is
refused whole with ``UploadMissingError`` (reason ``upload_missing``): the raise rolls back the
caller's unit, so the record, the xref and the viewpoint are not written and the held row stays.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Final

from tl_core.files.photo_attach import UPLOAD_MISSING
from tl_core.files.service import CompleteUpload, FileService, RegisterUpload
from tl_core.files.types import ObjectStore
from tl_core.files.uploads import KIND_SNAPSHOT, PendingRow, PendingUploads
from tl_core.services.commands import Command
from tl_core.uow import UnitOfWork

from tl_mod_models.errors import ModelsRuleError

SNAPSHOT_NOT_AVAILABLE: Final = "a snapshot cannot be attached to a viewpoint yet"
SLOT: Final = "snapshot"
EXTENSIONS: Final = {"image/png": "png", "image/jpeg": "jpg"}
_PROJECT_PREFIX: Final = "project:"


class UploadMissingError(ModelsRuleError):
    """The snapshot the command names is not available to this person: the unit is refused whole.

    The text is that of a photo's ``upload_missing`` (``tl_core.files.photo_attach``); it names
    nothing of the upload, so an unknown id, another account's and a removed one answer alike.
    """

    reason = "upload_missing"

    def __init__(self) -> None:
        super().__init__(UPLOAD_MISSING)


@dataclass(frozen=True)
class _Wiring:
    files: FileService
    store: ObjectStore


_lock = threading.Lock()
_wiring: _Wiring | None = None


def configure(files: FileService | None, store: ObjectStore | None) -> None:
    """Set (or clear, with ``None``) the file service and the object store of the held uploads."""
    global _wiring
    with _lock:
        _wiring = None if files is None or store is None else _Wiring(files, store)


@contextmanager
def use_files(files: FileService, store: ObjectStore) -> Iterator[None]:
    """Use this file service and store for the length of a block (tests)."""
    global _wiring
    with _lock:
        before = _wiring
        _wiring = _Wiring(files, store)
    try:
        yield
    finally:
        with _lock:
            _wiring = before


def snapshot_name(row: PendingRow) -> str:
    """``snapshot-<first 8 of the upload id>.<png|jpg>``: the name of an attached snapshot."""
    return f"snapshot-{row.id[:8]}.{EXTENSIONS.get(row.media_type, 'bin')}"


def attach_snapshot(uow: UnitOfWork, ctx: Command, viewpoint_id: str, upload_id: str) -> None:
    """Attach the uploaded snapshot ``upload_id`` to the viewpoint ``viewpoint_id``, then release
    the held row. Raises ``UploadMissingError``; the caller's unit of work rolls back."""
    wiring = _wiring
    if wiring is None:
        raise ModelsRuleError(SNAPSHOT_NOT_AVAILABLE)
    if not ctx.scope.startswith(_PROJECT_PREFIX):
        raise UploadMissingError
    held = PendingUploads(wiring.store)
    row = held.find(
        uow,
        actor=ctx.actor,
        project=ctx.scope.removeprefix(_PROJECT_PREFIX),
        upload_id=upload_id,
    )
    if row is None or row.kind != KIND_SNAPSHOT:
        raise UploadMissingError
    ticket = wiring.files.register_upload(
        uow,
        RegisterUpload(
            actor=ctx.actor,
            source=ctx.source,
            scope=ctx.scope,
            record_id=viewpoint_id,
            slot=SLOT,
            filename=snapshot_name(row),
            content_type=row.media_type,
            size=row.size_bytes,
            sha256=row.content_sha256,
        ),
        by_module=True,
    )
    with held.open(row) as data:
        wiring.files.complete_upload(
            uow,
            CompleteUpload(
                actor=ctx.actor, source=ctx.source, scope=ctx.scope, upload_id=ticket.upload_id
            ),
            data,
            by_module=True,
        )
    held.release(uow, [row.id])
