"""The kit conformance suite over the issue (``quality/kit.yaml``), and its one link."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from tl_core.confidentiality import subject_links
from tl_mod_quality.testing import CASE, provider
from tl_testkit.kit.conformance import kit_tests


@pytest.fixture(autouse=True)
def test_routes(tmp_path: Path) -> Iterator[None]:
    with provider(tmp_path):
        yield


TestConformance = kit_tests(CASE)


def test_the_issue_declares_its_link_once() -> None:
    found = [link for link in subject_links() if link.record_type == "quality.Issue"]
    assert [(link.table, link.column) for link in found] == [("cur_quality_issue", "subject_id")]
