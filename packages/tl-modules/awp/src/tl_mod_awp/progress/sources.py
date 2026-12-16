"""Progress sources: other modules say how much of a scope item is earned (P2-RT1 S5; ADR-0040 d20).

A source answers, per scope item, an exact earned fraction (``SourceFigure``) or ``None`` for "not
mine". The engine asks the sources in registration order, the first non-``None`` answer wins, and
an item no source claims is credited by the rules of credit exactly as before. A claimed item takes
no manual credit (one credit path per item). The registry is process-wide: a module registers its
source when its spec loads; a second source of the same name replaces the first.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import TYPE_CHECKING, Protocol

from sqlalchemy import Connection

if TYPE_CHECKING:
    from tl_mod_awp.progress.engine import ScopeItemRow


@dataclass(frozen=True)
class SourceFigure:
    """What a source earned of one item: ``fraction`` of 0 to 1 (exact), the names of the steps
    earned and the name of the source."""

    fraction: Fraction
    steps: tuple[str, ...]
    source: str


class ProgressSource(Protocol):
    """A source of earned progress. ``item_fraction`` reads rows only (no viewer: rule 1)."""

    name: str

    def item_fraction(self, conn: Connection, item: ScopeItemRow) -> SourceFigure | None:
        """The figure of ``item``, or ``None`` when this source has none for it."""
        ...


_REGISTRY: dict[str, ProgressSource] = {}


def register_source(source: ProgressSource) -> None:
    """Add ``source``; one of the same name is replaced (it keeps its place in the order)."""
    _REGISTRY[source.name] = source


def sources() -> tuple[ProgressSource, ...]:
    """The registered sources in registration order."""
    return tuple(_REGISTRY.values())


def clear_sources() -> None:
    """Empty the registry (for tests, which must restore it)."""
    _REGISTRY.clear()


def claim(conn: Connection, item: ScopeItemRow) -> SourceFigure | None:
    """The first claiming source's answer, clamped to 0 to 1; ``None`` when none claims."""
    for source in sources():
        found = source.item_fraction(conn, item)
        if found is not None:
            fraction = min(max(found.fraction, Fraction(0)), Fraction(1))
            return SourceFigure(fraction=fraction, steps=found.steps, source=found.source)
    return None


__all__ = [
    "ProgressSource",
    "SourceFigure",
    "claim",
    "clear_sources",
    "register_source",
    "sources",
]
