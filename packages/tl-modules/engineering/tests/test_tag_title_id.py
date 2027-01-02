"""A tag's title is copied into checked streams: no record id in new text (S3b F6)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from tl_adapters.db import DbTarget, open_uow
from tl_core.services.commands import UpdateRecord
from tl_core.services.records import handle_update_record
from tl_core.text import MSG_RECORD_ID
from tl_core.typed_ids import TypedIdError
from tl_core.util import new_ulid
from tl_mod_engineering.handlers.tags import CreateTag

from .test_tag_commands import BASE, create, ledger

__all__ = ["ledger"]


@pytest.mark.parametrize("field", ["number", "service"])
def test_the_author_of_a_tag_is_refused_an_id(field: str) -> None:
    fields = {"number": "47-FV-1001", field: f"Valve {new_ulid()}"}
    with pytest.raises(ValidationError, match=MSG_RECORD_ID):
        CreateTag(**BASE, **fields)  # type: ignore[arg-type]


def test_a_new_title_is_refused_an_id_and_an_old_one_blocks_nothing(ledger: DbTarget) -> None:
    made = create(ledger, service="Feed valve")
    old = f"Valve {new_ulid()}"

    def update(**changes: object) -> None:
        with open_uow(ledger) as uow:
            version = (
                uow.conn()
                .exec_driver_sql(
                    f"SELECT version FROM cur_core_record WHERE id = '{made.stream_id}'"
                )
                .scalar_one()
            )
            cmd = UpdateRecord(
                **BASE, stream_id=made.stream_id, expected_version=version, changes=changes
            )
            handle_update_record(uow, cmd)

    with pytest.raises(TypedIdError, match=f"^title: {MSG_RECORD_ID}$"):
        update(title=old)
    with open_uow(ledger) as uow:  # a title written before the rule
        uow.conn().exec_driver_sql(
            f"UPDATE cur_core_record SET title = '{old}' WHERE id = '{made.stream_id}'"
        )
    update(title=old, description="checked")
