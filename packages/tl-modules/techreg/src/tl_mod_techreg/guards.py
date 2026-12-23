"""The state guard of the one generic command an item takes (``ModuleSpec.generic_guards``)."""

from __future__ import annotations

from sqlalchemy import Connection, text
from tl_core.services.errors import UnsupportedRecordTypeError

from tl_mod_techreg.errors import MSG_FROZEN_VALUES
from tl_mod_techreg.names import SUPERSEDED, VOID

_STATE_SQL = text("SELECT status FROM cur_core_record WHERE id = :id")


def frozen_values(conn: Connection, record_id: str, slot: str | None) -> None:
    """A Superseded or Void item takes no property value. The core has refused a hidden item
    before it asks."""
    del slot
    if conn.execute(_STATE_SQL, {"id": record_id}).scalar_one_or_none() in (SUPERSEDED, VOID):
        raise UnsupportedRecordTypeError(MSG_FROZEN_VALUES)
