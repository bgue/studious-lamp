"""A tag as the subject of a route traveler (ADR-0051 d1, ADR-0090 d2).

The route module reads the tag as the actor before it calls ``values``; nothing here decides
visibility. ``values`` is also the door for what a tag must be to take a traveler: a tag that was
replaced or deleted takes none, as it takes no other change.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, Final

from sqlalchemy import Connection, text
from tl_core.modules import TravelerSubject
from tl_core.projection.pset import classify, flatten

from tl_mod_engineering.actions import ENDED
from tl_mod_engineering.errors import TagSupersededError
from tl_mod_engineering.names import TAG, TAG_TABLE

_FIELDS: Final = ("class_code", "area", "mnemonic")
_TAG_SQL: Final = text(
    f"SELECT t.number, r.status, t.class_code, t.area, t.mnemonic, r.psets_json FROM {TAG_TABLE} t "
    "JOIN cur_core_record r ON r.id = t.id WHERE t.id = :id"
)


def _standard_values(raw: Any) -> dict[str, Any]:
    """``psets.<pset>.<property>`` of the standard layer, unset ones left out."""
    psets: Any = {} if raw is None else (json.loads(raw) if isinstance(raw, str | bytes) else raw)
    return {
        "psets." + ".".join(path): value
        for path, value in flatten(dict(psets))
        if value is not None and classify(path)[2] == "standard"
    }


def _values(conn: Connection, subject_id: str) -> Mapping[str, Any]:
    row = conn.execute(_TAG_SQL, {"id": subject_id}).one()
    if row.status in ENDED:
        raise TagSupersededError(f"tag {row.number} is {row.status} and takes no traveler")
    fields = zip(_FIELDS, (row.class_code, row.area, row.mnemonic), strict=True)
    found: dict[str, Any] = {name: value for name, value in fields if value is not None}
    found.update(_standard_values(row.psets_json))
    return found


TAG_SUBJECT: Final = TravelerSubject(
    record_type=TAG,
    values=_values,
    subtype_field="class_code",
    reserved=(*_FIELDS, "psets."),
)
