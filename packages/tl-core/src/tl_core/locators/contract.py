"""The locator contract: what every place index implements (ADR-0023 as amended by ADR-0033, 9).

Frozen when P2-MOD2 S2 merges. A change is a new ADR and an owner decision. The frozen names are
the ones in ``__all__`` below, the factory type ``(conn) -> Locator`` and ``Locator.locate``.

A locator answers where a record sits (drawing regions and model places, each as one ``tlf:1``
fragment). It never decides confidentiality: ``tl_core.locators.visible.visible_page`` checks the
record first and drops every hit on a document or model the reader may not read. The answer has
no total and no count of any kind.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Literal, Protocol, cast, runtime_checkable

from tl_core.locators.fragment import parse_fragment, print_fragment

if TYPE_CHECKING:
    from sqlalchemy import Connection

    from tl_core.confidentiality import Viewer

Kind = Literal["model", "drawing"]
KINDS: Final[tuple[Kind, ...]] = ("drawing", "model")
LABEL_MAX: Final = 120


class LocatorUnavailable(Exception):  # noqa: N818 -- the name is the contract (ADR-0023)
    """The index cannot answer now. ``retry_after`` is seconds. It never says why."""

    def __init__(self, retry_after: int) -> None:
        super().__init__("locator unavailable")
        self.retry_after = retry_after

    def __reduce__(self) -> tuple[type[LocatorUnavailable], tuple[int]]:
        return (LocatorUnavailable, (self.retry_after,))


class LocatorConfigError(Exception):
    """``TL_LOCATOR`` names no locator, or the one it names cannot be loaded (fail closed)."""


class BadCursor(ValueError):  # noqa: N818 -- the name is the contract (spec: ``bad_cursor``, 400)
    """The cursor is not one this server made for this request."""

    def __init__(self) -> None:
        super().__init__("bad cursor")

    def __reduce__(self) -> tuple[type[BadCursor], tuple[()]]:
        return (BadCursor, ())


@dataclass(frozen=True, slots=True)
class LocatorQuery:
    """What is asked: the record and the kinds wanted. Nothing the caller could pass otherwise."""

    record_id: str
    kinds: frozenset[Kind]


def _check_hit(label: object, confidence: object, matched_on: object, fragment: object) -> None:
    if not isinstance(label, str) or len(label) > LABEL_MAX:
        raise ValueError(f"label must be text of at most {LABEL_MAX} characters")
    if confidence is not None and (
        isinstance(confidence, bool)
        or not isinstance(confidence, (int, float))
        or not math.isfinite(confidence)
        or not 0 <= confidence <= 1
    ):
        raise ValueError("confidence must be 0 to 1 or None")
    if not isinstance(matched_on, str) or not matched_on:
        raise ValueError("matched_on must be non-empty text")
    if not isinstance(fragment, str):
        raise ValueError("fragment must be a canonical tlf:1 string")
    # ``parse_fragment`` raises ``FragmentError`` for a bad one; a form that is not canonical is bad
    if print_fragment(parse_fragment(fragment)) != fragment:
        raise ValueError("fragment must be a canonical tlf:1 string")


@dataclass(frozen=True, slots=True)
class DrawingHit:
    """A place on a drawing: ``document_id`` is the document, ``fragment`` a ``tlf:1/d`` string."""

    document_id: str
    fragment: str
    label: str
    confidence: float | None
    matched_on: str

    def __post_init__(self) -> None:
        _check_hit(self.label, self.confidence, self.matched_on, self.fragment)
        if not self.document_id:
            raise ValueError("document_id is required")


@dataclass(frozen=True, slots=True)
class ModelHit:
    """A place in a model: ``document_id`` is the model document (the class subject) and
    ``model_id`` the Models record; ``fragment`` is a ``tlf:1/m`` string."""

    document_id: str
    model_id: str
    fragment: str
    label: str
    confidence: float | None
    matched_on: str

    def __post_init__(self) -> None:
        _check_hit(self.label, self.confidence, self.matched_on, self.fragment)
        if not self.document_id or not self.model_id:
            raise ValueError("document_id and model_id are required")


Hit = DrawingHit | ModelHit


@dataclass(frozen=True, slots=True)
class LocatorPage:
    """One page of hits. ``index_as_of`` is the index's own stamp text; no total, no count."""

    hits: tuple[Hit, ...]
    index_as_of: str | None
    next_cursor: str | None

    def __post_init__(self) -> None:
        hits = cast("object", self.hits)
        if not isinstance(hits, tuple):
            raise ValueError("hits must be a tuple")


@runtime_checkable
class Locator(Protocol):
    """The one method. ``viewer`` is passed so a real index can push the filter down; the caller
    never relies on it. ``cursor`` is the index's own, opaque."""

    def locate(
        self, query: LocatorQuery, viewer: Viewer, *, limit: int, cursor: str | None
    ) -> LocatorPage: ...


#: What an entry point of the group ``throughline.locators`` names: it gets the request's
#: connection and returns the locator to ask (frozen with the Protocol, ADR-0033 decision 9).
LocatorFactory = Callable[["Connection"], Locator]


__all__ = [
    "KINDS",
    "LABEL_MAX",
    "BadCursor",
    "DrawingHit",
    "Hit",
    "Kind",
    "Locator",
    "LocatorFactory",
    "LocatorConfigError",
    "LocatorPage",
    "LocatorQuery",
    "LocatorUnavailable",
    "ModelHit",
]
