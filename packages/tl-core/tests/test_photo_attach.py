"""Photos attached in the create's own unit of work (P2-VP2 S9): ``photo_hooks``, ``free_uploads``.

The hooks are driven here the way ``run_command`` drives them: ``before``, the create, ``after``,
all inside one unit of work, so a raise rolls everything back.
"""

from __future__ import annotations

import hashlib
import io
from collections.abc import Callable, Iterator
from typing import Any, BinaryIO

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core.confidentiality import Viewer, use_viewer
from tl_core.files import ObjectNotFound
from tl_core.files.photo_attach import (
    UPLOAD_MISSING,
    UploadMissing,
    free_uploads,
    photo_hooks,
    photo_name,
)
from tl_core.files.queries import list_files
from tl_core.files.service import FileService
from tl_core.files.types import object_key
from tl_core.files.uploads import PendingUploads, Reencoded
from tl_core.services.commands import CreateRecord
from tl_core.services.errors import SlotFullError
from tl_core.services.records import handle_create_record

ALICE, BOB = "user:alice", "user:bob"
PROJECT = "P123"
SCOPE = f"project:{PROJECT}"
JPEG_HEAD = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01"
PNG_HEAD = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"


def jpeg(n: int) -> bytes:
    return (JPEG_HEAD + b"%08d" % n).ljust(80, b"x")


def png(n: int) -> bytes:
    return (PNG_HEAD + b"%08d" % n).ljust(80, b"x")


class Store:
    """One fake store for the held uploads and the attached content."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, data: BinaryIO, *, size: int, sha256: str, content_type: str) -> None:
        body = data.read()
        assert len(body) == size and hashlib.sha256(body).hexdigest() == sha256
        self.objects.setdefault(key, body)

    def get(self, key: str) -> BinaryIO:
        try:
            return io.BytesIO(self.objects[key])
        except KeyError:
            raise ObjectNotFound(key) from None

    def exists(self, key: str) -> bool:
        return key in self.objects

    def presign_put(self, key: str, *, expires_s: int) -> str:
        return f"fake://put/{key}"

    def presign_get(self, key: str, *, expires_s: int) -> str:
        return f"fake://get/{key}"

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)


class Env:
    def __init__(self, db: DbTarget, *, scan_inline: bool = True) -> None:
        self.db = db
        self.store = Store()
        self.files = FileService(self.store, secret=b"s", scan_inline=scan_inline)
        self.held = PendingUploads(self.store)

    def receive(self, body: bytes, *, actor: str = ALICE, project: str = PROJECT) -> str:
        with open_uow(self.db) as uow:
            return self.held.receive(
                uow, actor=actor, project=project, source=io.BytesIO(body)
            ).upload_id

    def receive_snapshot(self, body: bytes, *, actor: str = ALICE) -> str:
        with open_uow(self.db) as uow:
            return self.held.receive(
                uow, actor=actor, project=PROJECT, source=Reencoded(body), kind="snapshot"
            ).upload_id

    def pending(self) -> list[str]:
        with open_uow(self.db, readonly=True) as uow:
            return [
                str(r[0])
                for r in uow.conn().execute(text("SELECT id FROM pending_upload ORDER BY id"))
            ]

    def count(self, table: str) -> int:
        with open_uow(self.db, readonly=True) as uow:
            return int(uow.conn().execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one())

    def create(
        self, ids: list[str], *, record_type: str = "quality.PunchItem", actor: str = ALICE,
        command_name: str = "RaisePunchItem", **hooks_args: Any,
    ) -> str:  # fmt: skip
        """One unit of work: before, the create, after. Returns the new record's id."""
        command = CreateRecord(
            actor=actor,
            source="test",
            scope=SCOPE,
            record_type="core.Record",
            title="P-1",
            key="P-1",
        )
        hooks = photo_hooks(
            self.files, self.store, command_name=command_name, actor=actor, source="test",
            project=PROJECT, upload_ids=ids, **hooks_args,
        )  # fmt: skip
        with open_uow(self.db) as uow:
            hooks.before(uow, command)
            result = handle_create_record(uow, command)
            uow.conn().execute(  # the module types are not installed here: retype the row
                text("UPDATE cur_core_record SET type = :t WHERE id = :id"),
                {"t": record_type, "id": result.stream_id},
            )
            hooks.after(uow, result)
        return result.stream_id

    def attached(self, record_id: str) -> list[Any]:
        with open_uow(self.db, readonly=True) as uow:
            return list_files(uow, SCOPE, record_id, slot="photo")


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


