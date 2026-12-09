"""The one rule for an external address (ADR-0033 decision 3).

An external model or scope holds one address and no bytes. The server never fetches, proxies,
caches, signs or checks it, so this function reads the text only: nothing is resolved.
"""

from __future__ import annotations

import unicodedata
from urllib.parse import urlsplit

from tl_mod_models.errors import MSG_LOCATOR

MAX_LOCATOR = 2000


class LocatorError(ValueError):
    """The text is not an acceptable external address (one fixed message)."""

    def __init__(self) -> None:
        super().__init__(MSG_LOCATOR)


def check_locator(text: str) -> str:
    """The address unchanged when it is an https address of at most 2 000 characters with a host,
    no user or password part, no whitespace, control or format character and no backslash;
    ``LocatorError`` (the one refusal text) otherwise."""
    if not isinstance(text, str) or not text or len(text) > MAX_LOCATOR:  # pyright: ignore[reportUnnecessaryIsInstance]
        raise LocatorError
    if text[:8].lower() != "https://" or "\\" in text:
        raise LocatorError
    for char in text:
        if char.isspace() or unicodedata.category(char) in {"Cc", "Cf", "Cs", "Co", "Cn"}:
            raise LocatorError
    try:
        parts = urlsplit(text)
        host = parts.hostname
        parts.port  # noqa: B018  (a bad port raises ValueError)
    except ValueError:
        raise LocatorError from None
    if not host or "@" in parts.netloc:  # the prefix test above fixed the scheme
        raise LocatorError
    return text
