"""``sent_fields``: top-level fields as set, nested models whole."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel
from tl_core.services.commands import Command, sent_fields


class _Part(BaseModel):
    kind: Literal["a"] = "a"
    note: str | None = None


class _Edit(Command):
    title: str | None = None
    note: str | None = None
    part: _Part | None = None


def test_top_level_fields_are_as_set_and_a_nested_model_keeps_all_of_its_own() -> None:
    command = _Edit(actor="user:a", source="test", scope="company", note=None, part=_Part())

    assert sent_fields(command) == {
        "actor": "user:a",
        "source": "test",
        "scope": "company",
        "note": None,
        "part": {"kind": "a", "note": None},
    }
