"""A document's number is copied into transmittals: no record id (S3b F6)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from tl_core.text import MSG_RECORD_ID
from tl_core.util import new_ulid
from tl_mod_documents.handlers.documents import RegisterDocument


def test_the_author_of_a_document_is_refused_an_id_in_its_number() -> None:
    with pytest.raises(ValidationError, match=MSG_RECORD_ID):
        RegisterDocument(
            actor="user:uma", source="t", scope="project:P1",
            number=f"ISO-{new_ulid()}", title="Isometric",
        )  # fmt: skip
