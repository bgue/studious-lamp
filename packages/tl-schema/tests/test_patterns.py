"""Which patterns a schema package may carry (P2-REGISTER closing security review, F3)."""

from __future__ import annotations

import random
import re
import subprocess
import sys
import textwrap
import time

import pytest
from pydantic import ValidationError
from tl_schema.effective import EffectiveSchema
from tl_schema.packages import PropertyDef, TightenDef
from tl_schema.patterns import LONG, LOOKS, MAX_MATCHED, NESTED, pattern_problem
from tl_schema.validation import validate_psets

USED = [
    "^[A-Z]{2}-[0-9]{1,4}$",
    r"^[0-9]+(\.[0-9]+)*$",
    r"^[A-Za-z][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+)*$",
    r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$",
    "^[A-Z]+(-[A-Z0-9]+)*$",
    "^(AB|CD)*$",
    "^([0-9]{3})+$",
    r"^(\w|-)+$",
    "^(DN|NPS)? ?[0-9]+$",
    "(?i)^x(-[a-z]+)*$",
]
MANY_WAYS = [
    "^(a+)+$",
    "^(a*)*$",
    "(a|aa)*",
    "(ab|ab)*",
    "(ab|[a-z]b)*",
    "(?i)(ab|Ab)*",
    "(?i)^(aA+)+$",
    r"^(\w+\s?)*$",
    "(-[-0-9]+)*",
    "(-a*a*)*",
    "(-a?a?)+",
    "((a+))+",
    "(a?){30}",
    "(a+b?)+?",
    "(.*)*",
    "(?:)*",
]


@pytest.mark.parametrize("pattern", USED)
def test_patterns_people_write_are_accepted(pattern: str) -> None:
    assert pattern_problem(pattern) is None
    assert PropertyDef(description="d", pattern=pattern).pattern == pattern


@pytest.mark.parametrize("pattern", MANY_WAYS)
def test_a_repeat_that_matches_in_more_than_one_way_is_refused(pattern: str) -> None:
    assert pattern_problem(pattern) == NESTED
    with pytest.raises(ValidationError, match="the pattern repeats a part"):
        PropertyDef(description="d", pattern=pattern)
    with pytest.raises(ValidationError, match="the pattern repeats a part"):
        TightenDef(pattern=pattern)


@pytest.mark.parametrize("pattern", [r"(a)\1", "(?=a)b", "(?<!a)b", "(?i:a+)b"])
def test_what_cannot_be_judged_is_refused(pattern: str) -> None:
    assert pattern_problem(pattern) == LOOKS


def test_a_long_pattern_and_a_broken_one_are_refused() -> None:
    assert pattern_problem("a" * 200) is None and pattern_problem("a" * 201) == LONG
    with pytest.raises(ValidationError, match="not a regular expression"):
        PropertyDef(description="d", pattern="(")
    with pytest.raises(ValidationError):
        TightenDef(pattern="(")


def _random_pattern(rng: random.Random, depth: int) -> str:
    pick = rng.random()
    if depth == 0 or pick < 0.4:
        return rng.choice(["a", "b", "-", "[ab]", "[a-]", "ab"])
    if pick < 0.6:
        return _random_pattern(rng, depth - 1) + _random_pattern(rng, depth - 1)
    if pick < 0.75:
        return f"({_random_pattern(rng, depth - 1)}|{_random_pattern(rng, depth - 1)})"
    return f"({_random_pattern(rng, depth - 1)})" + rng.choice(["*", "+", "?", "{2}", "{1,3}"])


def test_no_accepted_random_pattern_blows_up() -> None:
    """The matching runs in a process of its own with a time limit: a pattern that hangs fails."""
    rng = random.Random(20261230)
    accepted: list[str] = []
    refused = 0
    while len(accepted) < 1500:
        pattern = f"^(?:{_random_pattern(rng, 4)})$"
        if pattern_problem(pattern) is None:
            accepted.append(pattern)
        else:
            refused += 1
    assert refused > 300  # the rule had something to say
    code = textwrap.dedent(
        """
        import re, sys
        for line in sys.stdin.read().splitlines():
            one = re.compile(line)
            for seed in ("a", "ab", "-a", "-ab", "a-", "b", "-aa", "aab", "-"):
                one.match((seed * 40)[:40] + "!")
        """
    )
    done = subprocess.run(
        [sys.executable, "-W", "ignore", "-c", code],
        input="\n".join(accepted), text=True, timeout=60, check=False, capture_output=True,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr


def test_a_very_long_value_is_not_matched_but_reported(effective: EffectiveSchema) -> None:
    pset = effective.find_pset("valve_data")
    assert pset is not None
    names = [n for n, p in pset.properties.items() if p.pattern is not None]
    assert names, "the fixture has a property with a pattern"
    started = time.monotonic()
    found = validate_psets(effective, "core.Record", {"valve_data": {names[0]: "A" * 100_000}})
    assert time.monotonic() - started < 5
    issues = [i for i in found if i.keyword == "pattern"]
    assert len(issues) == 1 and str(MAX_MATCHED) in issues[0].message
    short = validate_psets(effective, "core.Record", {"valve_data": {names[0]: "?"}})
    assert [i.keyword for i in short] == ["pattern"] and "does not match" in short[0].message


def test_the_platforms_own_date_patterns_pass_the_rule() -> None:
    from tl_schema.validation import DATE_PATTERN, DATETIME_PATTERN

    assert pattern_problem(DATE_PATTERN) is None and pattern_problem(DATETIME_PATTERN) is None
    assert re.search(DATETIME_PATTERN, "2026-12-30T10:00:00.5Z")
