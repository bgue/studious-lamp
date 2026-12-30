"""The held store of unattached web uploads (P2-VP2 S8; ADR-0033 decisions 7 and 7a).

A browser sends one image to the upload route; this store keeps its bytes under ``staging/p-<id>``
and one ``pending_upload`` row until a record claims it (``release``) or 24 hours pass (``sweep``).
Only the account and project that sent an upload can ``find`` it, and a row older than 24 hours is
not found even before a sweep. The table is operational (no event, never rebuilt); every statement
here is plain SQL with bound parameters, so SQLite and Postgres run the same text (AGENTS rule 5).

A ``snapshot`` (the viewer's picture of a place, ADR-0033 decision 7) is not stored as sent: the
caller runs ``prepare_snapshot`` first (size, signature and declared hash of the bytes sent, then
the server's re-encode, outside any transaction) and hands ``receive`` the ``Reencoded`` stream it
answers. ``receive`` then holds and hashes that copy; it refuses a snapshot given any other stream.

``receive`` order, each step cheaper than the next: the kind, the size and signature of the bytes
(streamed once into a spool, hashed on the way), the declared hash; then in the database (a) the
same bytes already held by this account for this project answer the first id and restart its clock,
counted against no bound, (b) the held bounds of the account across all projects, (c) the object
write and the row. A refusal is one ``UploadRefused`` with a fixed text that names no byte, hash,
count or path.

The ``ObjectStore`` Protocol has no delete: a store that offers ``delete(key)`` (the fs and s3
backends) is asked to remove an object, and one that does not keeps it under ``staging/`` for the
operator (``files/reconcile.py`` lists that prefix; it is not a content key and so never an orphan).
"""

from __future__ import annotations

import hashlib
import io
import math
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, BinaryIO, Protocol, cast, runtime_checkable

from sqlalchemy import Connection, Row, text
from sqlalchemy.exc import IntegrityError

from tl_core.files.imagesig import HEAD_BYTES, sniff_image
from tl_core.files.keys import check_key
from tl_core.files.types import ObjectStore
from tl_core.settings.resolver import value_of
from tl_core.uow import UnitOfWork
from tl_core.util import new_ulid, utcnow

HELD_FOR = timedelta(hours=24)
MAX_FILE_BYTES = 15 * 1024 * 1024
SWEEP_BATCH = 50  # expired rows of the calling account that one ``receive`` removes
STAGING_PREFIX = "staging/p-"
KIND_PHOTO = "photo"
KIND_SNAPSHOT = "snapshot"
SNAPSHOT_MAX_BYTES = 2 * 1024 * 1024  # a snapshot as sent, and as stored after the re-encode
SNAPSHOT_TYPES = frozenset({"image/png", "image/jpeg"})
SETTING_MAX_COUNT = "web.upload.held_max_count"
SETTING_MAX_BYTES = "web.upload.held_max_bytes"
SETTING_RATE = "web.upload.rate_per_10min"
RETRY_MIN_S = 1
RETRY_MAX_S = 3600
_CHUNK = 1024 * 1024
_SPOOL_IN_MEMORY = 1024 * 1024
_STAMP = "%Y-%m-%dT%H:%M:%S.%fZ"

#: The fixed text of each refusal: no byte, hash, count or path.
REFUSALS: dict[str, str] = {
    "too_large": "the file is too large",
    "empty": "the file is empty",
    "not_an_image": "the file is not a JPEG, PNG or WebP image",
    "hash_mismatch": "the file does not match its checksum",
    "kind_not_supported": "this kind of upload is not supported",
    "held_full": "too many uploads are waiting to be used; try again later",
    "snapshot_type": "a snapshot must be a PNG or JPEG image",
    "image_refused": "the picture could not be processed",
}

#: The server's re-encode of a snapshot: bytes in, bytes out; ``UploadRefused`` for a refusal.
Reencode = Callable[[bytes], bytes]


class UploadRefused(Exception):
    """An upload the store will not take. ``reason`` is a key of ``REFUSALS``."""

    def __init__(self, reason: str, retry_after: int | None = None) -> None:
        super().__init__(REFUSALS[reason])
        self.reason = reason
        self.retry_after = retry_after


class Reencoded(io.BytesIO):
    """The re-encoded copy of a snapshot, as ``PendingUploads.prepare_snapshot`` answers it.

    The only stream ``receive`` takes for kind ``snapshot``: raw bytes can never be held as one.
    """