@pytest.fixture(autouse=True)
def _viewer() -> Iterator[None]:
    with use_viewer(Viewer(actor=ALICE, level=1, account=ALICE)):
        yield


@pytest.mark.parametrize("scan_inline", [True, False])
def test_attach_streams_the_stored_bytes_names_the_file_and_releases_the_rows(
    db: DbTarget, scan_inline: bool
) -> None:
    env = Env(db, scan_inline=scan_inline)
    bodies = [jpeg(1), png(2), jpeg(3)]
    ids = [env.receive(b) for b in bodies]
    record = env.create(ids)
    got = {f.filename: f for f in env.attached(record)}
    want = {
        f"photo-{i[:8]}.{ext}": b
        for i, b, ext in zip(ids, bodies, ("jpg", "png", "jpg"), strict=True)
    }
    assert set(got) == set(want)
    for name, body in want.items():
        assert got[name].sha256 == hashlib.sha256(body).hexdigest()
        assert env.store.objects[object_key(got[name].sha256)] == body  # the bytes, not a stub
    assert {f.status for f in got.values()} == {"available" if scan_inline else "quarantined"}
    assert env.pending() == []  # released
    assert not [k for k in env.store.objects if k.startswith("staging/p-")]  # and their objects


def test_zero_uploads_attach_nothing(db: DbTarget) -> None:
    env = Env(db)
    record = env.create([])
    assert env.attached(record) == [] and env.count("cur_core_record") == 1


def test_a_repeated_id_counts_once(db: DbTarget) -> None:
    env = Env(db)
    one = env.receive(jpeg(1))
    record = env.create([one, one])
    assert len(env.attached(record)) == 1


def test_the_file_name_is_the_first_eight_of_the_id_and_the_type(db: DbTarget) -> None:
    env = Env(db)
    upload_id = env.receive(png(1))
    with open_uow(db, readonly=True) as uow:
        row = env.held.find(uow, actor=ALICE, project=PROJECT, upload_id=upload_id)
    assert row is not None
    assert photo_name(row) == f"photo-{upload_id[:8]}.png"


@pytest.mark.parametrize("scan_inline", [True, False])
def test_an_eleventh_photo_is_refused_slot_full_with_the_scan_on_and_off(
    db: DbTarget, scan_inline: bool
) -> None:
    env = Env(db, scan_inline=scan_inline)
    ids = [env.receive(jpeg(n)) for n in range(11)]
    with pytest.raises(SlotFullError, match=r"^slot 'photo' holds at most 10 files$"):
        env.create(ids)
    # the whole unit rolled back: no record, no file, the held rows are still there
    assert env.count("cur_core_record") == 0 and env.count("cur_files") == 0
    assert sorted(env.pending()) == sorted(ids)


def test_ten_photos_attach(db: DbTarget) -> None:
    env = Env(db)
    ids = [env.receive(jpeg(n)) for n in range(10)]
    assert len(env.attached(env.create(ids))) == 10 and env.pending() == []


def test_a_failure_in_the_attach_step_leaves_no_record_and_no_file_and_keeps_the_rows(
    db: DbTarget,
) -> None:
    env = Env(db)
    ids = [env.receive(jpeg(n)) for n in range(3)]
    # the third photo is not a slot-accepted type: the attach fails after two were attached
    with open_uow(db) as uow:
        uow.conn().execute(
            text("UPDATE pending_upload SET media_type = 'image/gif' WHERE id = :id"),
            {"id": ids[2]},
        )
    with pytest.raises(Exception, match="image/gif"):
        env.create(ids)
    assert env.count("cur_core_record") == 0 and env.count("cur_files") == 0
    assert sorted(env.pending()) == sorted(ids)
    assert all(f"staging/p-{i}" in env.store.objects for i in ids)  # the held bytes are kept


# --- before: the uploads and the window ----------------------------------------------------------


