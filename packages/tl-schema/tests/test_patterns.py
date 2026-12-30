"""Patterns somebody else wrote are matched in bounded time (P2-REGISTER closing review, F3)."""

from __future__ import annotations

import random
import re
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError
from tl_schema import patterns
from tl_schema.effective import EffectiveSchema
from tl_schema.lint import lint_documents
from tl_schema.packages import PackageDoc, PropertyDef, TightenDef
from tl_schema.patterns import (
    COSTLY,
    LONG,
    NOT_CHECKED,
    checked_validator,
    found,
    one_budget,
    pattern_problem,
)
from tl_schema.validation import validate_psets

#: Each holds ``re.search`` for seconds to years on the text beside it.
HOSTILE = [
    ("a*a*a*a*b", "a" * 300, False),
    (".*-.*-.*-.*-X", "-" * 300, False),
    (r"^\w+\s*\w+\s*\w+\s*\w+$", "a" * 300 + "!", False),
    ("^" + "a?" * 28 + "a" * 28 + "$", "a" * 28, True),
    ("^" + "(a|ab?)" * 27 + "$", "a" * 27 + "!", False),
    ("^" + "(a|)" * 40 + "b$", "a" * 40, False),
    ("^(a+)+$", "a" * 300 + "!", False),
    ("^([A-Za-z0-9]+ ?)+$", "a" * 300 + "!", False),
    ("^(Lift .*|(a+)+)$", "a" * 300 + "!", False),
    ("(a|aa)+$", "a" * 300 + "!", False),
    ("(?i)^(aA|Aa?)+$", "a" * 299 + "!", False),
    # turns that take no character, on a value of one character
    ("^(?:(?:){2,}){38}[A-Z]", "1", False),
    (r"^(?:(?:\b){2,}){30}x", "a", False),
    (r"(?i)(?:(?:(?:\b){18,}){12,}?){2}x", "b", False),
]
#: Nothing here can match these in bounded time.
BEYOND = [(r"(a*)*\1b", "a" * 100), ("(?=(a+)+$)a", "a" * 60 + "!"), ("(a?){60000}", "a" * 50)]
USED = [
    "^[A-Z]{2}-[0-9]{1,4}$",
    r"^[0-9]+(\.[0-9]+)*$",
    r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$",
    "^[A-Z]+(-[A-Z0-9]+)*$",
    "^(AB|CD)*$",
    r"^(\w|-)+$",
    "^(?=.*[0-9]).{8,40}$",
    "^.{1,6000}$",
    r"^(?=.*\d)(?=.*[a-z])(?=.*[A-Z]).{8,}$",
    r"^(?!.*--)(?!.*__)(?!.*\.\.)[A-Z0-9_.-]+$",
]


@pytest.mark.parametrize(("pattern", "text", "matches"), HOSTILE)
def test_a_hostile_pattern_is_answered_at_once(pattern: str, text: str, matches: bool) -> None:
    started = time.monotonic()
    assert found(pattern, text) is matches
    assert time.monotonic() - started < 1  # about a millisecond; the bound is for a loaded box
    assert pattern_problem(pattern) is None


@pytest.mark.parametrize(("pattern", "text"), BEYOND)
def test_what_cannot_be_bounded_is_not_matched(pattern: str, text: str) -> None:
    started = time.monotonic()
    assert found(pattern, text) is None and found(pattern, text, full=True) is None
    assert time.monotonic() - started < 1
    assert pattern_problem(pattern) == COSTLY


@pytest.mark.parametrize("pattern", USED)
def test_patterns_people_write_are_accepted(pattern: str) -> None:
    assert pattern_problem(pattern) is None


def _shipped() -> set[str]:
    """Every pattern of the schema and package files of this repository."""
    root = Path(__file__).resolve().parents[3]
    line = re.compile(r"^\s*pattern:\s+(\"(?:[^\"\\]|\\.)*\"|'(?:[^']|'')*')\s*$", re.MULTILINE)
    texts = [f.read_text(encoding="utf-8") for f in (root / "schema").rglob("*.yaml")]
    return {str(yaml.safe_load(quoted)) for text in texts for quoted in line.findall(text)}


def test_every_shipped_pattern_takes_the_values_re_takes() -> None:
    shipped = _shipped()
    assert len(shipped) > 50
    for pattern in sorted(shipped):
        assert pattern_problem(pattern) is None, pattern
        for size in (0, 1, 40, 300, 2000, 6000, 20_000):
            for char in ("a", "9", "A", ".", "\n"):
                assert found(pattern, char * size) is (re.search(pattern, char * size) is not None)


