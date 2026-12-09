"""A person's photo attaches to a technical item through the generic attach (P2-VP2-S6).

``guards.item_upload`` names the slots a person may fill. These tests go through ``AttachFile``'s
own path (``register_upload`` without ``by_module``), so the guard runs.
"""

from __future__ import annotations

import hashlib
import io

import pytest
from tl_adapters.db import open_uow
from tl_core.files.service import CompleteUpload, RegisterUpload
from tl_core.services.errors import UnsupportedRecordTypeError
from tl_mod_correspondence.testing import BASE, CorrWorld, frozen_today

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


def test_a_person_attaches_a_photo_to_a_technical_item(world: CorrWorld) -> None:
    assert world.files is not None
    with frozen_today(MONDAY):
        item = world.raise_technical().stream_id
        upload_id = register(world, item, "photo", "image/jpeg", JPEG_BYTES)
    with open_uow(world.db) as uow:
        done = world.files.complete_upload(
            uow, CompleteUpload(**BASE, upload_id=upload_id), io.BytesIO(JPEG_BYTES)
        )
    assert done.status == "available"


def test_a_slot_not_in_the_persons_tuple_is_still_refused(world: CorrWorld) -> None:
    with frozen_today(MONDAY):
        item = world.raise_technical().stream_id
        with pytest.raises(UnsupportedRecordTypeError, match="only, not 'rendition'"):
            register(world, item, "rendition", "image/jpeg", JPEG_BYTES)
