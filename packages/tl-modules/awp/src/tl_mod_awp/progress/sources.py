"""Progress sources: other modules say how much of a scope item is earned (P2-RT1 S5; ADR-0040 d20).

A source answers, per scope item, an exact earned fraction (``SourceFigure``) or ``None`` for "not
mine". The engine asks the sources in registration order, the first non-``None`` answer wins, and
an item no source claims is credited by the rules of credit exactly as before. A claimed item takes
no manual credit (one credit path per item). The registry is process-wide: a module registers its
source when its spec loads; a second source of the same name replaces the first.

One scope item takes credit one way: the module that starts a second way asks ``taken_by_other``
first and refuses with ``MSG_TAKEN``. That answer is a yes or a no and counts records the person
may not read (owner, 2026-12-30), so the text names nothing.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import TYPE_CHECKING, Final, Protocol, runtime_checkable

from sqlalchemy import Connection

if TYPE_CHECKING:
    from tl_mod_awp.progress.engine import ScopeItemRow

MSG_TAKEN: Final = "scope item takes credit another way"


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


@runtime_checkable
class HolderSource(Protocol):
    """The optional part of a source whose figure follows records under the scope item."""

    def holders(self, conn: Connection, record_id: str) -> list[str]:
        """The ids of the scope items the record feeds. Rows only: no viewer."""
        ...


@runtime_checkable
class TakingSource(Protocol):
    """The optional part of a source that can have started on a scope item."""

    def takes(self, conn: Connection, scope_item_id: str) -> bool:
        """Whether the scope item earns this way. Rows only: no viewer."""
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


def holders(conn: Connection, record_id: str) -> list[str]:
    """The scope items ``record_id`` feeds, over every source that has ``holders``, each once. For
    a recompute only: the ids may name records the caller cannot read; never put one in an
    answer."""
    found: dict[str, None] = {}
    for source in sources():
        if isinstance(source, HolderSource):
            found.update(dict.fromkeys(source.holders(conn, record_id)))
    return list(found)


def taken_by_other(conn: Connection, scope_item_id: str, own: str) -> bool:
    """Whether any source but ``own`` takes credit on the scope item."""
    return any(
        source.takes(conn, scope_item_id)
        for source in sources()
        if source.name != own and isinstance(source, TakingSource)
    )


__all__ = [
    "MSG_TAKEN",
    "HolderSource",
    "ProgressSource",
    "SourceFigure",
    "TakingSource",
    "claim",
    "clear_sources",
    "holders",
    "register_source",
    "sources",
    "taken_by_other",
]
