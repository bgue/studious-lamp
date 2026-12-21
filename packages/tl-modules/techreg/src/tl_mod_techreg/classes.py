"""The class of an item (ADR-0016, design 2.5 and F7).

An item is its own confidentiality source: ``class`` is NULL for an internal item and ``restricted``
otherwise. The class of a child is copied from its parent at create and travels in ``Item.Created``;
``Item.ClassSet`` changes one item and the projector reads it from the item's own stream, so a
rebuild recomputes every class from the ledger.
"""

from __future__ import annotations

from sqlalchemy import Connection, text

from tl_mod_techreg.names import INTERNAL, ITEM_TABLE, RESTRICTED

_CLASS_SQL = text(f"SELECT class FROM {ITEM_TABLE} WHERE id = :id")


def normal(value: str | None) -> str | None:
    """``None`` for internal (NULL or the word), ``restricted`` otherwise. Any other word is
    refused: the register has no ``privileged`` class (design 2.3)."""
    if value is None or value == INTERNAL:
        return None
    if value == RESTRICTED:
        return RESTRICTED
    raise ValueError("an item is internal or restricted")


def child_class(conn: Connection, parent_id: str) -> str | None:
    """The class a child of ``parent_id`` takes: the parent's (``None`` is internal). The caller
    has already read the parent as the viewer (a hidden parent is never asked about here)."""
    found = conn.execute(_CLASS_SQL, {"id": parent_id}).first()
    if found is None:
        raise LookupError(f"no register item {parent_id!r}")
    return normal(found[0])