def test_the_effort_is_never_guessed_too_low() -> None:
    """``re`` is given a pattern only when the count says it is fast; this times that promise."""
    for pattern, text in (
        ("a*b", "a" * 1300),
        ("a*a*b", "a" * 130),
        ("^a*a*b", "a" * 1300),
        ("^(a|b|c)*d", "abc" * 13),
        ("^(a?){18}b", "a" * 18),
    ):
        if patterns.re_steps(pattern, len(text)) <= patterns.RE_STEPS:
            started = time.monotonic()
            assert re.search(pattern, text) is None
            assert time.monotonic() - started < 1


def test_a_long_value_is_given_up_on_soon() -> None:
    for pattern, text in (("(a|aa)+$", "a" * 100_000 + "!"), ("(.*,){1,60}X", "a," * 50_000)):
        started = time.monotonic()
        assert found(pattern, text) is None
        assert time.monotonic() - started < 1


def test_a_long_pattern_and_a_broken_one_are_no_patterns_to_write() -> None:
    assert pattern_problem("a" * 200) is None and pattern_problem("a" * 201) == LONG
    assert "not a regular expression" in str(pattern_problem("("))
    assert found("(", "x") is None
    for broken in ("(", "a{99999999999999999999}", "(" * 5000 + ")" * 5000):
        assert found(broken, "x") is None and pattern_problem(broken) is not None
        with pytest.raises(ValidationError, match="not a regular expression"):
            PropertyDef(description="d", pattern=broken)


# --- the second matcher says what ``re`` says ----------------------------------------------------

_LEAVES = ["a", "b", "A", "-", "[ab]", "[^a]", "[a-c-]", ".", r"\w", r"\d", r"\s", "1", " ", r"\n"]
_LEAVES += ["é", "ß", "K", "[k-l]", "^", "$", r"\b", r"\B", r"\A", r"\Z"]
_TURNS = ["*", "+", "?", "{2}", "{1,3}", "*?", "+?", "{0,2}?", "{2,}"]
_GROUPS = ["(?i:", "(?s:", "(?m:", "(?-i:", "(?:", "(?a:", "(?u:"]
#: Only in the timing test: the second matcher takes none of these.
_ONLY_RE = ["(?=", "(?!", "(?>", "(?<=", "(?<!"]
_EMPTY = ["(?:)", r"\b", "^", "()", "(?=a)", "(?:a|)", "a?"]


def _random_pattern(rng: random.Random, depth: int) -> str:
    pick = rng.random()
    if depth == 0 or pick < 0.4:
        return rng.choice(_LEAVES)
    if pick < 0.62:
        return _random_pattern(rng, depth - 1) + _random_pattern(rng, depth - 1)
    if pick < 0.72:
        return f"({_random_pattern(rng, depth - 1)}|{_random_pattern(rng, depth - 1)})"
    if pick < 0.76:
        return rng.choice(_GROUPS) + _random_pattern(rng, depth - 1) + ")"
    return f"({_random_pattern(rng, depth - 1)}){rng.choice(_TURNS)}"


def test_the_second_matcher_agrees_with_re() -> None:
    rng = random.Random(20261230)
    compared = matched = 0
    while compared < 20_000:
        head = rng.choice(["", "", "(?i)", "(?m)", "(?s)", "(?a)"])
        pattern = head + _random_pattern(rng, 4)
        rule = re.compile(pattern)
        machine = patterns._machine(pattern)  # pyright: ignore[reportPrivateUsage]
        assert machine is not None, pattern
        for _ in range(4):
            text = "".join(rng.choice("aabbA-1 \nékKKc") for _ in range(rng.randrange(8)))
            if patterns.re_steps(pattern, len(text)) > patterns.RE_STEPS:
                continue
            for full in (False, True):
                want = (rule.fullmatch(text) if full else rule.search(text)) is not None
                assert machine.finds(text, full=full)[0] is want, (pattern, text, full)
                compared, matched = compared + 1, matched + want
    assert 2_000 < matched < 18_000


def test_a_scoped_ascii_group_reads_letters_as_re_does() -> None:
    pattern = r"^(?a:\w*\w*\w*\w*)$"
    assert found(pattern, "é" * 200) is False and re.search(pattern, "é" * 200) is None
    assert found(pattern, "e" * 200) is True


def _nested_turns(rng: random.Random) -> str:
    """Repeats in repeats, many of them around something that can take no character."""
    pattern = rng.choice(_EMPTY + _LEAVES[:12])
    for _ in range(rng.choice([1, 2, 2, 3, 3, 4, 6, 12, 30])):
        low = rng.choice(["*", "+", "?", "{2}", "{2,}", "{18,}", "{0,3}", "{1,2}"])
        pattern = rng.choice(["(?:", "(?:", "(", *_ONLY_RE[:3]]) + pattern + ")" + low
        pattern += rng.choice(["", "", "", "?", "+"]) + rng.choice(["", "", "", "a", r"\b"])
    return rng.choice(["", "^"]) + pattern + rng.choice(["", "x", "[A-Z]", r"\1"])


