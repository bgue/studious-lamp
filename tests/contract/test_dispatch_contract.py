"""Tests of the dispatch contract; its cases and checks live in `tl_testkit.contract.dispatch`."""

from __future__ import annotations

from typing import get_args

from tl_core.threads.contract import (
    DISPATCH_VERBS,
    SIDE_EFFECTING_VERBS,
    THREAD_EVENT_TYPES,
    THREAD_WEBHOOK_EVENT_TYPES,
    DispatchVerb,
    ParsedDispatch,
)
from tl_testkit.contract.dispatch import PARSE_CASES


def test_the_verb_list_and_the_literal_agree() -> None:
    assert DISPATCH_VERBS == get_args(DispatchVerb)
    assert len(DISPATCH_VERBS) == 11
    assert SIDE_EFFECTING_VERBS < set(DISPATCH_VERBS)
    assert {"notify", "summarise"}.isdisjoint(SIDE_EFFECTING_VERBS)


def test_webhooks_carry_posted_and_dispatched_only() -> None:
    assert set(THREAD_WEBHOOK_EVENT_TYPES) < set(THREAD_EVENT_TYPES)
    assert THREAD_WEBHOOK_EVENT_TYPES == ("Thread.MessagePosted", "Thread.Dispatched")


def test_the_arguments_are_chosen_by_verb() -> None:
    parsed = ParsedDispatch.model_validate(
        {
            "line": "/link A as requires",
            "args": {"verb": "link", "keys": ["A"], "relation": "requires"},
        }
    )
    assert parsed.verb == "link"
    assert type(parsed.args).__name__ == "LinkArgs"


def test_the_cases_cover_every_verb() -> None:
    assert {verb for _, verb, _ in PARSE_CASES} == set(DISPATCH_VERBS)
