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

#: Words an adapter may never declare as its own: the confirm words and the stop-work verb. An
#: adapter that declared one would turn a confirm or a stop-work into an opt-out.
CONFIRM_WORDS: tuple[str, ...] = ("Y", "YES", "NO")
STOP_WORK_VERBS: tuple[str, ...] = ("HALT",)
FORBIDDEN_EXTRA_WORDS: frozenset[str] = frozenset((*CONFIRM_WORDS, *STOP_WORK_VERBS))

_FIRST_WORD = re.compile(r"[^\W_]+")


class ReservedWordError(ValueError):
    """A grammar verb equals a reserved word or begins with one."""


def _fold(text: str) -> str:
    """NFKC (full-width to plain), then accents and format characters dropped, then upper case.

    Format characters (Unicode ``Cf``: zero-width space, joiner, soft hyphen, bidi marks) are
    removed, so ``ST<ZWSP>OP`` is ``STOP``. Known gap, not fixed: a lookalike letter from another
    script (Cyrillic ``С``, ``О``, ``Т`` for Latin ones) is a different letter and does not match.
    """
    wide = unicodedata.normalize("NFKC", text)
    plain = "".join(
        c
        for c in unicodedata.normalize("NFD", wide)
        if not unicodedata.combining(c) and unicodedata.category(c) != "Cf"
    )
    return plain.upper()


def normalise_word(text: str) -> str:
    """``text`` folded (NFKC, accents, case), spaces collapsed, spaces and punctuation trimmed."""
    folded = " ".join(_fold(text).split())
    return re.sub(r"^[\W_]+|[\W_]+$", "", folded)


def first_word(text: str) -> str:
    """The normalised first word of a message ("" when it has none).

    The first word is the first run of letters and digits, so ``STOP-work`` reads as ``STOP`` and
    opts the sender out. That errs towards opting out and is kept on purpose; the stop-work verb
    is ``HALT``.
    """
    found = _FIRST_WORD.search(_fold(text))
    return found.group(0) if found else ""


def _extra_words(extra: Iterable[str]) -> frozenset[str]:
    """The adapter's declared words, folded; a confirm word or the stop-work verb is refused."""
    words = frozenset(normalise_word(w) for w in extra) - {""}
    clash = sorted(words & FORBIDDEN_EXTRA_WORDS)
    if clash:
        raise ReservedWordError(
            f"an adapter may not declare {clash[0]} as a reserved word "
            "(a confirm word or the stop-work verb)"
        )
    return words


def reserved_set(extra: Iterable[str] = ()) -> frozenset[str]:
    """Every reserved word: opt-outs, core words and the adapter's own ``extra`` words.

    Raises :class:`ReservedWordError` when ``extra`` holds ``Y``, ``YES``, ``NO`` or ``HALT``.
    """
    return frozenset((*OPT_OUT_WORDS, *CORE_WORDS, *_extra_words(extra)))


def is_opt_out(text: str, extra: Iterable[str] = ()) -> bool:
    """True when the first word of ``text`` is an opt-out word (or one of ``extra``).

    Raises :class:`ReservedWordError` when ``extra`` holds ``Y``, ``YES``, ``NO`` or ``HALT``.
    """
    return first_word(text) in {*OPT_OUT_WORDS, *_extra_words(extra)}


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
