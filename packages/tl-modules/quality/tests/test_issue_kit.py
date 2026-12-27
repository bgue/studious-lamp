"""The kit suite's stored-subject rule over the issue (``quality/kit.yaml``), and its one link."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tl_adapters.db import DbTarget
from tl_core.confidentiality import subject_links
from tl_mod_quality.module import spec
from tl_mod_quality.testing import provider
from tl_testkit.kit.conformance import KitCase, check
from tl_testkit.kit.world import KitWorld


def _raise(world: KitWorld) -> str:
    about = world.record("awp.IWP")
    made = world.call(
        "RaiseIssue", issue_type="ncr", title="Cracked weld", severity="minor", about_id=about
    )
    return str(made.stream_id)


CASE = KitCase(
    spec=spec,
    make=_raise,
    answers={
        "RaiseIssue": {"issue_type": "ncr", "title": "Cracked weld", "severity": "minor"},
        "EditIssue": {"area": "A2"},
    },
    paths={},
)


def test_the_stored_subject_of_an_issue_is_its_column(
    new_db: Callable[[], DbTarget], tmp_path: Path
) -> None:
    with provider(tmp_path):
        check(CASE, "stored_subject", new_db(), partial=True)


def test_the_issue_declares_its_link_once() -> None:
    found = [link for link in subject_links() if link.record_type == "quality.Issue"]
    assert [(link.table, link.column) for link in found] == [("cur_quality_issue", "subject_id")]
