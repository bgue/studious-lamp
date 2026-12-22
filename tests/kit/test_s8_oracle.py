"""S8: nothing that was recorded goes unread."""

from __future__ import annotations

from tests.kit import (
    s8_oracle as s8,
)
from tests.kit import (
    test_s2_scaffold,
    test_s3_refusals,
    test_s3_same,
    test_s3_spec,
    test_s4_same,
    test_s8_api,
)

READERS = (
    test_s2_scaffold,
    test_s3_refusals,
    test_s3_same,
    test_s3_spec,
    test_s4_same,
    test_s8_api,
)
KEYS = frozenset(
    "api contract guards refusals s2 s2_live s3_answers s3_events s3_rows "
    "s4_detail s4_due s4_export s4_filters s4_paging spec".split()
)


def test_every_recorded_value_has_a_test_that_reads_it() -> None:
    """With ``every_value_used``: each test uses all its values, and each value has a test."""
    recorded = s8.recorded()
    assert set(recorded) == KEYS
    names: set[str] = set()
    for module in READERS:
        assert "every_value_used" in vars(module), module.__name__
        names |= {n for n in vars(module) if n.startswith("test_")}
    for key in KEYS - s8.WHOLE:
        assert {t.split("[")[0] for t in recorded[key]} <= names, key
