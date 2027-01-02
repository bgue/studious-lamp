"""A crew's name is copied into an assignment's title: no record id (S3b F6)."""

from __future__ import annotations

import pytest
from tl_core.text import MSG_RECORD_ID
from tl_core.typed_ids import TypedIdError
from tl_core.util import new_ulid
from tl_testkit.kit.world import KitWorld

from .test_crew import _form, at, world

__all__ = ["at", "world"]


def test_the_author_of_a_crew_is_refused_an_id_in_its_name(world: KitWorld) -> None:
    before = world.event_count()
    with pytest.raises(TypedIdError, match=f"^name: {MSG_RECORD_ID}$"):
        _form(world, f"Crew {new_ulid()}")
    assert world.event_count() == before
