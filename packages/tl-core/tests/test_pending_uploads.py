"""The held store of unattached web uploads (P2-VP2 S8): receive, repeat, bounds, find, sweep."""

from __future__ import annotations

import hashlib
import io
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Any, BinaryIO

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core.confidentiality import Viewer, use_viewer
from tl_core.files import ObjectNotFound
from tl_core.files.queries import list_files
from tl_core.files.service import CompleteUpload, FileService, RegisterUpload
from tl_core.files.uploads import (
    MAX_FILE_BYTES,
    REFUSALS,
    SNAPSHOT_MAX_BYTES,
    PendingUploads,
    Reencoded,
    UploadRefused,
)
from tl_core.services.commands import CreateRecord
from tl_core.services.errors import SlotFullError
from tl_core.services.records import handle_create_record
from tl_core.services.settings import ChangeSetting
from tl_core.services.settings import handle_change_setting as _handle_change_setting

handle_change_setting = partial(_handle_change_setting, check_writer=False)

ALICE, BOB = "user:alice", "user:bob"
P1, P2 = "P1", "P2"
MIB = 1024 * 1024
T0 = datetime(2026, 12, 9, 10, 0, 0, tzinfo=UTC)
JPEG_HEAD = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01"
COUNT_KEY, BYTES_KEY = "web.upload.held_max_count", "web.upload.held_max_bytes"


def jpeg(n: int, size: int = 64) -> bytes:
    """A distinct JPEG-looking body (the signature is all the store looks at)."""
    return (JPEG_HEAD + b"%08d" % n).ljust(size, b"x")


def png(n: int = 0) -> bytes:
    return (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"%08d" % n).ljust(64, b"x")


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


