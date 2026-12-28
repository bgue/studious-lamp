"""P2-REQ1-R2: ``facts_fingerprint`` and the ``facts`` of a ``CheckResult``."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError
from tl_core.readiness import CheckResult, facts_fingerprint


def test_the_parts_are_a_set_and_their_values_keep_their_places_and_types() -> None:
    assert facts_fingerprint(("a", 1), ("b", 2)) == facts_fingerprint(("b", 2), ("a", 1))
    assert facts_fingerprint(Decimal("4.000")) == facts_fingerprint(Decimal("4"))
    distinct: list[tuple[Any, ...]] = [
        (),
        (None,),
        ("None",),
        (1,),
        ("1",),
        (True,),
        (1.0,),
        (Decimal("1"),),
        (date(2026, 1, 2),),
        ("2026-01-02",),
        (("ab", "c"),),
        (("a", "bc"),),
        (("a", "b"),),
        ("a", "b"),
        (["date", "2026-01-02"],),
    ]
    assert len({facts_fingerprint(*parts) for parts in distinct}) == len(distinct)
    with pytest.raises(TypeError, match="dict"):
        facts_fingerprint({"a": 1})


def test_facts_are_hex_and_are_never_dumped_or_shown() -> None:
    made = facts_fingerprint("x")
    result = CheckResult(name="c", version="1", state="blocked", detail="d", facts=made)
    assert result.facts == made and result.model_copy().facts == made
    assert "facts" not in result.model_dump() and "facts" not in dict(result.model_dump())
    assert made not in result.model_dump_json() and made not in repr(result)
    for mode in ("validation", "serialization"):
        assert "facts" not in CheckResult.model_json_schema(mode=mode)["properties"]
    with pytest.raises(ValidationError):
        CheckResult(name="c", version="1", state="blocked", detail="d", facts="not hex")
