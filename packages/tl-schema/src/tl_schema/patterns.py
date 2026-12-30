"""Which regular expressions a schema package may carry.

A property's pattern runs inside a write, so one that backtracks for minutes stops every writer.
``pattern_problem`` refuses the shape that does it, a repeat whose turns can be cut in more than one
way (``(a+)+``, ``(a|aa)*``), and anything longer than ``MAX_PATTERN``; the validator does not match
a value longer than ``MAX_MATCHED``. This narrows the risk and does not end it: a run of repeats of
the same letter (``a*a*a*b``) still takes time that grows with a power of the value's length.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from importlib import import_module
from typing import Any, Final

# the parser of ``re`` itself: what it reads is what will run (no stubs, hence ``Any``)
_c: Any = import_module("re._constants")
_parser: Any = import_module("re._parser")
_compiler: Any = import_module("re._compiler")

MAX_PATTERN: Final = 200
#: A value longer than this never matches a pattern (it is reported, as any other mismatch).
MAX_MATCHED: Final = 300

LONG: Final = f"the pattern is longer than {MAX_PATTERN} characters"
NESTED: Final = (
    "the pattern repeats a part that can match the same text in more than one way; start that "
    "part with a character it does not contain and let one piece of it vary, as in (-[0-9]+)*"
)
LOOKS: Final = (
    "the pattern uses a back reference, looks ahead or behind, or sets a flag for one part only"
)

_REPEATS: Final[set[Any]] = {_c.MAX_REPEAT, _c.MIN_REPEAT, _c.POSSESSIVE_REPEAT}
_REFUSED: Final[set[Any]] = {_c.GROUPREF, _c.GROUPREF_EXISTS, _c.ASSERT, _c.ASSERT_NOT}


def pattern_problem(pattern: str) -> str | None:
    """Why ``pattern`` may not be used, in words; ``None`` when it may. A pattern that is no
    regular expression raises ``re.error``."""
    if len(pattern) > MAX_PATTERN:
        return LONG
    re.compile(pattern)
    parsed: Any = _parser.parse(pattern)
    for op, value in _walk(parsed):
        if op in _REFUSED or (op is _c.SUBPATTERN and (value[1] or value[2])):
            return LOOKS
        if op in _REPEATS and value[1] > 1 and not _one_way(value[2], parsed.state.flags):
            return NESTED
    return None


def _walk(items: Any) -> Iterator[tuple[Any, Any]]:
    """Every node of a parsed pattern, the parts of groups, repeats and choices included."""
    for op, value in items:
        yield op, value
        for part in _parts(op, value):
            yield from _walk(part)


def _parts(op: Any, value: Any) -> list[Any]:
    if op in _REPEATS:
        return [value[2]]
    if op is _c.SUBPATTERN:
        return [value[3]]
    if op is _c.BRANCH:
        return list(value[1])
    if op is _c.ATOMIC_GROUP:
        return [value]
    return []


def _one_way(body: Any, flags: int) -> bool:
    """Whether a text can be cut into turns of ``body`` in one way only, each matched in one way:
    choices are told apart by their first character, and every turn has the same length, or holds
    one part of varying length and starts with a character that no later place of it can match."""
    varying = 0
    for op, value in _walk(body):
        if op is _c.BRANCH and not _told_apart(value[1], flags):
            return False
        varying += op in _REPEATS and value[0] != value[1]
    low, high = body.getwidth()
    if low == high:
        return low > 0
    items = _flat(body)
    if varying > 1 or not items or items[0][0] is not _c.LITERAL:
        return False
    first = chr(items[0][1])
    return not any(_can_match(item, first, flags) for item in items[1:])


def _told_apart(choices: Any, flags: int) -> bool:
    """Whether each choice starts with a literal character of its own."""
    firsts: list[str] = []
    for choice in choices:
        items = _flat(choice)
        if not items or items[0][0] is not _c.LITERAL:
            return False
        firsts.append(chr(items[0][1]))
    return not any(
        _can_match((_c.LITERAL, ord(a)), b, flags)
        for index, a in enumerate(firsts)
        for b in firsts[index + 1 :]
    )


def _flat(body: Any) -> list[Any]:
    """The items of ``body`` with its groups opened (one with flags was refused before)."""
    out: list[Any] = []
    for op, value in body:
        out.extend(_flat(value[3]) if op is _c.SUBPATTERN else [(op, value)])
    return out


def _can_match(item: tuple[Any, Any], char: str, flags: int) -> bool:
    """Whether ``char`` can be matched anywhere in ``item`` (true when it cannot be told)."""
    op, value = item
    if op in (_c.LITERAL, _c.NOT_LITERAL, _c.IN, _c.ANY, _c.CATEGORY):
        one = _parser.SubPattern(_parser.State(), [item])
        one.state.flags = flags
        return _compiler.compile(one, flags).fullmatch(char) is not None
    if op is _c.AT:
        return False
    parts = _parts(op, value)
    return not parts or any(_can_match(inner, char, flags) for part in parts for inner in part)
