"""Finding the active locator (ADR-0023 decision 2 as amended by ADR-0033, 9).

Entry-point group ``throughline.locators``. Each entry point names a **factory** ``(conn) ->
Locator``: ``conn`` is the connection of the request, so an index that reads the ledger (the
built-in ``xref``) reads it as the request does. One locator is active, chosen by the environment
variable ``TL_LOCATOR``:

* ``none`` (the default) answers no hits, and the clients do not offer the panel;
* ``fake`` is ``tl_core.locators.fake``, for development and tests;
* any other value must be the name of an installed entry point; an unknown name, or one that does
  not load, raises :class:`LocatorConfigError` when first asked (fail closed; the text names the
  setting and never the reason).

The entry points are read once for the process. ``use_locators`` swaps the table for a test.
``locator_offered`` says how the server is set up (False for ``none`` only), never what exists.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from importlib.metadata import entry_points
from typing import TYPE_CHECKING, Final, cast

from tl_core.locators.contract import (
    Locator,
    LocatorConfigError,
    LocatorFactory,
    LocatorPage,
    LocatorQuery,
)

if TYPE_CHECKING:
    from sqlalchemy import Connection

    from tl_core.confidentiality import Viewer

log = logging.getLogger(__name__)

GROUP: Final = "throughline.locators"
ENV: Final = "TL_LOCATOR"
NONE: Final = "none"

_loaded: dict[str, LocatorFactory] | None = None


class NoLocator:
    """The default: no index, no hits."""

    def locate(
        self, query: LocatorQuery, viewer: Viewer, *, limit: int, cursor: str | None
    ) -> LocatorPage:
        return LocatorPage(hits=(), index_as_of=None, next_cursor=None)


def _table() -> dict[str, LocatorFactory]:
    global _loaded  # noqa: PLW0603 -- read once per process, as the spec says
    if _loaded is None:
        found: dict[str, LocatorFactory] = {}
        for entry in sorted(entry_points(group=GROUP), key=lambda e: e.name):
            try:
                found[entry.name] = entry.load()
            except Exception as exc:
                log.warning("locator %r cannot be loaded: %s", entry.name, exc, exc_info=True)
                continue  # asked for by name, it is then unknown: fail closed
        _loaded = found
    return _loaded


@contextmanager
def use_locators(table: Mapping[str, LocatorFactory]) -> Generator[None]:
    """For a test: the table of factories is ``table`` inside the block and what it was after."""
    global _loaded  # noqa: PLW0603
    saved = _loaded
    _loaded = dict(table)
    try:
        yield
    finally:
        _loaded = saved


def locator_name() -> str:
    """The name ``TL_LOCATOR`` gives; ``none`` when it is unset or empty."""
    return os.environ.get(ENV, "").strip() or NONE


def locator_offered() -> bool:
    """False for ``none`` only. Clients use it to hide the panel."""
    return locator_name() != NONE


def build_locator(conn: Connection) -> Locator:
    """The active locator for this request. Raises :class:`LocatorConfigError` for an unknown name
    or one whose factory fails."""
    name = locator_name()
    if name == NONE:
        return NoLocator()
    factory = _table().get(name)
    if factory is None:
        raise LocatorConfigError(f"{ENV} names no locator")
    try:
        built = factory(conn)
    except Exception as exc:
        log.warning("locator %r cannot be built: %s", name, exc, exc_info=True)
        raise LocatorConfigError(f"{ENV} names a locator that cannot be built") from None
    produced = cast("object", built)
    if not isinstance(produced, Locator):
        raise LocatorConfigError(f"{ENV} names a locator that cannot be built")
    return built


__all__ = [
    "ENV",
    "GROUP",
    "NONE",
    "NoLocator",
    "build_locator",
    "locator_name",
    "locator_offered",
    "use_locators",
]
