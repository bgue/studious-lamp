"""Signing an issue step over the API (P2-QUAL Q3b): without a version the answer says what is to
be signed; a version older than the traveler is stale."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_adapters.db import DbTarget, create_schema
from tl_core.auth import sessions
from tl_mod_assign.testing import PASSWORD, RtWorld
from tl_mod_quality.testing import provider
from tl_testkit.api.harness import Harness


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


@pytest.fixture
def world(new_db: Callable[[], DbTarget], schema_dir: Path) -> RtWorld:
    target = new_db()
    create_schema(target)
    made = RtWorld(target)
    made.people()
    made.editions()
    return made


def test_a_sign_needs_the_version_that_was_read(
    world: RtWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    issue = str(
        world.call(
            "uma", "RaiseIssue", issue_type="ncr", title="Cracked", severity="minor"
        ).stream_id
    )
    world.call("rob", "RecordIssueStep", issue=issue, step="fix")
    root = tmp_path / "http"
    root.mkdir()
    harness = Harness.build(root, target=world.db)
    token = sessions.sign_in(harness.backend, username="con", password=PASSWORD)[1]
    client = TestClient(harness.app, raise_server_exceptions=False)
    client.headers["Authorization"] = f"Bearer {token}"

    def sign(**more: Any) -> Any:
        body = {"scope": "project:P123", "issue": issue, **more}
        return client.post("/commands/SignIssueStep", json=body)

    try:
        events = world.count("events")
        asked = sign()
        assert asked.status_code == 422 and "recorded by Rob at " in asked.text
        version = int(asked.text.split("traveler_version ")[1].split(":")[0])
        world.call("ria", "RecordIssueStep", issue=issue, step="fix")
        events = world.count("events")
        stale = sign(traveler_version=version)
        assert stale.status_code == 409 and "changed since it was read" in stale.text
        assert world.count("events") == events
        done = sign(traveler_version=version + 1)
        assert done.status_code == 200, done.text
        assert done.json()["stream_id"] == issue
    finally:
        client.close()
        harness.close()
