"""The shipped routes of a surveillance report and a deficiency, walked to Closed (P2-QUAL t7)."""

from __future__ import annotations

import shutil
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from test_issue_commands import raise_issue, row, schema_dir
from test_issue_hold import make_world
from test_issue_step_acts import Site, do, offers, refused
from tl_adapters.db import DbTarget
from tl_core.auth.errors import ForbiddenError
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_mod_assign.testing import FIXTURES, RtWorld
from tl_mod_quality.testing import PACKAGE
from tl_mod_route.errors import MSG_DOER

__all__ = ["schema_dir"]  # the fixture of the test routes

SHIPPED = FIXTURES / "packages" / "co.acme.quality-routes@1.2.0.yaml"


@pytest.fixture
def world(new_db: Callable[[], DbTarget], schema_dir: Path) -> Iterator[RtWorld]:
    (schema_dir / f"{PACKAGE}.yaml").unlink()
    shutil.copy(SHIPPED, schema_dir / SHIPPED.name)
    with use_provider(DirectorySchemaProvider(schema_dir)):
        yield make_world(new_db())


def test_a_surveillance_report_is_answered_accepted_and_closed(
    world: RtWorld, tmp_path: Path
) -> None:
    site = Site(world, tmp_path, SHIPPED)
    issue = raise_issue(world, "qsr")
    for key, code in (("issue", "qsr-report"), ("response", "qsr-response")):
        site.form(code, issue)
        do(world, "rob", "RecordIssueStep", issue=issue, step=key)
        site.sign(issue, key)
    for key in ("accept", "close"):
        assert row(world, issue)["issue_status"] != "Closed"
        do(world, "rob", "RecordIssueStep", issue=issue, step=key)
        site.sign(issue, key)
    assert row(world, issue)["issue_status"] == "Closed"


def test_a_deficiency_is_fixed_and_verified_by_another_person(
    world: RtWorld, tmp_path: Path
) -> None:
    site = Site(world, tmp_path, SHIPPED)
    issue = raise_issue(world, "deficiency")
    site.form("deficiency-fix", issue)
    do(world, "rob", "RecordIssueStep", issue=issue, step="fix")
    site.sign(issue, "fix")
    do(world, "con", "RecordIssueStep", issue=issue, step="verify")
    assert "SignIssueStep" not in offers(world, issue, "con")
    refused(lambda: site.sign(issue, "verify", "con"), ForbiddenError, MSG_DOER)
    site.sign(issue, "verify", "con2")
    assert row(world, issue)["issue_status"] == "Closed"
