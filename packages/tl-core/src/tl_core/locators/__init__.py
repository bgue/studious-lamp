"""Locators: the ``tlf:1`` fragment that names a place in a model or on a drawing (ADR-0033), the
``Locator`` contract every place index implements, its registry and fake, and ``visible_page``,
the one function that makes any of them safe to show (ADR-0023, P2-MOD2 S2).

``tl_core.locators.fragment`` (``parse_fragment``, ``print_fragment``, ``REFUSAL_TEXT``) is imported
from its own module.
"""

from tl_core.locators.contract import (
    BadCursor,
    DrawingHit,
    Hit,
    Kind,
    Locator,
    LocatorConfigError,
    LocatorFactory,
    LocatorPage,
    LocatorQuery,
    LocatorUnavailable,
    ModelHit,
)
from tl_core.locators.fake import FakeLocator
from tl_core.locators.registry import build_locator, locator_offered, use_locators
from tl_core.locators.visible import visible_page

__all__ = [
    "BadCursor",
    "DrawingHit",
    "FakeLocator",
    "Hit",
    "Kind",
    "Locator",
    "LocatorConfigError",
    "LocatorFactory",
    "LocatorPage",
    "LocatorQuery",
    "LocatorUnavailable",
    "ModelHit",
    "build_locator",
    "locator_offered",
    "use_locators",
    "visible_page",
]
