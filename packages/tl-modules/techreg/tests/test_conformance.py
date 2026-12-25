"""The register module under the conformance suite of the module kit (P2-REGISTER S1b)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from tl_mod_techreg.testing import CASE, case_world
from tl_testkit.kit.conformance import kit_tests


@pytest.fixture(autouse=True)
def item_rules(tmp_path: Path) -> Iterator[None]:
    """The item types of the tests, the weld with a route, and the package that holds it."""
    with case_world(tmp_path):
        yield


TestConformance = kit_tests(CASE)
