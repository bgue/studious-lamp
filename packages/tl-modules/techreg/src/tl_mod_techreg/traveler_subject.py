"""A register item as the subject of a route traveler (ADR-0051 d1, d2; P2-REGISTER S4a).

The route module calls ``values`` and ``iwps`` only after it has read the item as the actor (a
hidden item equals a missing one); nothing in this module calls them, and neither decides
visibility. ``iwps`` returns candidates: the route filters their type and visibility.

``values`` is also the door for what an item must be to take a traveler: Active, its pack still
there, the type of the version in force naming a route, and every value that type names in
``required_values`` set.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any, Final

from sqlalchemy import Connection, text
from tl_core.modules import TravelerSubject
from tl_core.projection.pset import classify, flatten
from tl_core.services.errors import UnsupportedRecordTypeError

from tl_mod_techreg.errors import (
    MSG_NO_ROUTE,
    MSG_NOT_ACTIVE,
    MSG_PACK_GONE,
    MSG_REQUIRED_VALUES,
)
from tl_mod_techreg.names import ACTIVE, ITEM, ITEM_TABLE, SCOPE_ITEM, SCOPE_ITEM_RELATION
from tl_mod_techreg.rules import item_rule

_IWP: Final = "awp.IWP"
_FIELDS: Final = ("key", "item_type", "revision", "credit_qty", "credit_unit")

_ITEM_SQL = text(
    f"SELECT t.scope, t.pack, t.item_key, t.item_type, t.revision, t.credit_qty, t.credit_unit, "
    f"r.status, r.psets_json FROM {ITEM_TABLE} t JOIN cur_core_record r ON r.id = t.id "
    "WHERE t.id = :id"
)
_IWP_SQL = text(
    "SELECT DISTINCT i.id FROM cur_links a "
    "JOIN cur_core_record s ON s.id = a.to_id AND s.type = :scope_item "
    "JOIN cur_links b ON b.from_id = s.id AND b.relation = :relation AND b.status <> 'retracted' "
    "JOIN cur_core_record i ON i.id = b.to_id AND i.type = :iwp "
    "WHERE a.from_id = :item AND a.relation = :relation AND a.status <> 'retracted' "
    "ORDER BY i.id"
)


def _standard_values(raw: Any) -> dict[str, Any]:
    """``psets.<pset>.<property>`` of the standard layer, unset ones left out."""
    psets: Any = {} if raw is None else (json.loads(raw) if isinstance(raw, str | bytes) else raw)
    return {
        "psets." + ".".join(path): value
        for path, value in flatten(dict(psets))
        if value is not None and classify(path)[2] == "standard"
    }


def _unset(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _values(conn: Connection, subject_id: str) -> Mapping[str, Any]:
    """The item's fields and property values. ``UnsupportedRecordTypeError`` when it may not take
    a traveler: not Active, its pack gone, its type without a route, or a required value missing
    or blank."""
    row = conn.execute(_ITEM_SQL, {"id": subject_id}).one()
    if (row.status or ACTIVE) != ACTIVE:
        raise UnsupportedRecordTypeError(MSG_NOT_ACTIVE)
    rule = item_rule(conn, str(row.scope), str(row.pack), str(row.item_type)).rule
    if rule is None:
        raise UnsupportedRecordTypeError(MSG_PACK_GONE)
    if rule.route is None:
        raise UnsupportedRecordTypeError(MSG_NO_ROUTE)
    fields = zip(
        _FIELDS,
        (row.item_key, row.item_type, row.revision, row.credit_qty, row.credit_unit),
        strict=True,
    )
    found: dict[str, Any] = {name: value for name, value in fields if value is not None}
    found.update(_standard_values(row.psets_json))
    missing = [n for n in rule.required_values if _unset(found.get(f"psets.{n}"))]
    if missing:
        raise UnsupportedRecordTypeError(MSG_REQUIRED_VALUES.format(names=", ".join(missing)))
    return found


def _iwps(conn: Connection, item_id: str) -> Sequence[str]:
    """The packages of the scope items the item belongs to, whoever may read them."""
    params = {
        "item": item_id,
        "relation": SCOPE_ITEM_RELATION,
        "scope_item": SCOPE_ITEM,
        "iwp": _IWP,
    }
    return [str(found) for found in conn.execute(_IWP_SQL, params).scalars()]


ITEM_SUBJECT: Final = TravelerSubject(
    record_type=ITEM,
    values=_values,
    subtype_field="item_type",
    quantity_field="credit_qty",
    # every name ``values`` may return, set or not; ``samples.`` is for the sampling increment
    reserved=(*_FIELDS, "psets.", "samples."),
    iwps=_iwps,
)
