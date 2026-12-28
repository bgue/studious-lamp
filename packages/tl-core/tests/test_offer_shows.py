"""The bounds of what an offer shows and carries (P2-QUAL-K6)."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError
from tl_core.actions import ActionOffer


def offer(**more: Any) -> ActionOffer:
    return ActionOffer(command="Sign", label="Sign", **more)


def test_an_offer_shows_and_carries_nothing_by_default() -> None:
    assert (offer().shows, offer().carries) == ([], {})


def test_the_bounds_are_inclusive() -> None:
    found = offer(shows=["é" * 300] * 20, carries={str(n): "v" for n in range(5)})
    assert len(found.shows) == 20 and len(found.carries) == 5


@pytest.mark.parametrize(
    "more",
    [
        {"shows": ["x"] * 21},
        {"shows": ["x" * 301]},
        {"shows": ["two\nlines"]},
        {"shows": ["two\u2028lines"]},
        {"shows": ["tab\there"]},
        {"shows": ["turned \u202e round"]},
        {"carries": {str(n): "v" for n in range(6)}},
    ],
    ids=["lines", "length", "newline", "separator", "control", "override", "inputs"],
)
def test_past_a_bound_is_refused(more: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        offer(**more)
