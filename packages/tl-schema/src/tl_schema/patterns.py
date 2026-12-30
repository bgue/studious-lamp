"""Matching a pattern somebody else wrote, in bounded time.

A schema package, a type package, a setting and a document schema carry regular expressions, and
they run inside a write. ``re`` tries one way through a pattern after another, so nine characters
(``a*a*a*a*b``) can hold every writer up for half a minute. ``found`` never does that. It counts
the ways ``re`` could have to try: few enough, and ``re`` answers. Otherwise a second matcher
follows every way at once, one step for each state and character. What neither can do within the
budget (a back reference or a look-around in a costly pattern, thousands of repeats) is not
matched at all: ``found`` returns ``None``, and the caller refuses the value, not the package.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from functools import lru_cache
from importlib import import_module
from typing import Any, Final

# the parser of ``re`` itself: what it reads is what will run (no stubs, hence ``Any``)
_c: Any = import_module("re._constants")
_parser: Any = import_module("re._parser")
_compiler: Any = import_module("re._compiler")

MAX_PATTERN: Final = 200
#: Steps ``re`` may need at worst (about 50 million a second) and steps of the second matcher
#: (about a million a second) for one value.
RE_STEPS: Final = 4_000_000
STATE_STEPS: Final = 200_000
MAX_STATES: Final = 5_000
#: The value length a new pattern must be able to deal with (``pattern_problem``).
TYPICAL: Final = 100

LONG: Final = f"the pattern is longer than {MAX_PATTERN} characters"
COSTLY: Final = (
    "the pattern takes too long to match; use fewer nested repeats and no back references or "
    "look-arounds"
)
NOT_CHECKED: Final = "cannot be checked against its pattern in the time allowed"

_MANY: Final = 10**12
_REPEATS: Final[set[Any]] = {_c.MAX_REPEAT, _c.MIN_REPEAT, _c.POSSESSIVE_REPEAT}
_ONE_CHARACTER: Final[set[Any]] = {_c.LITERAL, _c.NOT_LITERAL, _c.IN, _c.ANY}


@lru_cache(maxsize=1024)
def _parsed(pattern: str) -> Any:
    return _parser.parse(pattern)


# --- what ``re`` could need ----------------------------------------------------------------------


def _effort(body: Any, size: int) -> tuple[int, int]:
    """At most how many ways ``re`` can leave ``body`` on ``size`` characters, and how many steps
    all of them take together. What follows an item is tried once for each way out of it."""
    ways, steps = 1, 0
    for op, value in body:
        more, longer = _effort_of(op, value, size)
        ways, steps = min(ways * more, _MANY), min(steps + ways * longer, _MANY)
    return ways, steps


def _effort_of(op: Any, value: Any, size: int) -> tuple[int, int]:
    if op in _REPEATS:
        return _effort_of_repeat(value, size)
    if op is _c.SUBPATTERN:
        return _effort(value[3], size)
    if op is _c.ATOMIC_GROUP:
        return _effort(value, size)
    if op in (_c.ASSERT, _c.ASSERT_NOT):
        return _effort(value[1], size)
    if op in (_c.BRANCH, _c.GROUPREF_EXISTS):
        each = [_effort(choice, size) for choice in _choices(op, value)]
        return max(sum(w for w, _ in each), 1) + 1, sum(s for _, s in each) + 1
    return 1, size + 1 if op is _c.GROUPREF else 1


def _choices(op: Any, value: Any) -> list[Any]:
    parts: Any = value[1] if op is _c.BRANCH else value[1:]
    return [part for part in parts if part is not None]


def _effort_of_repeat(value: Any, size: int) -> tuple[int, int]:
    low, high, body = int(value[0]), int(value[1]), value[2]
    ways, steps = _effort(body, size)
    # a turn that takes a character ends with the text; one that takes none can go on to ``low``
    least = low if body.getwidth()[0] == 0 else min(low, size + 1)
    most = max(least, min(high, size + 1))
    if ways == 1:
        return most - least + 1, min((steps + 1) * most + 1, _MANY)
    if most > 40:
        return _MANY, _MANY
    turns = [ways**turn for turn in range(most + 1)]  # the ways to have made that many turns
    return min(sum(turns[least:]), _MANY), min(sum(turns) * (steps + 1), _MANY)


def re_is_cheap(pattern: str, size: int) -> bool:
    """Whether ``re`` itself answers fast for a text of ``size`` characters, whatever the text."""
    parsed = _parsed(pattern)
    ways, steps = _effort(parsed, size)
    starts = 1 if _starts_at_the_start(parsed) else size + 1
    return (ways + steps) * starts + size <= RE_STEPS


def _starts_at_the_start(parsed: Any) -> bool:
    if len(parsed) == 0 or parsed[0][0] is not _c.AT:
        return False
    place = parsed[0][1]
    return place is _c.AT_BEGINNING_STRING or (
        place is _c.AT_BEGINNING and not parsed.state.flags & re.MULTILINE
    )


# --- the matcher that follows every way at once --------------------------------------------------


class _Machine:
    """The states of a pattern. A state holds a test of one character and the next state, a test
    of a place (an anchor) and the next state, or only the states it leads to."""

    def __init__(self, parsed: Any) -> None:
        self.tests: list[Callable[[str], bool] | None] = []
        self.places: list[re.Pattern[str] | None] = []
        self.leads: list[tuple[int, ...]] = []
        self.end = self._add()
        self.start = self._build(parsed, self.end, parsed.state.flags)

    def _add(
        self,
        leads: tuple[int, ...] = (),
        test: Callable[[str], bool] | None = None,
        place: re.Pattern[str] | None = None,
    ) -> int:
        if len(self.leads) >= MAX_STATES:
            raise OverflowError
        self.leads.append(leads)
        self.tests.append(test)
        self.places.append(place)
        return len(self.leads) - 1

    def _build(self, body: Any, after: int, flags: int) -> int:
        """Add the states of ``body``, which lead on to ``after``; the first of them."""
        for op, value in reversed(list(body)):
            after = self._build_one(op, value, after, flags)
        return after

    def _build_one(self, op: Any, value: Any, after: int, flags: int) -> int:
        if op in _ONE_CHARACTER:
            return self._add((after,), test=_tester(_single(op, value, flags)))
        if op is _c.AT:
            return self._add((after,), place=_single(op, value, flags))
        if op is _c.SUBPATTERN:
            _group, more, less, body = value
            return self._build(body, after, (flags | more) & ~less)
        if op is _c.BRANCH:
            return self._add(tuple(self._build(choice, after, flags) for choice in value[1]))
        if op in (_c.MAX_REPEAT, _c.MIN_REPEAT):
            return self._build_repeat(value, after, flags)
        raise NotImplementedError(str(op))

    def _build_repeat(self, value: Any, after: int, flags: int) -> int:
        low, high, body = int(value[0]), value[1], value[2]
        if high is _c.MAXREPEAT:
            again = self._add()
            self.leads[again] = (self._build(body, again, flags), after)
            after = again
        else:
            out = after
            for _ in range(int(high) - low):
                before = len(self.leads)
                turn = self._build(body, after, flags)
                if len(self.leads) == before:
                    break  # the body is empty: more turns add nothing
                after = self._add((turn, out))
        for _ in range(low):
            before = len(self.leads)
            after = self._build(body, after, flags)
            if len(self.leads) == before:
                break
        return after

    def _reach(self, states: list[int], text: str, place: int) -> tuple[set[int], int]:
        """``states`` and all they lead to at ``place`` without taking a character; the steps."""
        seen: set[int] = set()
        steps = 0
        while states:
            state = states.pop()
            steps += 1
            if state in seen:
                continue
            seen.add(state)
            if self.tests[state] is None:
                rule = self.places[state]
                if rule is None or rule.match(text, place) is not None:
                    states.extend(self.leads[state])
        return seen, steps

    def finds(self, text: str, *, full: bool) -> bool | None:
        """As ``found``; ``None`` once it has taken ``STATE_STEPS`` steps without an answer."""
        steps = 0
        now: list[int] = [self.start]
        for place in range(len(text) + 1):
            if not full:
                now.append(self.start)
            seen, more = self._reach(now, text, place)
            steps += more
            if self.end in seen and (not full or place == len(text)):
                return True
            if place == len(text) or (full and not seen):
                return False
            if steps > STATE_STEPS:
                return None
            char = text[place]
            now = []
            for state in seen:
                test = self.tests[state]
                if test is not None and test(char):
                    now.extend(self.leads[state])
        return False


def _single(op: Any, value: Any, flags: int) -> re.Pattern[str]:
    """A pattern of this one item, compiled by ``re``: its meaning is that of ``re``."""
    one = _parser.SubPattern(_parser.State(), [(op, value)])
    one.state.flags = flags
    compiled: re.Pattern[str] = _compiler.compile(one, flags)
    return compiled


def _tester(single: re.Pattern[str]) -> Callable[[str], bool]:
    known: dict[str, bool] = {}

    def test(char: str) -> bool:
        answer = known.get(char)
        if answer is None:
            answer = single.fullmatch(char) is not None
            if len(known) < 256:
                known[char] = answer
        return answer

    return test


@lru_cache(maxsize=256)
def _machine(pattern: str) -> _Machine | None:
    try:
        return _Machine(_parsed(pattern))
    except (OverflowError, NotImplementedError):
        return None


# --- the doors -----------------------------------------------------------------------------------


def _fits(machine: _Machine | None, size: int) -> bool:
    return machine is not None and len(machine.leads) * (size + 1) <= STATE_STEPS


def found(pattern: str, text: str, *, full: bool = False) -> bool | None:
    """Whether ``pattern`` matches in ``text`` as ``re.search`` says (``full``: ``re.fullmatch``),
    or ``None`` when that cannot be told in bounded time, or the pattern is no pattern."""
    try:
        if re_is_cheap(pattern, len(text)):
            rule = re.compile(pattern)
            return (rule.fullmatch(text) if full else rule.search(text)) is not None
    except (re.error, OverflowError, RecursionError):
        return None
    machine = _machine(pattern)
    return None if machine is None else machine.finds(text, full=full)


def pattern_problem(pattern: str) -> str | None:
    """Why a new pattern may not be written, in words; ``None`` when it may. Only for a door where
    somebody writes it: what is stored stays readable, and ``found`` is safe with any pattern."""
    if len(pattern) > MAX_PATTERN:
        return LONG
    try:
        re.compile(pattern)
        cheap = re_is_cheap(pattern, TYPICAL)
    except (re.error, OverflowError, RecursionError) as exc:
        return f"the pattern is not a regular expression: {exc}"
    return None if cheap or _fits(_machine(pattern), TYPICAL) else COSTLY


def checked_validator(document: Any, **options: Any) -> Any:
    """A JSON Schema validator (draft 2020-12) of ``document`` whose ``pattern`` is ``found``."""
    # imported here for start time: jsonschema's format extras are slow to import
    from jsonschema import Draft202012Validator, validators
    from jsonschema.exceptions import ValidationError

    def pattern(validator: Any, expression: str, instance: Any, _schema: Any) -> Any:
        if not validator.is_type(instance, "string"):
            return
        answer = found(expression, instance)
        if answer is None:
            yield ValidationError(NOT_CHECKED)
        elif not answer:
            yield ValidationError(f"{instance!r} does not match {expression!r}")

    extend: Any = getattr(validators, "extend")  # noqa: B009 (it has no stubs)
    return extend(Draft202012Validator, {"pattern": pattern})(document, **options)
