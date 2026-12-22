"""The rules of an item type, read through one seam (D5; ADR-0043).

``CreateItem`` knows nothing of packages: it asks ``current_rules().rule(conn, scope, pack,
item_type)`` and gets an ``ItemTypeRule`` or ``None``. S1 ships ``StaticRules`` (a fixed table of
rules, for tests and for a project that adopts nothing yet); the adopted package's
``techreg.item_types`` section replaces it in S2 without touching ``CreateItem``.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Final, Literal, Protocol

from sqlalchemy import Connection

NumberingKind = Literal["external", "composed", "allocated"]
NUMBERING_KINDS: Final = ("external", "composed", "allocated")


@dataclass(frozen=True)
class NumberingRule:
    """How the key of an item of the type is made (design 3.4).

    ``external``: the key is given as it is. ``composed``: ``{parent.key}-{local}``. ``allocated``:
    ``{parent.key}-FW{seq:02}`` through the allocator. ``field`` is the rule a field-added item of
    the type takes when it differs from the import rule (a weld is composed by import and
    ``allocated`` in the field); ``CreateItem`` is the field door.
    """

    rule: NumberingKind
    field: NumberingKind | None = None

    @property
    def for_create(self) -> NumberingKind:
        return self.field or self.rule


@dataclass(frozen=True)
class CreditRule:
    """The unit of an item's credit quantity and, optionally, where the quantity is read from
    (``psets.<pset>.<property>`` of the item's own values). With neither, a ``count`` is 1."""

    unit: str
    source: str | None = None


@dataclass(frozen=True)
class ItemTypeRule:
    key: str
    parents: tuple[str, ...]
    numbering: NumberingRule
    required_psets: tuple[str, ...] = ()
    credit: CreditRule = field(default_factory=lambda: CreditRule("count"))


class PackRules(Protocol):
    def rule(
        self, conn: Connection, scope: str, pack: str, item_type: str
    ) -> ItemTypeRule | None: ...


class StaticRules:
    """A fixed table of rules, the same for every scope and pack."""

    def __init__(self, rules: Iterable[ItemTypeRule] = ()) -> None:
        self._rules = {r.key: r for r in rules}

    def rule(self, conn: Connection, scope: str, pack: str, item_type: str) -> ItemTypeRule | None:
        return self._rules.get(item_type)


_RULES: ContextVar[PackRules | None] = ContextVar("tl_techreg_rules", default=None)
_NONE: Final = StaticRules()


def current_rules() -> PackRules:
    """The rules ``CreateItem`` reads: none known until a package (S2) or a test supplies them."""
    found = _RULES.get()
    return _NONE if found is None else found


@contextmanager
def installed(rules: PackRules) -> Iterator[None]:
    """Read ``rules`` inside the block (``tl_mod_techreg.testing.use_rules`` wraps it)."""
    token = _RULES.set(rules)
    try:
        yield
    finally:
        _RULES.reset(token)
