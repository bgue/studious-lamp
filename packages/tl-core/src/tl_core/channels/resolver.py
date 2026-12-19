"""Resolve the free text of a responsible person to one account, or to none (P2-FIELD-T05).

A record's ``assignee`` is free text. This module answers at most one account id for it. It never
guesses: a near spelling, a prefix, a nickname, a second match or a non-person account gives
``account_id=None`` and a reason. Pure: no I/O, no clock, the input list is not changed and the
answer does not depend on its order. The caller builds the account list (S3).
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from tl_core.text import has_forbidden_text

MAX_TEXT_CHARS = 200


@dataclass(frozen=True)
class AccountRef:
    account_id: str
    username: str  # as stored (lower case)
    display_name: str
    kind: Literal["person", "agent", "sim"]
    active: bool = True


@dataclass(frozen=True)
class Resolution:
    account_id: str | None
    reason: Literal["actor", "name", "no_match", "ambiguous", "not_person", "inactive", "bad_text"]


def _fold(text: str) -> str:
    """NFKC, casefold, spaces collapsed and trimmed (the HALT area rule, D13)."""
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _decide(account: AccountRef, actor: bool) -> Resolution:
    if account.kind != "person":
        return Resolution(None, "not_person")
    if not account.active:
        return Resolution(None, "inactive")
    return Resolution(account.account_id, "actor" if actor else "name")


def resolve_assignee(text: str, accounts: Sequence[AccountRef]) -> Resolution:
    stripped = text.strip()
    if not stripped or len(text) > MAX_TEXT_CHARS or has_forbidden_text(text):
        return Resolution(None, "bad_text")

    folded = _fold(text)
    if folded.startswith("agent:"):
        return Resolution(None, "not_person")

    if folded.startswith("user:"):
        username = folded[len("user:") :].strip()
        if not username:
            return Resolution(None, "no_match")
        found = [a for a in accounts if _fold(a.username) == username]
        if not found:
            return Resolution(None, "no_match")
        if len(found) > 1:
            return Resolution(None, "ambiguous")
        return _decide(found[0], actor=True)

    named = [a for a in accounts if _fold(a.display_name) == folded]
    if not named:
        return Resolution(None, "no_match")
    if len(named) > 1:
        return Resolution(None, "ambiguous")
    return _decide(named[0], actor=False)
