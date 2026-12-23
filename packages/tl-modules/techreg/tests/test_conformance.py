"""The register module under the conformance suite of the module kit (P2-REGISTER S1b)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from tl_mod_techreg.testing import CASE, RULES, use_rules
from tl_testkit.kit.conformance import kit_tests


@pytest.fixture(autouse=True)
def item_rules() -> Iterator[None]:
    """``CreateItem`` reads the item types of the tests (the adopted package comes with S2)."""
    with use_rules(RULES):
        yield


TestConformance = kit_tests(CASE)