@dataclass(frozen=True)
class PendingRow:
    """One held upload (the columns of ``pending_upload``; ``received_at`` is UTC)."""

    id: str
    project_id: str
    account_id: str
    content_sha256: str
    size_bytes: int
    media_type: str
    object_key: str
    kind: str
    received_at: datetime


@dataclass(frozen=True)
class Received:
    """What ``receive`` answers: the upload id and what the server made of the bytes."""

    upload_id: str
    sha256: str
    size: int
    media_type: str
    repeated: bool


@runtime_checkable
class _Deletable(Protocol):
    """A store that can remove an object (the fs and s3 backends; not part of ``ObjectStore``)."""

    def delete(self, key: str) -> None: ...


_COLUMNS = (
    "id, project_id, account_id, content_sha256, size_bytes, media_type, object_key, kind, "
    "received_at"
)
_BY_BYTES = text(
    f"SELECT {_COLUMNS} FROM pending_upload "
    "WHERE account_id = :account AND project_id = :project AND content_sha256 = :sha"
)
_HOLDS = text(
    "SELECT 1 FROM pending_upload WHERE account_id = :account AND project_id = :project "
    "AND content_sha256 = :sha AND kind = :kind AND received_at > :cutoff"
)
_BY_ID = text(
    f"SELECT {_COLUMNS} FROM pending_upload "
    "WHERE id = :id AND account_id = :account AND project_id = :project AND received_at > :cutoff"
)
_BY_ID_ANY = text(f"SELECT {_COLUMNS} FROM pending_upload WHERE id = :id")
_HELD = text(
    "SELECT COUNT(*) AS n, COALESCE(SUM(size_bytes), 0) AS total, MIN(received_at) AS oldest "
    "FROM pending_upload WHERE account_id = :account AND received_at > :cutoff"
)
_EXPIRED_OF = text(
    f"SELECT {_COLUMNS} FROM pending_upload "
    "WHERE account_id = :account AND received_at <= :cutoff ORDER BY received_at LIMIT :n"
)
_EXPIRED_ALL = text(
    f"SELECT {_COLUMNS} FROM pending_upload WHERE received_at <= :cutoff ORDER BY received_at"
)
_INSERT = text(
    "INSERT INTO pending_upload (id, project_id, account_id, content_sha256, size_bytes, "
    "media_type, object_key, kind, received_at) VALUES (:id, :project, :account, :sha, :size, "
    ":media_type, :object_key, :kind, :received_at)"
)
_RESTART = text("UPDATE pending_upload SET received_at = :at WHERE id = :id")
_DELETE = text("DELETE FROM pending_upload WHERE id = :id")


def rate_per_10min(uow: UnitOfWork) -> int:
    """Uploads one person may start in 10 minutes (``web.upload.rate_per_10min``), read now."""
    return int(value_of(uow.conn(), SETTING_RATE))


def stamp(at: datetime) -> str:
    """ISO-8601 UTC with microseconds and ``Z``: the form of ``received_at``, sortable as text."""
    return at.astimezone(UTC).strftime(_STAMP)


def _parse(value: str) -> datetime:
    return datetime.strptime(value, _STAMP).replace(tzinfo=UTC)


def _row(r: Row[Any]) -> PendingRow:
    return PendingRow(
        id=str(r.id),
        project_id=str(r.project_id),
        account_id=str(r.account_id),
        content_sha256=str(r.content_sha256),
        size_bytes=int(r.size_bytes),
        media_type=str(r.media_type),
        object_key=str(r.object_key),
        kind=str(r.kind),
        received_at=_parse(str(r.received_at)),
    )


def holds_unclaimed(
    conn: Connection, *, actor: str, project: str, sha256: str, now: datetime
) -> bool:
    """``actor`` holds an unclaimed photo of these bytes in ``project``, received within
    ``HELD_FOR`` of ``now`` (a snapshot is not a photo)."""
    params = {
        "account": actor,
        "project": project,
        "sha": sha256,
        "kind": KIND_PHOTO,
        "cutoff": stamp(now - HELD_FOR),
    }
    return conn.execute(_HOLDS, params).first() is not None


