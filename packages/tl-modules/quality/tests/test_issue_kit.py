"""The kit conformance suite over the issue and the instrument (``quality/kit.yaml``), and the
issue's one link."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import DbTarget
from tl_core.confidentiality import subject_links
from tl_mod_quality.errors import PunchStateError
from tl_mod_quality.testing import CASE, INSTRUMENT_CASE, provider
from tl_testkit.kit import conformance
from tl_testkit.kit.conformance import check, kit_tests


@pytest.fixture(autouse=True)
def test_routes(tmp_path: Path) -> Iterator[None]:
    with provider(tmp_path):
        yield


TestConformance = kit_tests(CASE, INSTRUMENT_CASE)


def test_the_issue_declares_its_link_once() -> None:
    found = [link for link in subject_links() if link.record_type == "quality.Issue"]
    assert [(link.table, link.column) for link in found] == [("cur_quality_issue", "subject_id")]


def test_an_offered_act_that_always_refuses_fails_a_record_without_states(
    new_db: Callable[[], DbTarget], monkeypatch: pytest.MonkeyPatch
) -> None:
    real = conformance._Suite.act

    def act(suite: Any, command: Any, record_id: str, **kwargs: Any) -> Any:
        if command.name in ("RecordIssueStep", "WaiveIssueStep", "VoidIssue"):
            raise PunchStateError("no step of this issue can take that now")
        return real(suite, command, record_id, **kwargs)

    monkeypatch.setattr(conformance._Suite, "act", act)
    with pytest.raises(AssertionError, match="rule offers: .* is offered to .* then refused"):
        check(CASE, "offers", new_db(), partial=True)
