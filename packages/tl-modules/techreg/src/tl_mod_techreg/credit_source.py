"""The register members of a scope item as a source of earned progress (P2-REGISTER S7a).

A member is an Active, non-voided item with a live ``belongs_to`` link to the scope item that a
register command wrote (link source ``rule``; a generic link command cannot write one). A scope
item with members is earned as ``sum(credit_qty x fraction) / sum(credit_qty)`` over them, exact;
``fraction`` is the route's credit weight over the confirmed steps of the member's traveler
(``subject_fractions``), 0 without one. A member with no quantity is in neither sum. No member, or
a zero sum, is ``None``: the rules of credit stand.

A scope item takes credit one way: ``path_taken`` refuses a member where a traveler is, or where
members of another item type are (their quantities are of another unit). Only the type is compared:
members of one type measured before and after a pack changed its credit unit do add up.

**No viewer is applied**, to the members or to their travelers: neither the figure nor the refusal
depends on who asks. This is the one unfiltered read of the register (owner, 2026-12-30). It gives
the engine a fraction, a command a yes or no, and the recompute the ids of scope items; no key,
name, count, id or error text of a member leaves this file. Every read that returns, lists or
names an item keeps its filter.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from fractions import Fraction
from typing import Final

from sqlalchemy import Connection, text
from tl_core.ledger import Event
from tl_core.services.commands import Command
from tl_core.uow import UnitOfWork
from tl_mod_awp.progress.engine import ScopeItemRow
from tl_mod_awp.progress.sources import SourceFigure, register_source, taken_by_other
from tl_mod_route.credit_source import recompute_scope_items, subject_fractions
from tl_mod_route.credit_source import register as register_travelers

from tl_mod_techreg.names import (
    ACTIVE,
    ITEM_REVISED,
    ITEM_TABLE,
    SCOPE_ITEM_RELATION,
)

SOURCE_NAME: Final = "techreg.members"
_RULE: Final = "rule"

_OF_MEMBERS = (
    f"FROM cur_links l JOIN {ITEM_TABLE} t ON t.id = l.from_id "
    "JOIN cur_core_record r ON r.id = t.id "
    "WHERE l.to_id = :scope_item AND l.relation = :relation AND l.source = :source "
    "AND l.status = 'active' AND r.voided = :voided AND COALESCE(r.status, :active) = :active"
)
_MEMBERS_SQL = text(f"SELECT t.id AS id, t.credit_qty AS credit_qty {_OF_MEMBERS}")
_ANY_SQL = text(f"SELECT 1 {_OF_MEMBERS} LIMIT 1")
_OTHER_TYPE_SQL = text(f"SELECT 1 {_OF_MEMBERS} AND t.item_type <> :item_type LIMIT 1")
#: Of an item in any state: a voided or superseded one has just stopped counting there.
_HOLDERS_SQL = text(
    f"SELECT l.to_id FROM cur_links l JOIN {ITEM_TABLE} t ON t.id = l.from_id "
    "WHERE l.from_id = :item AND l.relation = :relation AND l.source = :source "
    "AND l.status = 'active' ORDER BY l.to_id"
)


def _of_members(scope_item_id: str) -> dict[str, object]:
    return {
        "scope_item": scope_item_id,
        "relation": SCOPE_ITEM_RELATION,
        "source": _RULE,
        "voided": False,
        "active": ACTIVE,
    }


class MemberSource:
    """``ProgressSource``, ``HolderSource`` and ``TakingSource`` of the register."""

    name = SOURCE_NAME

    def item_fraction(self, conn: Connection, item: ScopeItemRow) -> SourceFigure | None:
        params = _of_members(item.id)
        quantities = {
            str(r.id): Fraction(Decimal(str(r.credit_qty)))
            for r in conn.execute(_MEMBERS_SQL, params)
            if r.credit_qty is not None
        }
        total = sum(quantities.values(), Fraction(0))
        if total == 0:
            return None
        earned = subject_fractions(conn, list(quantities))
        done = sum((quantities[i] * share for i, share in earned.items()), Fraction(0))
        return SourceFigure(fraction=done / total, steps=(), source=SOURCE_NAME)

    def takes(self, conn: Connection, scope_item_id: str) -> bool:
        """A member exists, with or without a quantity."""
        return conn.execute(_ANY_SQL, _of_members(scope_item_id)).first() is not None

    def holders(self, conn: Connection, record_id: str) -> list[str]:
        params = {"item": record_id, "relation": SCOPE_ITEM_RELATION, "source": _RULE}
        return [str(r[0]) for r in conn.execute(_HOLDERS_SQL, params)]


MEMBER_SOURCE: Final = MemberSource()


def register() -> None:
    """Register the members after the travelers (idempotent): the engine takes the first source
    that claims a scope item, so one with a traveler of its own is earned by the traveler."""
    register_travelers()
    register_source(MEMBER_SOURCE)


def path_taken(conn: Connection, scope_item_id: str, item_type: str) -> bool:
    """Whether an item of ``item_type`` may not join the scope item: it takes credit another way,
    or has members of another item type. A yes or no, the only thing that leaves the read."""
    if taken_by_other(conn, scope_item_id, SOURCE_NAME):
        return True
    params = {**_of_members(scope_item_id), "item_type": item_type}
    return conn.execute(_OTHER_TYPE_SQL, params).first() is not None


def moved_quantity(events: Iterable[Event]) -> bool:
    """Whether a revise among ``events`` moved a quantity."""
    return any(
        e.event_type == ITEM_REVISED and "credit_qty" in e.payload["changes"] for e in events
    )


def scope_items_of(conn: Connection, *item_ids: str) -> list[str]:
    """The scope items the items feed, for ``recompute``."""
    return [s for item in item_ids for s in MEMBER_SOURCE.holders(conn, item)]


def recompute(uow: UnitOfWork, cmd: Command, scope_items: Iterable[str]) -> list[Event]:
    """The packages of ``scope_items`` recorded again, each once."""
    return recompute_scope_items(uow, cmd, scope_items)


__all__ = [
    "MEMBER_SOURCE",
    "SOURCE_NAME",
    "MemberSource",
    "moved_quantity",
    "path_taken",
    "recompute",
    "register",
    "scope_items_of",
]
