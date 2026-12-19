"""P2-FIELD-T05: the assignee resolver is exact, unique and pure."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Literal

import pytest
from tl_core.channels.resolver import MAX_TEXT_CHARS, AccountRef, Resolution, resolve_assignee

RESOLVER = Path(__file__).resolve().parents[1] / "src" / "tl_core" / "channels" / "resolver.py"

Reason = Literal["actor", "name", "no_match", "ambiguous", "not_person", "inactive", "bad_text"]

ACCOUNTS = [
    AccountRef("a-rgarcia", "rgarcia", "Rob Garcia", "person"),
    AccountRef("a-lchen", "lchen", "Lin Chen", "person"),
    AccountRef("a-cranebot", "cranebot", "Crane Bot", "sim"),
    AccountRef("a-buildbot", "buildbot", "Build Bot", "agent"),
    AccountRef("a-old", "old", "Olga Dane", "person", active=False),
    AccountRef("a-kim1", "kim1", "Kim Park", "person"),
    AccountRef("a-kim2", "kim2", "Kim Park", "person"),
    AccountRef("a-jd1", "jd1", "Jo Day", "person"),
    AccountRef("a-jd2", "jd2", "Jo Day", "person", active=False),
]


@pytest.mark.parametrize(
    ("text", "account_id", "reason"),
    [
        # (a) actor text
        ("user:rgarcia", "a-rgarcia", "actor"),
        ("USER:RGarcia", "a-rgarcia", "actor"),
        ("  user: rgarcia ", "a-rgarcia", "actor"),
        ("user:nobody", None, "no_match"),
        ("user:", None, "no_match"),
        ("user:cranebot", None, "not_person"),
        ("user:old", None, "inactive"),
        ("agent:buildbot", None, "not_person"),
        ("agent:anyone", None, "not_person"),
        # (b) names
        ("Rob Garcia", "a-rgarcia", "name"),
        (" rob   garcia ", "a-rgarcia", "name"),
        ("ROB GARCIA", "a-rgarcia", "name"),
        ("\uff32\uff2f\uff22\u3000\uff27\uff21\uff32\uff23\uff29\uff21", "a-rgarcia", "name"),
        ("Rob", None, "no_match"),
        ("Garcia", None, "no_match"),
        ("Rob Garc", None, "no_match"),
        ("Rob Garcia (crane)", None, "no_match"),
        ("rgarcia", None, "no_match"),
        ("Rob Garcia Jr", None, "no_match"),
        ("Kim Park", None, "ambiguous"),
        ("Jo Day", None, "ambiguous"),
        ("Olga Dane", None, "inactive"),
        ("Crane Bot", None, "not_person"),
        # Cyrillic o (U+043E) in the second letter: known gap, kept on purpose
        ("R\u043eb Garcia", None, "no_match"),
    ],
)
def test_resolution_table(text: str, account_id: str | None, reason: Reason) -> None:
    assert resolve_assignee(text, ACCOUNTS) == Resolution(account_id, reason)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "x" * (MAX_TEXT_CHARS + 1),
        "Rob\x00Garcia",
        "Rob\nGarcia",
        "Rob\u200fGarcia",
    ],
)
def test_bad_text(text: str) -> None:
    result = resolve_assignee(text, ACCOUNTS)
    assert result == Resolution(None, "bad_text")
    assert result.account_id is None


def test_max_length_text_is_not_bad_text() -> None:
    assert resolve_assignee("x" * MAX_TEXT_CHARS, ACCOUNTS).reason == "no_match"


@pytest.mark.parametrize("text", ["Rob Garcia", "user:rgarcia", "anything"])
def test_empty_account_list(text: str) -> None:
    assert resolve_assignee(text, []) == Resolution(None, "no_match")


def test_empty_account_list_bad_text() -> None:
    assert resolve_assignee("", []) == Resolution(None, "bad_text")


def test_order_does_not_change_result() -> None:
    texts = ["Rob Garcia", "user:rgarcia", "Kim Park", "Jo Day", "user:jd2", "Olga Dane"]
    expected = {t: resolve_assignee(t, ACCOUNTS) for t in texts}
    orders = [
        list(reversed(ACCOUNTS)),
        ACCOUNTS[3:] + ACCOUNTS[:3],
        [ACCOUNTS[i] for i in (4, 0, 8, 2, 6, 1, 7, 3, 5)],
    ]
    for order in orders:
        for t in texts:
            assert resolve_assignee(t, order) == expected[t]


def test_input_list_is_not_changed() -> None:
    accounts = list(ACCOUNTS)
    copy = list(accounts)
    for t in ["Rob Garcia", "user:rgarcia", "Kim Park"]:
        resolve_assignee(t, accounts)
    assert accounts == copy


def test_resolver_module_imports_are_restricted() -> None:
    allowed = {
        "__future__",
        "dataclasses",
        "typing",
        "unicodedata",
        "collections.abc",
        "tl_core.text",
    }
    forbidden = {"socket", "time", "datetime", "random", "sqlalchemy"}
    tree = ast.parse(RESOLVER.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module is not None
            names.add(node.module)
    assert names <= allowed
    assert not (names & forbidden)
