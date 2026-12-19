"""The inbound grammar parse (P2-FIELD-T09; ADR-0037 d2, README D8, Sec-13).

``parse_line`` is the one deterministic reading of an inbound text in this slice: opt-out word,
``HELP``, ``START``, ``HALT <area or key>``, a bare ``Y``, a bare ``NO``, a record key, or free
text. It is pure: no state, no clock, and no import beyond the standard library and
``tl_core.channels.reserved``. The reserved-word check of S4 runs before it; S6b acts on the
``halt``, ``confirm`` and ``decline`` kinds.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from tl_core.channels.reserved import first_word, is_opt_out, normalise_word

#: The grammar's verbs. ``HALT`` is the stop-work verb; the rest are core or confirm words.
GRAMMAR_VERBS: tuple[str, ...] = ("HALT", "Y", "NO", "HELP", "START")
#: A halt target is cut here (never refused).
MAX_TARGET_CHARS = 120
#: Text is cut here first (the contract's inbound bound).
MAX_PARSE_CHARS = 4000
#: A record key's shape (at most 22 chars). Whether a key exists is S4's lookup, not this module's.
KEY_TOKEN = re.compile(r"[A-Z][A-Z0-9]{0,7}(?:-[A-Z0-9]{1,6}){1,2}")

_KEY_SEARCH_TOKENS = 20
_TRAILING_PUNCTUATION = ".,:;!?"
_HALT_TRIM = " ,:;.-"
_HALT_LENGTH = len("HALT")


@dataclass(frozen=True)
class Parsed:
    """One reading of an inbound text.

    ``target`` is the halt's area or key text in upper case (``halt``), the key token (``key``),
    and ``None`` for every other kind.
    """

    kind: Literal["opt_out", "help", "start", "halt", "confirm", "decline", "key", "free"]
    target: str | None = None


def parse_line(text: str, extra_reserved: Iterable[str] = ()) -> Parsed:
    """Read one inbound text. The first rule that holds answers.

    Raises :class:`tl_core.channels.ReservedWordError` when ``extra_reserved`` holds ``Y``, ``YES``,
    ``NO`` or ``HALT``.
    """
    text = text[:MAX_PARSE_CHARS]
    extra = tuple(extra_reserved)
    if is_opt_out(text, extra):
        return Parsed("opt_out")

    norm = normalise_word(text)
    head = first_word(text)
    if head in ("HELP", "INFO"):
        return Parsed("help")
    if head in ("START", "UNSTOP"):
        return Parsed("start")
    if head == "HALT":
        target = norm[_HALT_LENGTH:].strip(_HALT_TRIM)[:MAX_TARGET_CHARS] or None
        return Parsed("halt", target)
    if norm == "Y":
        return Parsed("confirm")
    if norm == "NO":
        return Parsed("decline")

    for token in norm.split()[:_KEY_SEARCH_TOKENS]:
        candidate = token.rstrip(_TRAILING_PUNCTUATION)
        if KEY_TOKEN.fullmatch(candidate):
            return Parsed("key", candidate)
    return Parsed("free")
