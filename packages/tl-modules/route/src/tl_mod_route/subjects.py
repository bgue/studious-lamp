"""What a traveler may follow: the built-in scope item and what modules declare (ADR-0051 d1).

A module declares a ``TravelerSubject`` in ``ModuleSpec.traveler_subjects``; this module never
imports the declaring one. The scope item's entry is built in (the RT-1 reader).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import Connection, bindparam, text
from tl_core.modules import ModuleHookError, TravelerSubject, resolve_traveler_subjects

from tl_mod_route.names import IWP, IWP_RELATION, SCOPE_ITEM, SCOPE_ITEM_TABLE

_ITEM_SQL = text(
    f"SELECT id, commodity, qty, uom FROM {SCOPE_ITEM_TABLE} WHERE id IN :ids"
).bindparams(bindparam("ids", expanding=True))
_PSETS_SQL = text("SELECT id, psets_json FROM cur_core_record WHERE id IN :ids").bindparams(
    bindparam("ids", expanding=True)
)
_IWP_SQL = text(
    "SELECT l.to_id FROM cur_links l JOIN cur_core_record r ON r.id = l.to_id "
    "WHERE l.from_id = :item AND l.relation = :relation AND l.status <> 'retracted' "
    "AND r.type = :iwp ORDER BY l.to_id"
)
#: The subject fields a route may name in a ``when`` (and an input may not shadow).
SUBJECT_FIELDS = ("commodity", "qty", "uom")


def _flatten(prefix: str, node: Any, into: dict[str, Any]) -> None:
    if isinstance(node, Mapping):
        for key, value in node.items():  # pyright: ignore[reportUnknownVariableType]
            _flatten(f"{prefix}.{key}", value, into)
    else:
        into[prefix] = node


def scope_item_values(conn: Connection, ids: Sequence[str]) -> dict[str, dict[str, Any]]:
    """``subject_values`` of many scope items in two statements, by id."""
    found: dict[str, dict[str, Any]] = {i: {} for i in ids}
    if not found:
        return found
    for row in conn.execute(_ITEM_SQL, {"ids": list(found)}).mappings():
        found[str(row["id"])].update({k: v for k, v in row.items() if k != "id" and v is not None})
    for record_id, raw in conn.execute(_PSETS_SQL, {"ids": list(found)}):
        psets: Any = (
            {} if raw is None else (json.loads(raw) if isinstance(raw, str | bytes) else raw)
        )
        for pset, props in dict(psets).items():
            _flatten(f"psets.{pset}", props, found[str(record_id)])
    return found


def subject_values(conn: Connection, subject_id: str) -> dict[str, Any]:
    """The flat values a route's ``when`` reads: the item's fields, then ``psets.<pset>.<prop>``."""
    return scope_item_values(conn, [subject_id])[subject_id]


def _iwps_of_item(conn: Connection, item_id: str) -> Sequence[str]:
    """The packages the item is linked to, whoever may read them (the caller filters)."""
    found = conn.execute(_IWP_SQL, {"item": item_id, "relation": IWP_RELATION, "iwp": IWP})
    return [str(i) for i in found.scalars()]


SCOPE_ITEM_SUBJECT = TravelerSubject(
    record_type=SCOPE_ITEM,
    values=subject_values,
    quantity_field="qty",
    reserved=(*SUBJECT_FIELDS, "psets."),
    iwps=_iwps_of_item,
)


def subjects() -> dict[str, TravelerSubject]:
    """Every record type a traveler may follow, by type. ``ModuleHookError`` when a module's
    entry does not resolve or one declares the scope item again."""
    declared = resolve_traveler_subjects()
    if SCOPE_ITEM in declared:
        raise ModuleHookError("a traveler subject is declared twice")
    return {SCOPE_ITEM: SCOPE_ITEM_SUBJECT, **declared}
