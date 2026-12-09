"""The count bound of a file slot (P2-VP2 S6): ``max_count`` through the upload service."""

from __future__ import annotations

import hashlib
import io
from collections.abc import Callable, Iterator
from typing import Any, BinaryIO

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core.confidentiality import Viewer, use_viewer
from tl_core.files import ObjectIntegrityError, ObjectNotFound
from tl_core.files.queries import list_files
from tl_core.files.scan import ScanResult
from tl_core.files.service import AttachFile, CompleteUpload, FileService, RegisterUpload
from tl_core.files.slots import FileSlot, FileSlotError, FileSlotRegistry, parse_file_slots
from tl_core.services.commands import CreateRecord
from tl_core.services.errors import (
    FileTooLargeError,
    FileTypeNotAcceptedError,
    SlotFullError,
)
from tl_core.services.records import handle_create_record

PROJECT = "project:P123"
ALICE = "user:alice"
MIB = 1024 * 1024
JPEG = "image/jpeg"


class Store:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, data: BinaryIO, *, size: int, sha256: str, content_type: str) -> None:
        body = data.read()
        if len(body) != size or hashlib.sha256(body).hexdigest() != sha256:
            raise ObjectIntegrityError(key)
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


class Rejecting:
    def scan(self, data: BinaryIO, *, filename: str, content_type: str) -> ScanResult:
        return ScanResult(clean=False, reason="test", report={})


class Env:
    def __init__(self, db: DbTarget, slots: FileSlotRegistry | None = None, **args: Any) -> None:
        self.db = db
        self.service = FileService(Store(), secret=b"s", slots=slots, **args)

    def record(self, record_type: str, key: str) -> str:
        """A record of ``record_type``. The module types are not installed in this package's tests,
        so the record is created as ``core.Record`` and its row in the projection retyped."""
        with open_uow(self.db) as uow:
            record_id = handle_create_record(
                uow,
                CreateRecord(
                    actor=ALICE,
                    source="test",
                    scope=PROJECT,
                    record_type="core.Record",
                    title=key,
                    key=key,
                ),
            ).stream_id
        with open_uow(self.db) as uow:
            uow.conn().execute(
                text("UPDATE cur_core_record SET type = :t WHERE id = :id"),
                {"t": record_type, "id": record_id},
            )
            if record_type.startswith("correspondence."):
                # the confidentiality class of a correspondence item lives on its typed row; a
                # record without one answers as absent (ADR-0016)
                uow.conn().execute(
                    text(
                        "INSERT INTO cur_correspondence_correspondence (id, scope, number, "
                        "direction, medium, received_via, confidentiality, last_seq) VALUES "
                        "(:id, :scope, 'N-1', 'in', 'letter', 'post', 'internal', 1)"
                    ),
                    {"id": record_id, "scope": PROJECT},
                )
        return record_id

    def attach(
        self, record_id: str, body: bytes, slot: str | None, content_type: str = JPEG, **over: Any
    ) -> Any:
        fields: dict[str, Any] = {
            "actor": ALICE,
            "source": "test",
            "scope": PROJECT,
            "record_id": record_id,
            "slot": slot,
            "filename": "p.bin",
            "content_type": content_type,
            "size": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
        }
        fields.update(over)
        with open_uow(self.db) as uow:
            ticket = self.service.register_upload(uow, RegisterUpload(**fields), by_module=True)
        with open_uow(self.db) as uow:
            return self.service.complete_upload(
                uow,
                CompleteUpload(
                    actor=ALICE, source="test", scope=PROJECT, upload_id=ticket.upload_id
                ),
                io.BytesIO(body),
                by_module=True,
            )

    def reattach(self, record_id: str, body: bytes, slot: str) -> Any:
        with open_uow(self.db) as uow:
            return self.service.attach_file(
                uow,
                AttachFile(
                    actor=ALICE,
                    source="test",
                    scope=PROJECT,
                    record_id=record_id,
                    slot=slot,
                    filename="p.bin",
                    content_type=JPEG,
                    size=len(body),
                    sha256=hashlib.sha256(body).hexdigest(),
                ),
                by_module=True,
            )

    def files(self, record_id: str, slot: str | None = None) -> list[Any]:
        with open_uow(self.db, readonly=True) as uow:
            return list_files(uow, PROJECT, record_id, slot=slot)

    def total_files(self) -> int:
        with open_uow(self.db, readonly=True) as uow:
            return int(uow.conn().execute(text("SELECT COUNT(*) FROM cur_files")).scalar_one())

    def drop_from_slot(self, file_id: str) -> None:
        """Make a file no longer current the way the slot listing sees it (superseded)."""
        with open_uow(self.db) as uow:
            uow.conn().execute(
                text("UPDATE cur_files SET superseded_by = 'X' WHERE file_id = :f"), {"f": file_id}
            )


def photo(n: int) -> bytes:
    return b"\xff\xd8\xff photo %d" % n


@pytest.fixture(autouse=True)
def _controller() -> Iterator[None]:
    """The count rule is under test, not who may read: read as a controller (ADR-0016)."""
    with use_viewer(Viewer(actor=ALICE, level=1, account=ALICE)):
        yield


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


