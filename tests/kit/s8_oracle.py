"""What the hand-written scaffold module did, as recorded values (P2-KIT-S8).

``data/scaffold_script.json`` was written once from the hand-written module, before it was removed.
It is the judge: a difference is a finding, never a value to record again. ``expect`` compares the
next value of a key with what was recorded, in the order of the calls of one test.
"""

from __future__ import annotations

import json
import os
import re
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import fields
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest
from tl_core.modules import ModuleSpec

DATA = Path(__file__).parent / "data" / "scaffold_script.json"
_ULID = re.compile(r"(?<![0-9A-Za-z])[0-9A-HJKMNP-TV-Z]{26}(?![0-9A-Za-z])")
_HASH = re.compile(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])")
_TIME = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:?\d\d)?")
_DAY = re.compile(r"\d{4}-\d\d-\d\d")
_SEEN: defaultdict[tuple[str, str], int] = defaultdict(int)
#: The keys a test reads whole, not value by value through ``expect``.
WHOLE = frozenset({"contract", "s2"})


def recorded() -> dict[str, Any]:
    return json.loads(DATA.read_text(encoding="utf-8"))


def _node() -> str:
    return os.environ["PYTEST_CURRENT_TEST"].rsplit(" ", 1)[0]


def _test() -> str:
    """The running test, without the adapter's parameter: both adapters meet one record."""
    name = _node().split("::", 1)[1]
    return re.sub(r"(?<=[\[-])(sqlite|postgres)(?=[\]-])", "", name).replace("[]", "")


def expect(key: str, value: Any) -> None:
    """``value`` is the next one recorded under ``key`` for this test."""
    slot = (_node(), key)
    at = _SEEN[slot]
    _SEEN[slot] = at + 1
    want = recorded()[key][_test()]
    assert at < len(want), f"{key}: more values than were recorded"
    assert plain(value) == want[at], f"{key}[{at}] differs from the recorded value"


@pytest.fixture(autouse=True)
def every_value_used(request: pytest.FixtureRequest) -> Iterator[None]:
    """A test that has recorded values uses every one. A module imports this to have it run."""
    if "db" in request.fixturenames:
        request.getfixturevalue("db")  # an adapter that is skipped is skipped before this counts
    node = _node()
    for slot in [s for s in _SEEN if s[0] == node]:
        del _SEEN[slot]
    yield
    name = _test()
    for key, tests in recorded().items():
        if key not in WHOLE and name in tests:
            assert _SEEN[(node, key)] == len(tests[name]), f"{key}: recorded values left unused"


def plain(value: Any) -> Any:
    """``value`` as JSON reads it back (tuples are lists; a boolean column is 0 or 1 on SQLite)."""
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [plain(v) for v in value]
    if isinstance(value, bool):
        return int(value)
    return value


class Ids:
    """Every id as the number of its first appearance; times, days near today and hashes too."""

    def __init__(self, keep: tuple[str, ...] = ()) -> None:
        self.seen: dict[str, str] = {}
        self.keep = keep

    def map(self, value: Any) -> Any:
        if isinstance(value, dict):
            return {self.map(k): self.map(v) for k, v in sorted(value.items())}
        if isinstance(value, list | tuple):
            return [self.map(v) for v in value]
        if not isinstance(value, str) or value in self.keep:
            return value
        value = _ULID.sub(lambda m: self.seen.setdefault(m.group(), f"<id{len(self.seen)}>"), value)
        value = _HASH.sub("<hash>", value)
        value = _TIME.sub("<time>", value)
        return _DAY.sub(_relative, value)


def _relative(found: re.Match[str]) -> str:
    """A day within 40 days of today as its distance from it; another day stays itself."""
    try:
        away = (date.fromisoformat(found.group()) - datetime.now().date()).days
    except ValueError:
        return found.group()
    return f"<day{away:+d}>" if abs(away) <= 40 else found.group()


def _canonical(value: Any) -> Any:
    if isinstance(value, dict) or hasattr(value, "keys"):
        return {str(k): _canonical(value[k]) for k in sorted(value, key=str)}
    if isinstance(value, set | frozenset):
        return sorted((_canonical(v) for v in value), key=repr)
    if isinstance(value, list | tuple):
        return [_canonical(v) for v in value]
    return value if value is None or isinstance(value, str | int | float) else repr(value)


#: The fields of a ``ModuleSpec`` that hold functions, a changed ref or the kit itself, and
#: ``subjects`` and ``held_links``, added after the recording (``test_s3_spec`` compares each with a
#: literal).
SPEC_SKIPPED = frozenset(
    {"projectors", "commands", "actions", "kit", "generic_guards", "subjects", "held_links"}
)


def spec_values(spec: ModuleSpec, skipped: Sequence[str] = tuple(SPEC_SKIPPED)) -> dict[str, Any]:
    found = {
        item.name: _canonical(getattr(spec, item.name))
        for item in fields(ModuleSpec)
        if item.name not in skipped
    }
    found["generic_guard_keys"] = sorted([list(k) for k in spec.generic_guards])
    return found