def test_an_unknown_upload_is_upload_missing_and_writes_nothing(db: DbTarget) -> None:
    env = Env(db)
    kept = env.receive(jpeg(1))
    with pytest.raises(UploadMissing, match=f"^{UPLOAD_MISSING}$"):
        env.create([kept, "01J9Z6Q4W3X2Y1V0T9S8R7Q6AA"])
    assert env.count("cur_core_record") == 0 and env.pending() == [kept]


def test_another_accounts_upload_is_upload_missing(db: DbTarget) -> None:
    env = Env(db)
    bobs = env.receive(jpeg(1), actor=BOB)
    with pytest.raises(UploadMissing):
        env.create([bobs])
    assert env.pending() == [bobs] and env.count("cur_core_record") == 0


def test_another_projects_upload_is_upload_missing(db: DbTarget) -> None:
    env = Env(db)
    elsewhere = env.receive(jpeg(1), project="P999")
    with pytest.raises(UploadMissing):
        env.create([elsewhere])


def test_the_text_names_no_id(db: DbTarget) -> None:
    env = Env(db)
    with pytest.raises(UploadMissing) as caught:
        env.create(["01J9Z6Q4W3X2Y1V0T9S8R7Q6AA"])
    assert "01J9" not in str(caught.value)


# --- free_uploads ---------------------------------------------------------------------------------


def test_free_uploads_frees_only_this_accounts_uploads_in_this_project(db: DbTarget) -> None:
    env = Env(db)
    mine = [env.receive(jpeg(1)), env.receive(jpeg(2))]
    bobs = env.receive(jpeg(3), actor=BOB)
    freed = free_uploads(
        lambda ro: open_uow(db, readonly=ro), env.store,
        actor=ALICE, project=PROJECT, upload_ids=[*mine, bobs, "01J9Z6Q4W3X2Y1V0T9S8R7Q6AA"],
    )  # fmt: skip
    assert freed == 2 and env.pending() == [bobs]
    assert list(env.store.objects) == [f"staging/p-{bobs}"]


# --- a held snapshot is not a photo (Sec S7, ADR-0033 7a) ----------------------------------------


def _refusal(env: Env, upload_id: str) -> str:
    with pytest.raises(UploadMissing) as caught:
        env.create([upload_id])
    return f"{type(caught.value).__name__}|{caught.value.reason}|{caught.value}"


def test_a_held_snapshot_id_as_a_photo_is_refused_whole_and_stays_held(db: DbTarget) -> None:
    env = Env(db)
    snap = env.receive_snapshot(png(7))
    with pytest.raises(UploadMissing, match=f"^{UPLOAD_MISSING}$"):
        env.create([snap])
    # the whole unit rolled back: no record (so no file on a target), the held row is still there
    assert env.count("cur_core_record") == 0 and env.count("cur_files") == 0
    assert env.count("outbox_events") == 0
    assert env.pending() == [snap] and f"staging/p-{snap}" in env.store.objects
    # beside a good photo the create is still refused whole and the photo stays held too
    good = env.receive(jpeg(1))
    with pytest.raises(UploadMissing):
        env.create([good, snap])
    assert sorted(env.pending()) == sorted([good, snap]) and env.count("cur_files") == 0


def test_the_refusal_for_a_snapshot_id_equals_the_refusal_for_an_unknown_id(db: DbTarget) -> None:
    env = Env(db)
    snap = env.receive_snapshot(png(7))
    unknown = "01J9Z6Q4W3X2Y1V0T9S8R7Q6AA"
    got, want = _refusal(env, snap), _refusal(env, unknown)
    assert got == want and "snapshot" not in got and snap not in got


def test_the_photo_path_still_attaches_a_photo_beside_a_held_snapshot(db: DbTarget) -> None:
    env = Env(db)
    snap = env.receive_snapshot(png(7))
    photo = env.receive(jpeg(1))
    record = env.create([photo])
    assert len(env.attached(record)) == 1
    assert env.pending() == [snap]  # the snapshot was not touched


def test_free_uploads_does_not_free_a_snapshot(db: DbTarget) -> None:
    env = Env(db)
    snap = env.receive_snapshot(png(7))
    photo = env.receive(jpeg(1))
    freed = free_uploads(
        lambda ro: open_uow(db, readonly=ro), env.store,
        actor=ALICE, project=PROJECT, upload_ids=[snap, photo],
    )  # fmt: skip
    assert freed == 1 and env.pending() == [snap]
