"""Provided test, P2-VP2 S6 (PHOTO-1a): the photo slot on six record types."""

from __future__ import annotations

import pytest
from tl_core.files.slots import default_file_slots

TYPES = (
    "quality.PunchItem",
    "quality.Inspection",
    "requisitions.LaborRequisition",
    "requisitions.MaterialRequisition",
    "requisitions.GeneralRequisition",
    "correspondence.TechnicalItem",
)


@pytest.mark.parametrize("record_type", TYPES)
def test_photo_slot_declaration(record_type: str) -> None:
    slot = default_file_slots().get(record_type, "photo")
    assert slot is not None
    assert slot.accepted_types == ["image/jpeg", "image/png", "image/webp"]
    assert (slot.max_size, slot.max_count, slot.cardinality) == (15 * 1024 * 1024, 10, "many")
    assert slot.capture_hint == "camera" and "thumbnail" in slot.processing


@pytest.mark.parametrize("record_type", TYPES)
def test_photo_slot_is_optional_and_gif_svg_heic_are_refused(record_type: str) -> None:
    slot = default_file_slots().get(record_type, "photo")
    assert slot is not None and slot.required_in_states == []
    for media in ("image/gif", "image/svg+xml", "image/heic", "application/pdf", "text/html"):
        assert not slot.accepts(media)
    assert slot.accepts("image/webp")


def test_the_technical_item_keeps_its_four_slots() -> None:
    names = [s.name for s in default_file_slots().for_type("correspondence.TechnicalItem")]
    assert names[:4] == ["original", "attachment", "rendition", "message"] and "photo" in names
