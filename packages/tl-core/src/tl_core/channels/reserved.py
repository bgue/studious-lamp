"""The reserved opt-out words and the collision check (ADR-0037 d2).

A message whose first word is a reserved opt-out word is only an opt-out; no grammar verb may equal
a reserved word or begin with one, so a stop-work word can never be read as an opt-out. ``HALT`` is
the stop-work verb. ``Y``, ``YES`` and ``NO`` are the confirm words and are not reserved. No grammar
is built here: this module owns the word data and the check a grammar's list must pass.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

#: Carrier opt-out words, plus ``ARRET`` (the French word on Canadian carriers).
OPT_OUT_WORDS: tuple[str, ...] = (
    "STOP",
    "STOPALL",
    "UNSUBSCRIBE",
    "CANCEL",
    "END",
    "QUIT",
    "ARRET",
)
#: What a chat adapter adds (it declares them in ``reserved_optout_words``).
CHAT_OPT_OUT_WORDS: tuple[str, ...] = ("LEAVE",)
#: Words core answers itself; reserved, but not opt-outs.
CORE_WORDS: tuple[str, ...] = ("HELP", "INFO", "START", "UNSTOP")
#: The only reserved words a grammar may use, exactly, as the core words they are.
GRAMMAR_CORE_VERBS: frozenset[str] = frozenset({"HELP", "START"})

_FIRST_WORD = re.compile(r"[^\W_]+")


class ReservedWordError(ValueError):
    """A grammar verb equals a reserved word or begins with one."""


def _fold(text: str) -> str:
    """NFKC (full-width to plain), then accents dropped, then upper case."""
    wide = unicodedata.normalize("NFKC", text)
    plain = "".join(c for c in unicodedata.normalize("NFD", wide) if not unicodedata.combining(c))
    return plain.upper()


def normalise_word(text: str) -> str:
    """``text`` folded (NFKC, accents, case), spaces collapsed, spaces and punctuation trimmed."""
    folded = " ".join(_fold(text).split())
    return re.sub(r"^[\W_]+|[\W_]+$", "", folded)


def first_word(text: str) -> str:
    """The normalised first word of a message ("" when it has none)."""
    found = _FIRST_WORD.search(_fold(text))
    return found.group(0) if found else ""


def reserved_set(extra: Iterable[str] = ()) -> frozenset[str]:
    """Every reserved word: opt-outs, core words and the adapter's own ``extra`` words."""
    return frozenset((*OPT_OUT_WORDS, *CORE_WORDS, *(normalise_word(w) for w in extra))) - {""}


def is_opt_out(text: str, extra: Iterable[str] = ()) -> bool:
    """True when the first word of ``text`` is an opt-out word (or one of ``extra``)."""
    words = {*OPT_OUT_WORDS, *(normalise_word(w) for w in extra)} - {""}
    return first_word(text) in words


def check_grammar_verbs(verbs: Iterable[str], extra: Iterable[str] = ()) -> None:
    """Raise :class:`ReservedWordError` for a verb that equals a reserved word or begins with one.

    ``HELP`` and ``START``, exactly, are the core words and pass. ``extra`` holds an adapter's
    declared words.
    """
    reserved = reserved_set(extra)
    for verb in verbs:
        word = normalise_word(verb)
        if not word:
            raise ReservedWordError(f"verb {verb!r} is empty")
        if word in GRAMMAR_CORE_VERBS:
            continue
        for member in sorted(reserved):
            if word.startswith(member):
                raise ReservedWordError(
                    f"verb {verb!r} equals or begins with the reserved word {member}"
                )