class PendingUploads:
    """Receive, find, open, release and sweep the unattached uploads of one object store."""

    def __init__(self, store: ObjectStore, *, clock: Callable[[], datetime] = utcnow) -> None:
        self._store = store
        self._clock = clock

    # --- receive ------------------------------------------------------------------------------

    def receive(
        self,
        uow: UnitOfWork,
        *,
        actor: str,
        project: str,
        source: BinaryIO,
        declared_sha256: str | None = None,
        kind: str = KIND_PHOTO,
    ) -> Received:
        """Take one upload from ``source`` for ``actor`` in ``project``; see the module docstring.

        Raises ``UploadRefused``. Nothing is stored for a refusal (the caller's transaction may
        still commit the sweep of the account's expired rows that came first).
        """
        if kind == KIND_SNAPSHOT and isinstance(source, Reencoded):
            limit, allowed = SNAPSHOT_MAX_BYTES, SNAPSHOT_TYPES
        elif kind == KIND_PHOTO:
            limit, allowed = MAX_FILE_BYTES, None
        else:  # a snapshot that was not re-encoded, or a kind there is none of
            raise UploadRefused("kind_not_supported")
        with tempfile.SpooledTemporaryFile(max_size=_SPOOL_IN_MEMORY) as raw:
            spool = cast(BinaryIO, raw)
            sha, size, media_type = self._spool(source, spool, declared_sha256, limit, allowed)
            conn = uow.conn()
            now = self._clock()
            self._sweep_account(conn, actor, now)
            repeated = self._repeat(conn, actor, project, sha, now)
            if repeated is not None:
                return Received(repeated.id, sha, repeated.size_bytes, repeated.media_type, True)
            self._check_held(conn, actor, size, now)
            upload_id = new_ulid()
            key = check_key(f"{STAGING_PREFIX}{upload_id}")
            spool.seek(0)
            self._store.put(key, spool, size=size, sha256=sha, content_type=media_type)
            params = {
                "id": upload_id,
                "project": project,
                "account": actor,
                "sha": sha,
                "size": size,
                "media_type": media_type,
                "object_key": key,
                "kind": kind,
                "received_at": stamp(now),
            }
            try:
                with conn.begin_nested():
                    conn.execute(_INSERT, params)
            except IntegrityError:
                # another request of this account stored the same bytes first: answer as a repeat
                self._remove_object(key)
                repeated = self._repeat(conn, actor, project, sha, now)
                if repeated is None:
                    raise
                return Received(repeated.id, sha, repeated.size_bytes, repeated.media_type, True)
            return Received(upload_id, sha, size, media_type, False)

    @staticmethod
    def prepare_snapshot(
        source: BinaryIO, *, declared_sha256: str | None, reencode: Reencode
    ) -> Reencoded:
        """The re-encoded copy of a snapshot sent as ``source``, for ``receive(kind="snapshot")``.

        Checks the bytes as sent (at most ``SNAPSHOT_MAX_BYTES``, a PNG or JPEG signature, the
        declared hash), then runs ``reencode`` and checks its answer the same way. It touches no
        database, so the caller runs it before opening a unit of work: the re-encode may take
        seconds. Raises ``UploadRefused``.
        """
        sent = io.BytesIO()
        PendingUploads._spool(source, sent, declared_sha256, SNAPSHOT_MAX_BYTES, SNAPSHOT_TYPES)
        made = reencode(sent.getvalue())
        if len(made) > SNAPSHOT_MAX_BYTES:
            raise UploadRefused("too_large")
        copy = Reencoded(made)
        return copy

    @staticmethod
    def _spool(
        source: BinaryIO,
        spool: BinaryIO,
        declared_sha256: str | None,
        max_bytes: int = MAX_FILE_BYTES,
        allowed: frozenset[str] | None = None,
    ) -> tuple[str, int, str]:
        """Copy ``source`` into ``spool`` once, counting, hashing and keeping the head.

        ``allowed`` narrows the media types (a snapshot is a PNG or a JPEG); the others are
        ``snapshot_type``, and bytes that are no image at all stay ``not_an_image``.
        """
        hasher = hashlib.sha256()
        size = 0
        head = b""
        while chunk := source.read(_CHUNK):
            if size == 0:
                head = chunk[:HEAD_BYTES]
            elif len(head) < HEAD_BYTES:
                head += chunk[: HEAD_BYTES - len(head)]
            size += len(chunk)
            if size > max_bytes:
                raise UploadRefused("too_large")
            hasher.update(chunk)
            spool.write(chunk)
        if size == 0:
            raise UploadRefused("empty")
        media_type = sniff_image(head)
        if media_type is None:
            raise UploadRefused("not_an_image")
        if allowed is not None and media_type not in allowed:
            raise UploadRefused("snapshot_type")
        sha = hasher.hexdigest()
        if declared_sha256 is not None and declared_sha256.strip().lower() != sha:
            raise UploadRefused("hash_mismatch")
        return sha, size, media_type

    def _repeat(
        self, conn: Connection, actor: str, project: str, sha: str, now: datetime
    ) -> PendingRow | None:
        """The row of these bytes held by this account for this project, its clock restarted.

        A row that has passed 24 hours is removed (with its object) and is no repeat.
        """
        found = conn.execute(_BY_BYTES, {"account": actor, "project": project, "sha": sha}).first()
        if found is None:
            return None
        row = _row(found)
        if row.received_at <= now - HELD_FOR:
            conn.execute(_DELETE, {"id": row.id})
            self._remove_object(row.object_key)
            return None
        conn.execute(_RESTART, {"at": stamp(now), "id": row.id})
        return row

    def _check_held(self, conn: Connection, actor: str, size: int, now: datetime) -> None:
        """Refuse ``held_full`` when the new file would take the account over a held bound."""
        max_count = int(value_of(conn, SETTING_MAX_COUNT))
        max_bytes = int(value_of(conn, SETTING_MAX_BYTES))
        held = conn.execute(_HELD, {"account": actor, "cutoff": stamp(now - HELD_FOR)}).one()
        if int(held.n) + 1 <= max_count and int(held.total) + size <= max_bytes:
            return
        wait = RETRY_MIN_S
        if held.oldest is not None:
            left = (_parse(str(held.oldest)) + HELD_FOR - now).total_seconds()
            wait = min(max(math.ceil(left), RETRY_MIN_S), RETRY_MAX_S)
        raise UploadRefused("held_full", retry_after=wait)

    # --- find, open, release, sweep -----------------------------------------------------------

    def find(
        self, uow: UnitOfWork, *, actor: str, project: str, upload_id: str
    ) -> PendingRow | None:
        """The upload ``upload_id`` of ``actor`` in ``project`` while it is younger than 24 hours.

        Unknown, another account's, another project's and expired all answer ``None``.
        """
        cutoff = stamp(self._clock() - HELD_FOR)
        found = (
            uow.conn()
            .execute(
                _BY_ID, {"id": upload_id, "account": actor, "project": project, "cutoff": cutoff}
            )
            .first()
        )
        return None if found is None else _row(found)

    def open(self, row: PendingRow) -> BinaryIO:
        """The bytes of a found upload, for reading. The caller closes the stream."""
        return self._store.get(row.object_key)

    def release(self, uow: UnitOfWork, upload_ids: Sequence[str]) -> int:
        """Delete these rows and their objects (an attached upload, or one freed whole)."""
        conn = uow.conn()
        removed = 0
        for upload_id in upload_ids:
            found = conn.execute(_BY_ID_ANY, {"id": upload_id}).first()
            if found is None:
                continue
            conn.execute(_DELETE, {"id": upload_id})
            self._remove_object(_row(found).object_key)
            removed += 1
        return removed

    def sweep(self, uow: UnitOfWork, *, older_than: timedelta = HELD_FOR) -> int:
        """Delete every row that is ``older_than`` (default 24 hours) and its object."""
        conn = uow.conn()
        cutoff = stamp(self._clock() - older_than)
        rows = [_row(r) for r in conn.execute(_EXPIRED_ALL, {"cutoff": cutoff})]
        for row in rows:
            conn.execute(_DELETE, {"id": row.id})
            self._remove_object(row.object_key)
        return len(rows)

    def _sweep_account(self, conn: Connection, actor: str, now: datetime) -> None:
        """Delete up to ``SWEEP_BATCH`` expired rows of ``actor``, so a bound counts live rows."""
        params = {"account": actor, "cutoff": stamp(now - HELD_FOR), "n": SWEEP_BATCH}
        for row in [_row(r) for r in conn.execute(_EXPIRED_OF, params)]:
            conn.execute(_DELETE, {"id": row.id})
            self._remove_object(row.object_key)

    def _remove_object(self, key: str) -> None:
        """Ask the store to delete ``key``; a store without ``delete`` keeps it for the operator."""
        if isinstance(self._store, _Deletable):
            self._store.delete(key)