def _answer_all(lines: list[str], texts: list[str], full: bool) -> None:
    """In a process of its own with a time limit: a pattern that hangs fails the test."""
    code = textwrap.dedent(
        """
        import ast, sys
        from tl_schema.patterns import found
        patterns, texts, full = ast.literal_eval(sys.stdin.read())
        for pattern in patterns:
            for text in texts:
                found(pattern, text, full=full)
        """
    )
    done = subprocess.run(
        [sys.executable, "-W", "ignore", "-c", code],
        input=repr((lines, texts, full)), text=True, timeout=100, check=False, capture_output=True,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr


def test_no_random_pattern_takes_long() -> None:
    rng = random.Random(7)
    long = [(seed * 200)[:200] + "!" for seed in ("a", "ab", "-a", "a1 ", "aA")]
    _answer_all([_random_pattern(rng, 5) for _ in range(1500)], ["", "a", "b1", *long], False)


@pytest.mark.parametrize("full", [False, True])
def test_no_nested_repeat_takes_long_on_a_short_or_a_long_value(full: bool) -> None:
    rng = random.Random(8 + full)
    lines = [_nested_turns(rng) for _ in range(3000)]
    _answer_all(lines, ["", "a", "1", "ab", "a1a", "a" * 40 + "!", "a" * 200], full)


def test_many_values_share_one_budget() -> None:
    """A list of values, each just affordable, may not hold a write up for minutes."""
    slow = "^(?:a?){600}b"
    assert pattern_problem(slow) is None
    started = time.monotonic()
    with one_budget():
        answers = [found(slow, "a" * 100) for _ in range(10_000)]
        assert found("^a$", "a") is not None or answers[-1] is None
    assert time.monotonic() - started < 10  # about a second
    assert answers[0] is False and answers[-1] is None
    with one_budget():  # ordinary values are far from it
        assert all(found(r"^[A-Z]{2}-[0-9]{1,4}(-\w+)?$", f"AB-{n % 9999}") for n in range(20_000))
    assert found(slow, "a" * 100) is False  # nothing is left behind


@pytest.mark.parametrize(
    ("pattern", "value"),
    [
        (r"^\S+ +\S+$", "Robin van-der-Something"),
        (r"^[^@\s]+@[^@\s]+\.[^@\s]+$", "someone.somewhere@example.com"),
        (r"^\w+ \w+ \w+$", "Alexandra Maria Example"),
    ],
)
def test_a_long_list_of_ordinary_values_is_not_refused(pattern: str, value: str) -> None:
    with one_budget():
        assert all(found(pattern, value) for _ in range(10_000))


# --- the doors -----------------------------------------------------------------------------------


def test_a_stored_package_with_any_pattern_still_loads_and_its_value_is_refused() -> None:
    """The check is not on the model: one old pattern must not take a schema down."""
    pattern, text = BEYOND[0]
    assert PropertyDef(description="d", pattern=pattern).pattern == pattern
    assert TightenDef(pattern=pattern).pattern == pattern
    validator = checked_validator({"type": "string", "pattern": pattern})
    assert [e.message for e in validator.iter_errors(text)] == [NOT_CHECKED]
    assert list(checked_validator({"pattern": "a"}).iter_errors(3)) == []  # a number has no pattern


def test_a_very_long_value_is_answered_or_reported(effective: EffectiveSchema) -> None:
    pset = effective.find_pset("valve_data")
    assert pset is not None
    name = next(n for n, p in pset.properties.items() if p.pattern is not None)
    started = time.monotonic()
    found_issues = validate_psets(effective, "core.Record", {"valve_data": {name: "A" * 100_000}})
    assert time.monotonic() - started < 5
    assert [i.keyword for i in found_issues if i.keyword == "pattern"] == ["pattern"]


def test_l009_a_costly_pattern_is_a_lint_error() -> None:
    costly = BEYOND[0][0]
    head = {"version": "1.0.0", "project": "P1", "description": "a package for the test"}
    properties = {
        "bad": {"description": "a text with a costly pattern", "pattern": costly},
        "good": {"description": "a text with a fair pattern", "pattern": "^(a+)+$"},
    }
    psets = {"data": {"description": "values of the test", "properties": properties}}
    project = PackageDoc.model_validate(
        {**head, "package": "p.x", "kind": "project", "psets": psets}
    )
    entry = {"ref": "c.y@1.0.0#pset", "tighten": {"tag": {"pattern": costly}}}
    extension = PackageDoc.model_validate(
        {**head, "package": "p.y", "kind": "extension", "extends": [entry]}
    )
    issues = [i for i in lint_documents([project, extension]) if i.rule == "L009"]
    assert [(i.package, i.path, i.severity, i.message) for i in issues] == [
        ("p.x@1.0.0", "psets.data.properties.bad.pattern", "error", COSTLY),
        ("p.y@1.0.0", "extends.pset.tighten.tag.pattern", "error", COSTLY),
    ]