class Store:
    """A fake object store that can delete."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.puts = 0
        self.fail = False
        self.on_put: Callable[[], None] | None = None

    def put(self, key: str, data: BinaryIO, *, size: int, sha256: str, content_type: str) -> None:
        if self.fail:
            raise OSError("disk full")
        body = data.read()
        assert len(body) == size and hashlib.sha256(body).hexdigest() == sha256
        if self.on_put is not None:
            self.on_put()
        self.objects[key] = body
        self.puts += 1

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


class NoDeleteStore:
    """The same store without ``delete``: an object stays for the operator."""

    def __init__(self) -> None:
        self._inner = Store()
        self.objects = self._inner.objects

    def put(self, key: str, data: BinaryIO, *, size: int, sha256: str, content_type: str) -> None:
        self._inner.put(key, data, size=size, sha256=sha256, content_type=content_type)

    def get(self, key: str) -> BinaryIO:
        return self._inner.get(key)

    def exists(self, key: str) -> bool:
        return self._inner.exists(key)

    def presign_put(self, key: str, *, expires_s: int) -> str:
        return self._inner.presign_put(key, expires_s=expires_s)

    def presign_get(self, key: str, *, expires_s: int) -> str:
        return self._inner.presign_get(key, expires_s=expires_s)


class Env:
    def __init__(self, db: DbTarget, store: Any = None) -> None:
        self.db = db
        self.store = store or Store()
        self.clock = Clock()
        self.uploads = PendingUploads(self.store, clock=self.clock)

    def receive(
        self,
        body: bytes,
        *,
        actor: str = ALICE,
        project: str = P1,
        declared: str | None = None,
        kind: str = "photo",
    ) -> Any:
        with open_uow(self.db) as uow:
            return self.uploads.receive(
                uow,
                actor=actor,
                project=project,
                source=io.BytesIO(body),
                declared_sha256=declared,
                kind=kind,
            )

    def rows(self) -> list[Any]:
        with open_uow(self.db, readonly=True) as uow:
            return list(
                uow.conn().execute(
                    text("SELECT id, received_at, size_bytes FROM pending_upload ORDER BY id")
                )
            )

    def find(self, upload_id: str, *, actor: str = ALICE, project: str = P1) -> Any:
        with open_uow(self.db, readonly=True) as uow:
            return self.uploads.find(uow, actor=actor, project=project, upload_id=upload_id)

    def setting(self, key: str, value: int) -> None:
        with open_uow(self.db) as uow:
            handle_change_setting(
                uow,
                ChangeSetting(
                    actor="user:ada", source="test", scope="company", key=key, layer="company",
                    value=value, reason="test", accept_risk=True,
                ),
            )  # fmt: skip


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


@pytest.fixture
def env(db: DbTarget) -> Env:
    return Env(db)


def nothing_left(env: Env) -> None:
    assert env.rows() == [] and env.store.objects == {}


# --- receive ---------------------------------------------------------------------------------


def test_receive_stores_the_bytes_and_one_row(env: Env) -> None:
    body = jpeg(1)
    got = env.receive(body, declared=hashlib.sha256(body).hexdigest().upper())
    assert (got.sha256, got.size, got.media_type, got.repeated) == (
        hashlib.sha256(body).hexdigest(),
        len(body),
        "image/jpeg",
        False,
    )
    assert [r.id for r in env.rows()] == [got.upload_id]
    assert env.store.objects == {f"staging/p-{got.upload_id}": body}
    found = env.find(got.upload_id)
    assert found is not None and found.kind == "photo" and found.received_at == T0
    assert (found.project_id, found.account_id, found.object_key) == (
        P1,
        ALICE,
        f"staging/p-{got.upload_id}",
    )
    with env.uploads.open(found) as stream:
        assert stream.read() == body


def test_the_media_type_comes_from_the_bytes(env: Env) -> None:
    assert env.receive(png()).media_type == "image/png"


def test_the_same_bytes_again_answer_the_same_id_and_restart_the_clock(env: Env) -> None:
    first = env.receive(jpeg(1))
    env.clock.advance(hours=23)
    again = env.receive(jpeg(1))
    assert (again.upload_id, again.repeated) == (first.upload_id, True)
    assert len(env.rows()) == 1 and len(env.store.objects) == 1 and env.store.puts == 1
    env.clock.advance(hours=2)  # 25 h after the first, 2 h after the restart: still held
    found = env.find(first.upload_id)
    assert found is not None and found.received_at == T0 + timedelta(hours=23)


def test_other_account_or_project_gives_a_new_id(env: Env) -> None:
    first = env.receive(jpeg(1))
    other_account = env.receive(jpeg(1), actor=BOB)
    other_project = env.receive(jpeg(1), project=P2)
    ids = {first.upload_id, other_account.upload_id, other_project.upload_id}
    assert len(ids) == 3 and not other_account.repeated and not other_project.repeated
    assert len(env.rows()) == 3 and len(env.store.objects) == 3


def test_a_repeat_after_24_hours_is_a_new_upload(env: Env) -> None:
    first = env.receive(jpeg(1))
    env.clock.advance(hours=24)
    again = env.receive(jpeg(1))
    assert again.upload_id != first.upload_id and again.repeated is False
    assert [r.id for r in env.rows()] == [again.upload_id]
    assert list(env.store.objects) == [f"staging/p-{again.upload_id}"]


# --- the bounds ------------------------------------------------------------------------------


def test_the_count_bound_passes_at_the_bound_and_refuses_one_over(env: Env) -> None:
    env.setting(COUNT_KEY, 2)
    env.receive(jpeg(1))
    second = env.receive(jpeg(2))  # at the bound
    with pytest.raises(UploadRefused) as refused:
        env.receive(jpeg(3))
    assert refused.value.reason == "held_full"
    assert refused.value.retry_after is not None and 1 <= refused.value.retry_after <= 3600
    assert len(env.rows()) == 2 and len(env.store.objects) == 2
    # the bound is per account across projects; another account is not held back
    with pytest.raises(UploadRefused):
        env.receive(jpeg(3), project=P2)
    env.receive(jpeg(3), actor=BOB)
    # a repeat counts against neither bound, even at the bound
    again = env.receive(jpeg(2))
    assert (again.upload_id, again.repeated) == (second.upload_id, True)


def test_the_byte_bound_passes_at_the_bound_and_refuses_one_over(env: Env) -> None:
    env.setting(BYTES_KEY, 2 * MIB)
    env.receive(jpeg(1, MIB))
    env.receive(jpeg(2, MIB))  # exactly 2 MiB held: at the bound
    with pytest.raises(UploadRefused) as refused:
        env.receive(jpeg(3, 100))
    assert refused.value.reason == "held_full"
    assert env.receive(jpeg(1, MIB)).repeated is True  # a repeat of held bytes is no new bytes
    assert len(env.rows()) == 2


def test_the_byte_bound_counts_the_new_file(env: Env) -> None:
    env.setting(BYTES_KEY, 2 * MIB)
    env.receive(jpeg(1, MIB))
    with pytest.raises(UploadRefused):
        env.receive(jpeg(2, MIB + 1))
    env.receive(jpeg(2, MIB))
    assert len(env.rows()) == 2


def test_retry_after_is_the_seconds_until_the_oldest_row_passes_24_hours(env: Env) -> None:
    env.setting(COUNT_KEY, 1)
    env.receive(jpeg(1))
    env.clock.advance(hours=23, minutes=59, seconds=30)
    with pytest.raises(UploadRefused) as soon:
        env.receive(jpeg(2))
    assert soon.value.retry_after == 30
    env.clock.advance(seconds=-23 * 3600 - 59 * 60 - 30 + 10)  # 10 s after the first
    with pytest.raises(UploadRefused) as late:
        env.receive(jpeg(2))
    assert late.value.retry_after == 3600  # capped


def test_the_bounds_do_not_count_rows_that_are_dead(env: Env) -> None:
    env.setting(COUNT_KEY, 1)
    old = env.receive(jpeg(1))
    env.clock.advance(hours=24, seconds=1)
    fresh = env.receive(jpeg(2))  # the dead row was swept first
    assert [r.id for r in env.rows()] == [fresh.upload_id]
    assert f"staging/p-{old.upload_id}" not in env.store.objects


def test_the_bound_is_read_live_each_time(env: Env) -> None:
    env.setting(COUNT_KEY, 1)
    env.receive(jpeg(1))
    with pytest.raises(UploadRefused):
        env.receive(jpeg(2))
    env.setting(COUNT_KEY, 2)
    env.receive(jpeg(2))


# --- refusals --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("body", "kind", "reason"),
    [
        (b"GIF89a\x01\x00\x01\x00" + b"x" * 40, "photo", "not_an_image"),
        (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "photo", "not_an_image"),
        (b"<!DOCTYPE html><html><script>alert(1)</script>", "photo", "not_an_image"),
        (b"", "photo", "empty"),
        (jpeg(1), "snapshot", "kind_not_supported"),  # as sent: only a re-encoded copy is held
        (jpeg(1), "video", "kind_not_supported"),  # a third kind stays refused
    ],
)
def test_a_refused_upload_leaves_no_row_and_no_object(
    env: Env, body: bytes, kind: str, reason: str
) -> None:
    with pytest.raises(UploadRefused) as refused:
        env.receive(body, kind=kind)
    assert refused.value.reason == reason and refused.value.retry_after is None
    nothing_left(env)


def test_a_declared_hash_that_differs_is_refused(env: Env) -> None:
    for declared in (hashlib.sha256(b"other").hexdigest(), "not-a-hash", ""):
        with pytest.raises(UploadRefused) as refused:
            env.receive(jpeg(1), declared=declared)
        assert refused.value.reason == "hash_mismatch"
    nothing_left(env)


def test_15_mib_passes_and_one_byte_over_is_too_large(env: Env) -> None:
    with pytest.raises(UploadRefused) as refused:
        env.receive(jpeg(1, MAX_FILE_BYTES + 1))
    assert refused.value.reason == "too_large"
    nothing_left(env)
    assert env.receive(jpeg(1, MAX_FILE_BYTES)).size == MAX_FILE_BYTES


def test_the_refusal_texts_name_no_byte_hash_count_or_path(env: Env) -> None:
    digest = hashlib.sha256(jpeg(1)).hexdigest()
    with pytest.raises(UploadRefused) as refused:
        env.receive(jpeg(1), declared="0" * 64)
    shown = str(refused.value)
    assert digest not in shown and "0" * 64 not in shown and "/" not in shown
    assert not any(c.isdigit() for c in shown)


# --- find, open, release, sweep -------------------------------------------------------------


def test_find_answers_none_for_unknown_other_account_other_project_and_expired(env: Env) -> None:
    got = env.receive(jpeg(1))
    assert env.find(got.upload_id) is not None
    assert env.find("01J000000000000000000000") is None
    assert env.find(got.upload_id, actor=BOB) is None
    assert env.find(got.upload_id, project=P2) is None
    env.clock.advance(hours=23, minutes=59)
    assert env.find(got.upload_id) is not None
    env.clock.advance(minutes=1)  # 24 h to the instant: old, though no sweep has run
    assert env.find(got.upload_id) is None
    assert len(env.rows()) == 1  # the row is still there until a sweep


def test_release_removes_rows_and_objects(env: Env) -> None:
    a, b, c = (env.receive(jpeg(n)) for n in (1, 2, 3))
    with open_uow(env.db) as uow:
        assert env.uploads.release(uow, [a.upload_id, b.upload_id, "01J000000000000000000000"]) == 2
    assert [r.id for r in env.rows()] == [c.upload_id]
    assert list(env.store.objects) == [f"staging/p-{c.upload_id}"]


def test_sweep_removes_the_expired_rows_and_objects_of_every_account(env: Env) -> None:
    old = [env.receive(jpeg(1)), env.receive(jpeg(2), actor=BOB, project=P2)]
    env.clock.advance(hours=12)
    young = env.receive(jpeg(3))
    env.clock.advance(hours=12)  # the first two are 24 h old now, the third 12 h
    with open_uow(env.db) as uow:
        assert env.uploads.sweep(uow) == 2
    assert [r.id for r in env.rows()] == [young.upload_id]
    assert list(env.store.objects) == [f"staging/p-{young.upload_id}"]
    assert all(env.find(o.upload_id) is None for o in old)
    with open_uow(env.db) as uow:
        assert env.uploads.sweep(uow) == 0


def test_receive_sweeps_at_most_fifty_expired_rows_of_the_calling_account(env: Env) -> None:
    for n in range(53):
        env.receive(jpeg(n))
    other = env.receive(jpeg(99), actor=BOB)
    env.clock.advance(hours=25)
    env.receive(jpeg(100))
    left = {str(r.id) for r in env.rows()}
    assert len(left) == 1 + 3 + 1 and other.upload_id in left  # 3 dead rows of alice stayed


def test_a_store_without_delete_still_loses_the_row(db: DbTarget) -> None:
    env = Env(db, NoDeleteStore())
    got = env.receive(jpeg(1))
    assert not hasattr(env.store, "delete")
    env.clock.advance(hours=25)
    with open_uow(db) as uow:
        assert env.uploads.sweep(uow) == 1
    assert env.rows() == []
    assert list(env.store.objects) == [f"staging/p-{got.upload_id}"]  # left for the operator
    with open_uow(db) as uow:
        assert env.uploads.release(uow, [got.upload_id]) == 0


# --- failures --------------------------------------------------------------------------------


def test_an_object_write_failure_leaves_no_row(env: Env) -> None:
    env.store.fail = True
    with pytest.raises(OSError, match="disk full"):
        env.receive(jpeg(1))
    nothing_left(env)


def test_a_unique_index_race_is_answered_as_a_repeat(env: Env) -> None:
    body = jpeg(1)
    sha = hashlib.sha256(body).hexdigest()
    first = env.receive(jpeg(9))  # another upload of the account, to make sure it is untouched
    winner = "01J9Z6Q4W3X2Y1V0T9S8R7Q6AA"
    with open_uow(env.db) as uow:

        def other_request_wins() -> None:
            # the row of the same bytes appears after the lookup and before our insert
            uow.conn().execute(
                text(
                    "INSERT INTO pending_upload (id, project_id, account_id, content_sha256, "
                    "size_bytes, media_type, object_key, kind, received_at) VALUES "
                    "(:id, 'P1', :a, :sha, 64, 'image/jpeg', 'staging/p-x', 'photo', "
                    "'2026-12-09T09:00:00.000000Z')"
                ),
                {"id": winner, "a": ALICE, "sha": sha},
            )

        env.store.on_put = other_request_wins
        got = env.uploads.receive(uow, actor=ALICE, project=P1, source=io.BytesIO(body))
    assert (got.upload_id, got.repeated) == (winner, True)
    assert {r.id for r in env.rows()} == {first.upload_id, winner}
    assert list(env.store.objects) == [f"staging/p-{first.upload_id}"]  # the loser's object is gone


# --- carry note (S6 review F3) ---------------------------------------------------------------


def test_the_slot_count_with_scan_inline_off_sees_quarantined_photos(db: DbTarget) -> None:
    """S6 review F3, closed by P2-VP2 S9: the count of a slot counts ``quarantined`` files as well
    as ``available`` ones. With ``scan_inline`` off a new file is quarantined, and the eleventh
    photo of a punch item is refused."""
    scope = "project:P123"
    service = FileService(Store(), secret=b"s", scan_inline=False)
    with use_viewer(Viewer(actor=ALICE, level=1, account=ALICE)):
        with open_uow(db) as uow:
            record = handle_create_record(
                uow,
                CreateRecord(
                    actor=ALICE, source="test", scope=scope, record_type="core.Record",
                    title="PUNCH-1", key="PUNCH-1",
                ),
            ).stream_id  # fmt: skip
        with open_uow(db) as uow:
            uow.conn().execute(
                text("UPDATE cur_core_record SET type = 'quality.PunchItem' WHERE id = :id"),
                {"id": record},
            )

        def attach(n: int) -> Any:
            body = b"\xff\xd8\xff photo %d" % n
            with open_uow(db) as uow:
                ticket = service.register_upload(
                    uow,
                    RegisterUpload(
                        actor=ALICE, source="test", scope=scope, record_id=record, slot="photo",
                        filename="p.jpg", content_type="image/jpeg", size=len(body),
                        sha256=hashlib.sha256(body).hexdigest(),
                    ),
                    by_module=True,
                )  # fmt: skip
            with open_uow(db) as uow:
                return service.complete_upload(
                    uow,
                    CompleteUpload(
                        actor=ALICE, source="test", scope=scope, upload_id=ticket.upload_id
                    ),
                    io.BytesIO(body),
                    by_module=True,
                )

        statuses = [attach(n).status for n in range(10)]
        assert set(statuses) == {"quarantined"}
        with open_uow(db, readonly=True) as uow:
            assert len(list_files(uow, scope, record, slot="photo")) == 10
        with pytest.raises(SlotFullError, match=r"^slot 'photo' holds at most 10 files$"):
            attach(10)
        with open_uow(db, readonly=True) as uow:
            assert len(list_files(uow, scope, record, slot="photo")) == 10


@pytest.fixture(autouse=True)
def _viewer() -> Iterator[None]:
    with use_viewer(Viewer(actor=ALICE, level=1, account=ALICE)):
        yield


# --- snapshots (P2-MOD3 S2) ------------------------------------------------------------------


def webp() -> bytes:
    return (b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"x" * 40)[:64]


class Copier:
    """A fake re-encode: a PNG-looking copy that depends on the bytes sent (and counts calls)."""

    def __init__(self, copy: Callable[[bytes], bytes] | None = None) -> None:
        self.calls: list[bytes] = []
        self._copy = copy or (lambda sent: png(len(sent) % 1000))

    def __call__(self, sent: bytes) -> bytes:
        self.calls.append(sent)
        return self._copy(sent)


def snap(
    env: Env, body: bytes, copier: Copier, *, actor: str = ALICE, declared: str | None = None
) -> Any:
    copy = PendingUploads.prepare_snapshot(
        io.BytesIO(body), declared_sha256=declared, reencode=copier
    )
    with open_uow(env.db) as uow:
        return env.uploads.receive(uow, actor=actor, project=P1, source=copy, kind="snapshot")


def test_a_snapshot_is_held_as_the_reencoded_copy_with_kind_snapshot(env: Env) -> None:
    sent = jpeg(1, size=500)
    copier = Copier(lambda _: png(9))
    got = snap(env, sent, copier, declared=hashlib.sha256(sent).hexdigest())
    assert copier.calls == [sent]
    assert (got.sha256, got.size, got.media_type, got.repeated) == (
        hashlib.sha256(png(9)).hexdigest(),
        len(png(9)),
        "image/png",
        False,
    )
    assert env.store.objects == {
        f"staging/p-{got.upload_id}": png(9)
    }  # the copy, never the bytes sent
    found = env.find(got.upload_id)
    assert found is not None and found.kind == "snapshot" and found.content_sha256 == got.sha256
    assert (
        env.find(got.upload_id, actor=BOB) is None and env.find(got.upload_id, project=P2) is None
    )


def test_the_same_bytes_sent_again_answer_the_same_id_through_the_copy(env: Env) -> None:
    sent = jpeg(1, size=500)
    copier = Copier()  # deterministic: the same bytes make the same copy
    first = snap(env, sent, copier)
    again = snap(env, sent, copier)
    assert (again.upload_id, again.repeated) == (first.upload_id, True)
    assert len(env.rows()) == 1 and env.store.puts == 1
    assert snap(env, sent, copier, actor=BOB).upload_id != first.upload_id  # per account


def test_a_snapshot_counts_against_the_same_held_bounds_as_a_photo(env: Env) -> None:
    env.setting(COUNT_KEY, 2)
    env.receive(jpeg(1))
    snap(env, jpeg(2, size=300), Copier())
    with pytest.raises(UploadRefused) as refused:
        snap(env, jpeg(3, size=400), Copier())
    assert refused.value.reason == "held_full"
    env.setting(COUNT_KEY, 100)
    env.setting(BYTES_KEY, MIB)
    env.receive(jpeg(4, size=700 * 1024))  # a photo holds most of a MiB
    big = Copier(lambda _: png(1).ljust(400 * 1024, b"y"))  # the copy's size is what counts
    with pytest.raises(UploadRefused) as refused:
        snap(env, jpeg(5, size=300), big)
    assert refused.value.reason == "held_full"


def test_a_snapshot_that_was_not_reencoded_is_never_held(env: Env) -> None:
    for source in (io.BytesIO(png(1)), io.BytesIO(jpeg(1))):
        with open_uow(env.db) as uow, pytest.raises(UploadRefused) as refused:
            env.uploads.receive(uow, actor=ALICE, project=P1, source=source, kind="snapshot")
        assert refused.value.reason == "kind_not_supported"
    assert isinstance(
        PendingUploads.prepare_snapshot(
            io.BytesIO(png(1)), declared_sha256=None, reencode=Copier()
        ),
        Reencoded,
    )
    nothing_left(env)


def test_two_mib_plus_one_byte_is_too_large_before_any_re_encode() -> None:
    copier = Copier()
    over = b"\xff\xd8\xff\xe0" + b"x" * SNAPSHOT_MAX_BYTES  # one byte over
    with pytest.raises(UploadRefused) as refused:
        PendingUploads.prepare_snapshot(io.BytesIO(over), declared_sha256=None, reencode=copier)
    assert refused.value.reason == "too_large" and copier.calls == []
    exact = b"\xff\xd8\xff\xe0" + b"x" * (SNAPSHOT_MAX_BYTES - 4)
    PendingUploads.prepare_snapshot(io.BytesIO(exact), declared_sha256=None, reencode=copier)
    assert len(copier.calls) == 1  # exactly 2 MiB goes through


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        (webp(), "snapshot_type"),
        (b"GIF89a\x01\x00\x01\x00" + b"x" * 40, "not_an_image"),
        (b"", "empty"),
    ],
)
def test_a_snapshot_must_be_a_png_or_jpeg_as_sent(body: bytes, reason: str) -> None:
    copier = Copier()
    with pytest.raises(UploadRefused) as refused:
        PendingUploads.prepare_snapshot(io.BytesIO(body), declared_sha256=None, reencode=copier)
    assert refused.value.reason == reason and copier.calls == []


def test_the_declared_hash_is_that_of_the_bytes_sent_not_of_the_copy() -> None:
    sent = jpeg(1, size=200)
    copier = Copier(lambda _: png(5))
    PendingUploads.prepare_snapshot(
        io.BytesIO(sent), declared_sha256=hashlib.sha256(sent).hexdigest(), reencode=copier
    )
    with pytest.raises(UploadRefused) as refused:
        PendingUploads.prepare_snapshot(
            io.BytesIO(sent), declared_sha256=hashlib.sha256(png(5)).hexdigest(), reencode=copier
        )
    assert refused.value.reason == "hash_mismatch" and len(copier.calls) == 1


def test_a_copy_over_two_mib_or_of_the_wrong_type_is_refused(env: Env) -> None:
    with pytest.raises(UploadRefused) as refused:
        snap(env, png(1), Copier(lambda _: b"\x89PNG" + b"x" * SNAPSHOT_MAX_BYTES))
    assert refused.value.reason == "too_large"
    with pytest.raises(UploadRefused) as refused:
        snap(env, png(1), Copier(lambda _: webp()))
    assert refused.value.reason == "snapshot_type"
    nothing_left(env)


def test_a_re_encode_over_the_two_mib_output_bound_is_refused_and_exactly_two_mib_passes(
    env: Env,
) -> None:
    """A picture near 2 MiB may come back larger from the re-encode: that is ``too_large`` (Q2)."""
    head = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    at_bound = head + b"x" * (SNAPSHOT_MAX_BYTES - len(head))
    got = snap(env, png(1), Copier(lambda _: at_bound))
    assert got.size == SNAPSHOT_MAX_BYTES
    with pytest.raises(UploadRefused) as refused:
        snap(env, png(2), Copier(lambda _: at_bound + b"x"))
    assert refused.value.reason == "too_large"


def test_a_refusal_of_the_re_encode_leaves_nothing_and_a_photo_still_works(env: Env) -> None:
    def refuse(_: bytes) -> bytes:
        raise UploadRefused("image_refused")

    with pytest.raises(UploadRefused) as refused:
        snap(env, png(1), Copier(refuse))
    assert (
        refused.value.reason == "image_refused" and str(refused.value) == REFUSALS["image_refused"]
    )
    nothing_left(env)
    assert env.receive(jpeg(1)).media_type == "image/jpeg"
