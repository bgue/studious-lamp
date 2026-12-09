"""A ``photo`` is refused on a general and a commercial item; the technical item still takes it.

Closes the S6 finding F1 (P2-VP2-T19). The ``register`` helper and the imports are those of
``test_person_photo.py``; the guard is the generic attach (``AttachFile`` without ``by_module``).
"""

from __future__ import annotations

import hashlib

import pytest
from tl_adapters.db import open_uow
from tl_core.files.queries import list_files
from tl_core.files.service import RegisterUpload
from tl_core.services.errors import UnknownSlotError
from tl_mod_correspondence.testing import BASE, CorrWorld, as_controller, frozen_today

MONDAY = "2026-10-19"
JPEG_BYTES = b"\xff\xd8\xff a photo of the clash"


def register(world: CorrWorld, item_id: str, slot: str, content_type: str, data: bytes) -> str:
    assert world.files is not None
    declared = RegisterUpload(
        **BASE,
        record_id=item_id,
        slot=slot,
        filename="clash.jpg",
        content_type=content_type,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )
    with open_uow(world.db) as uow:
        return world.files.register_upload(uow, declared).upload_id


def files_of(world: CorrWorld, item_id: str) -> list[str]:
    with open_uow(world.db, readonly=True) as uow:
        return [f.file_id for f in list_files(uow, BASE["scope"], item_id)]


def test_a_photo_is_refused_on_a_general_correspondence_item(world: CorrWorld) -> None:
    with frozen_today(MONDAY):
        item = world.receive().stream_id
        with pytest.raises(UnknownSlotError):
            register(world, item, "photo", "image/jpeg", JPEG_BYTES)
    assert files_of(world, item) == []


def test_a_photo_is_refused_on_a_commercial_item(world: CorrWorld) -> None:
    with frozen_today(MONDAY), as_controller():
        item = world.raise_commercial().stream_id
        with pytest.raises(UnknownSlotError):
            register(world, item, "photo", "image/jpeg", JPEG_BYTES)
    assert files_of(world, item) == []


def test_a_photo_is_still_taken_on_a_technical_item(world: CorrWorld) -> None:
    with frozen_today(MONDAY):
        item = world.raise_technical().stream_id
        assert register(world, item, "photo", "image/jpeg", JPEG_BYTES)
