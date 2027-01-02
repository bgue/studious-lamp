"""A scope item's description is copied into checked streams: no record id (S3b F6)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from tl_core.text import MSG_RECORD_ID
from tl_core.util import new_ulid
from tl_mod_awp.commands import CreateScopeItem


def test_the_author_of_a_scope_item_is_refused_an_id() -> None:
    ident = new_ulid()
    with pytest.raises(ValidationError, match=MSG_RECORD_ID):
        CreateScopeItem(
            actor="user:uma", source="t", scope="project:P1", commodity="piping",
            description=f"Footing {ident}", qty="1", uom="m", est_hours="1",
        )  # fmt: skip
