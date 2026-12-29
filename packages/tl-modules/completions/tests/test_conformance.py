"""The completions module under the conformance suite of the module kit (P2-COMPLETIONS S2)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from tl_mod_completions.testing import CASE, provider
from tl_testkit.kit.conformance import kit_tests


@pytest.fixture(autouse=True)
def turnover_route(tmp_path: Path) -> Iterator[None]:
    with provider(tmp_path):
        yield


TestConformance = kit_tests(CASE)