@pytest.mark.parametrize(
    ("record_type", "key"),
    [("quality.PunchItem", "PUNCH-1"), ("correspondence.TechnicalItem", "RFI-1")],
)
def test_the_tenth_photo_attaches_and_the_eleventh_is_refused(
    db: DbTarget, record_type: str, key: str
) -> None:
    env = Env(db)  # the repository's slot fixtures
    record = env.record(record_type, key)
    for n in range(10):
        assert env.attach(record, photo(n), "photo").status == "available"
    before = (len(env.files(record, "photo")), env.total_files())
    with pytest.raises(SlotFullError, match=r"^slot 'photo' holds at most 10 files$"):
        env.attach(record, photo(10), "photo")
    assert (len(env.files(record, "photo")), env.total_files()) == (10, before[1]) == before


def test_a_file_that_is_no_longer_current_frees_a_place(db: DbTarget) -> None:
    env = Env(db)
    record = env.record("quality.PunchItem", "PUNCH-1")
    results = [env.attach(record, photo(n), "photo") for n in range(10)]
    env.drop_from_slot(results[3].file_id)
    assert env.attach(record, photo(10), "photo").status == "available"
    with pytest.raises(SlotFullError):
        env.attach(record, photo(11), "photo")


def test_a_quarantined_file_counts_so_the_eleventh_is_refused_with_the_scan_off(
    db: DbTarget,
) -> None:
    """P2-VP2 S9 (S6 review F3): the count sees ``quarantined`` files as well as ``available``."""
    env = Env(db, scan_inline=False)
    record = env.record("quality.PunchItem", "PUNCH-1")
    for n in range(10):
        assert env.attach(record, photo(n), "photo").status == "quarantined"
    with pytest.raises(SlotFullError, match=r"^slot 'photo' holds at most 10 files$"):
        env.attach(record, photo(10), "photo")
    assert len(env.files(record, "photo")) == 10
    assert env.reattach(record, photo(4), "photo").already_attached is True  # a retry is not


def test_a_rejected_file_does_not_count(db: DbTarget) -> None:
    env = Env(db, scanner=Rejecting())
    record = env.record("quality.PunchItem", "PUNCH-1")
    for n in range(12):
        assert env.attach(record, photo(n), "photo").status == "rejected"


def test_two_records_count_separately(db: DbTarget) -> None:
    env = Env(db)
    first = env.record("quality.PunchItem", "PUNCH-1")
    second = env.record("quality.PunchItem", "PUNCH-2")
    for n in range(10):
        env.attach(first, photo(n), "photo")
    assert env.attach(second, photo(100), "photo").status == "available"
    with pytest.raises(SlotFullError):
        env.attach(first, photo(101), "photo")


def test_a_retry_of_bytes_the_slot_already_holds_is_not_refused(db: DbTarget) -> None:
    env = Env(db)
    record = env.record("quality.PunchItem", "PUNCH-1")
    for n in range(10):
        env.attach(record, photo(n), "photo")
    again = env.reattach(record, photo(4), "photo")
    assert again.already_attached is True and len(env.files(record, "photo")) == 10


def test_a_slot_without_max_count_is_unchanged(db: DbTarget) -> None:
    slots = FileSlotRegistry({"core.Record": [FileSlot(name="any", accepted_types=["image/*"])]})
    env = Env(db, slots)
    record = env.record("core.Record", "REC-1")
    for n in range(12):
        assert env.attach(record, photo(n), "any").status == "available"


def test_a_file_in_another_slot_does_not_count(db: DbTarget) -> None:
    env = Env(db)
    record = env.record("correspondence.TechnicalItem", "RFI-1")
    for n in range(10):
        env.attach(record, photo(n), "photo")
    other = env.attach(record, b"%PDF-1.7 a", "attachment", "application/pdf")
    assert other.status == "available" and len(env.files(record, "attachment")) == 1
    with pytest.raises(SlotFullError):
        env.attach(record, photo(10), "photo")


@pytest.mark.parametrize("media", ["image/gif", "image/svg+xml", "image/heic"])
def test_other_image_types_are_refused_with_the_type_error(db: DbTarget, media: str) -> None:
    env = Env(db)
    record = env.record("quality.PunchItem", "PUNCH-1")
    with pytest.raises(FileTypeNotAcceptedError):
        env.attach(record, b"GIF89a", "photo", media)
    assert env.files(record) == []


def test_fifteen_mib_plus_one_is_refused_with_the_size_error(db: DbTarget) -> None:
    env = Env(db)
    record = env.record("quality.PunchItem", "PUNCH-1")
    body = b"x" * (15 * MIB + 1)
    with pytest.raises(FileTooLargeError):
        env.attach(record, body, "photo")
    assert env.files(record) == []


def test_a_pdf_still_attaches_to_the_attachment_slot_of_the_technical_item(db: DbTarget) -> None:
    env = Env(db)
    record = env.record("correspondence.TechnicalItem", "RFI-1")
    assert env.attach(record, b"%PDF-1.7 b", "attachment", "application/pdf").status == "available"


def test_max_count_zero_fails_to_parse_and_names_the_source() -> None:
    source = (
        "id: x\nname: x\nannotations:\n  tl:module: m\nclasses:\n  A:\n    annotations:\n"
        "      tl:file_slots:\n        - name: photo\n          max_count: 0\n"
    )
    with pytest.raises(FileSlotError, match=r"^broken\.yaml: A\.tl:file_slots\[0\]: max_count"):
        parse_file_slots(source, source="broken.yaml")
