"""The claim of a held upload into a signature answer (P2-SITEFORMS S9; Sec-18; ADR-0033 d7, d7a).

A ``signature`` answer is one file id of a PNG. The page draws it, sends it through the web upload
route (a held upload, kind ``photo``) and puts the **upload id** in the answer. ``SubmitForm`` turns
each such id into a file of the submission, in its own unit of work, and stores the **file id**:

1. the id is looked up as the submitter's own upload in this project (``PendingUploads.find``:
   unknown, another account's, another project's, expired, released and a made-up id all answer
   ``None``); a resubmitted returned form may instead keep a signature file already attached to this
   submission by an earlier claim;
2. the upload is kind ``photo``, at most ``MAX_SIGNATURE_BYTES``, and a PNG by its bytes;
3. the file is written as the module (``FileService`` with ``by_module``, no slot, the name
   ``signature-<8>.png``) on the submission, so it takes the submission's class and is read by
   whoever reads the submission; then the held row and object are released.

Every cause answers one text, ``MSG_SIGNATURE``; no id, size or type is named. A command handler has
no object store, so a caller says which file service and store to use for a block
(:func:`use_signature_store`); a caller that did not say (the JSON API, the terminal) gets the same
refusal, so a signature is a web answer and nothing else can name a file id (Sec-18). Any raise
rolls the whole unit back: nothing is written and the held upload stays.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

from tl_core import confidentiality
from tl_core.files.imagesig import HEAD_BYTES, sniff_image
from tl_core.files.queries import get_file
from tl_core.files.service import CompleteUpload, FileService, RegisterUpload
from tl_core.files.types import ObjectStore
from tl_core.files.uploads import KIND_PHOTO, PendingRow, PendingUploads
from tl_core.services.commands import Command
from tl_core.services.errors import UnknownFileError
from tl_core.uow import UnitOfWork
from tl_core.util import utcnow

from tl_mod_forms.errors import MSG_SIGNATURE, FormRuleError

MAX_SIGNATURE_BYTES: Final = 1024 * 1024
PNG: Final = "image/png"
NAME_PREFIX: Final = "signature-"
SIGNATURE_KIND: Final = "signature"
_PROJECT_PREFIX: Final = "project:"


@dataclass(frozen=True)
class SignatureStore:
    """The file service and object store that hold the files and the held uploads."""

    files: FileService
    store: ObjectStore
    clock: Callable[[], datetime] = utcnow


_STORE: ContextVar[SignatureStore | None] = ContextVar("tl_signature_store", default=None)


@contextmanager
def use_signature_store(
    files: FileService, store: ObjectStore, *, clock: Callable[[], datetime] = utcnow
) -> Iterator[None]:
    """Let ``SubmitForm`` claim signatures with this file service and store for a block."""
    token = _STORE.set(SignatureStore(files, store, clock))
    try:
        yield
    finally:
        _STORE.reset(token)


def signature_ids(fields: list[dict[str, Any]]) -> frozenset[str]:
    """The ids of the template's ``signature`` questions."""
    return frozenset(str(f["id"]) for f in fields if f.get("kind") == SIGNATURE_KIND)


def signature_name(row: PendingRow) -> str:
    return f"{NAME_PREFIX}{row.id[:8]}.png"


def _refuse() -> FormRuleError:
    return FormRuleError(MSG_SIGNATURE)


def _kept(uow: UnitOfWork, cmd: Command, submission_id: str, file_id: str) -> bool:
    """True when ``file_id`` is a signature file an earlier claim attached to this submission."""
    try:
        info = get_file(uow, cmd.scope, file_id)
    except UnknownFileError:
        return False
    return (
        info.record_id == submission_id
        and info.content_type == PNG
        and info.filename.startswith(NAME_PREFIX)
        and info.status != "rejected"
    )


def _png_by_bytes(held: PendingUploads, row: PendingRow) -> bool:
    with held.open(row) as data:
        return sniff_image(data.read(HEAD_BYTES)) == PNG


def _viewer(uow: UnitOfWork, actor: str) -> confidentiality.Viewer:
    current = confidentiality.current_viewer()
    if current.actor == actor:
        return current
    return confidentiality.viewer_for_actor(uow.conn(), actor)


def claim_signatures(
    uow: UnitOfWork,
    cmd: Command,
    *,
    submission_id: str,
    ids: frozenset[str],
    answers: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """``answers`` with each signature answer's upload id replaced by the id of the file made from
    it. ``submission_id`` is a record that exists (the draft the submit is of). ``FormRuleError``
    with ``MSG_SIGNATURE`` for any answer that is not claimable; the caller's unit rolls back."""
    wiring = _STORE.get()
    if wiring is None or not cmd.scope.startswith(_PROJECT_PREFIX):
        raise _refuse()
    project = cmd.scope.removeprefix(_PROJECT_PREFIX)
    held = PendingUploads(wiring.store, clock=wiring.clock)
    out: list[dict[str, Any]] = []
    with confidentiality.use_viewer(_viewer(uow, cmd.actor)):
        for answer in answers:
            if answer.get("q") not in ids:
                out.append(answer)
                continue
            value = answer.get("value")
            if not isinstance(value, str):
                raise _refuse()
            if _kept(uow, cmd, submission_id, value):
                out.append(answer)
                continue
            row = held.find(uow, actor=cmd.actor, project=project, upload_id=value)
            if (
                row is None
                or row.kind != KIND_PHOTO
                or row.media_type != PNG
                or row.size_bytes > MAX_SIGNATURE_BYTES
                or not _png_by_bytes(held, row)
            ):
                raise _refuse()
            ticket = wiring.files.register_upload(
                uow,
                RegisterUpload(
                    actor=cmd.actor,
                    source=cmd.source,
                    scope=cmd.scope,
                    record_id=submission_id,
                    slot=None,
                    filename=signature_name(row),
                    content_type=PNG,
                    size=row.size_bytes,
                    sha256=row.content_sha256,
                ),
                by_module=True,
            )
            with held.open(row) as data:
                made = wiring.files.complete_upload(
                    uow,
                    CompleteUpload(
                        actor=cmd.actor,
                        source=cmd.source,
                        scope=cmd.scope,
                        upload_id=ticket.upload_id,
                    ),
                    data,
                    by_module=True,
                )
            held.release(uow, [row.id])
            out.append({**answer, "value": made.file_id})
    return out
