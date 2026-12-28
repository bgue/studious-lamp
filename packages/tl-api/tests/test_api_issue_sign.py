"""Signing an issue step over the API (P2-QUAL Q3b): without a version the answer says what is to
be signed; a version older than the traveler is stale."""

from __future__ import annotations

import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient
from tl_adapters.db import DbTarget, create_schema
from tl_core.auth import sessions
from tl_mod_assign.testing import PASSWORD, RtWorld
from tl_mod_quality.testing import PACKAGE, provider
from tl_testkit.api.harness import Harness
from tl_testkit.forms.forms_world import World as Forms
from tl_testkit.forms.forms_world import answer

SHIPPED = Path(__file__).parents[3] / "schema/fixtures/packages/co.acme.quality-routes@1.0.0.yaml"
#: kind, the steps waived to get to the one recorded, its form, and the step that follows it.
TWICE = [
    ("car", ("root-cause",), "actions", "car-actions", "actions-done"),
    ("ncr", ("disposition", "correct"), "verify", "ncr-verify", "close"),
]


def ready(schema_dir: Path, new_db: Callable[[], DbTarget], case: tuple[Any, ...]) -> Any:
    """An issue of the shipped routes whose next record is ``case``'s step, its form sent."""
    kind, waived, _, code, _ = case
    (schema_dir / f"{PACKAGE}.yaml").unlink()
    shutil.copy(SHIPPED, schema_dir / SHIPPED.name)
    target = new_db()
    create_schema(target)
    world = RtWorld(target)
    world.people()
    world.editions()
    title = {"issue_type": kind, "title": "Cracked", "severity": "minor"}
    issue = str(world.call("uma", "RaiseIssue", **title).stream_id)
    for key in waived:
        world.call("con", "WaiveIssueStep", issue=issue, step=key, reason="n/a")
    forms = Forms(world.db)
    package = yaml.safe_load(SHIPPED.read_text("utf-8"))
    (fields,) = [f["fields"] for f in package["forms"] if f["form_code"] == code]
    values = {"choice": lambda f: f["choices"][0], "date": lambda f: "2026-12-01"}
    values["yes_no_na"] = lambda f: "yes"
    given = [
        answer(f["id"], values.get(f["kind"], lambda f: "Done")(f)) for f in fields if f["required"]
    ]
    template = forms.template(fields=fields, form_code=code)
    forms.submit("rob", template, answers=given, subject_id=issue)
    return world, issue


def states(world: RtWorld, issue: str) -> dict[str, str]:
    sql = "SELECT traveler_id FROM cur_quality_issue WHERE id = :i"
    traveler = world.scalar(sql, i=issue)
    return {key: str(view.state) for key, view in world.views(traveler, "con").items()}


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
        unnamed = sign()
        assert unnamed.status_code == 422 and "one of these: Fix (fix)" in unnamed.text
        asked = sign(step="fix")
        assert asked.status_code == 422 and "recorded by Rob at " in asked.text
        version = int(asked.text.split("traveler_version ")[1].split(":")[0])
        world.call("ria", "RecordIssueStep", issue=issue, step="fix")
        events = world.count("events")
        stale = sign(step="fix", traveler_version=version)
        assert stale.status_code == 409 and "changed since it was read" in stale.text
        assert world.count("events") == events
        first, second = sign(step="fix").json()["message"].split("\n")  # two facts, two lines
        assert "recorded by Rob at " in first
        assert second.startswith("Fix (fix): recorded by Ria at ")
        done = sign(step="fix", traveler_version=version + 1)
        assert done.status_code == 200, done.text
        assert done.json()["stream_id"] == issue
    finally:
        client.close()
        harness.close()


@pytest.mark.parametrize("case", TWICE, ids=["car", "ncr"])
def test_the_same_record_sent_twice_records_one_step(
    schema_dir: Path,
    new_db: Callable[[], DbTarget],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[Any, ...],
) -> None:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    step, after = case[2], case[4]
    world, issue = ready(schema_dir, new_db, case)
    root = tmp_path / "http"
    root.mkdir()
    harness = Harness.build(root, target=world.db)
    token = sessions.sign_in(harness.backend, username="rob", password=PASSWORD)[1]
    client = TestClient(harness.app, raise_server_exceptions=False)
    client.headers["Authorization"] = f"Bearer {token}"

    def record(**more: Any) -> Any:
        body = {"scope": "project:P123", "issue": issue, **more}
        return client.post("/commands/RecordIssueStep", json=body)

    try:
        first = record(step=step)
        assert first.status_code == 200, first.text
        events = world.count("events")
        again = record(step=step)
        assert again.status_code == 409, again.text
        unnamed = record()
        assert unnamed.status_code == 422 and f"({after})" in unnamed.text, unnamed.text
        assert world.count("events") == events
        assert (states(world, issue)[step], states(world, issue)[after]) == ("done", "ready")
    finally:
        client.close()
        harness.close()


def test_an_issue_is_not_raised_against_the_traveler_of_another(
    world: RtWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    ncr = {"issue_type": "ncr", "title": "Cracked", "severity": "minor"}
    issue = str(world.call("uma", "RaiseIssue", **ncr).stream_id)
    sql = "SELECT traveler_id FROM cur_quality_issue WHERE id = :i"
    root = tmp_path / "http"
    root.mkdir()
    harness = Harness.build(root, target=world.db)
    token = sessions.sign_in(harness.backend, username="uma", password=PASSWORD)[1]
    client = TestClient(harness.app, raise_server_exceptions=False)
    client.headers["Authorization"] = f"Bearer {token}"
    try:
        events = world.count("events")
        body = {"scope": "project:P123", **ncr, "about_id": world.scalar(sql, i=issue)}
        said = client.post("/commands/RaiseIssue", json=body)
        assert said.status_code == 422, said.text
        assert "raise it against the issue itself" in said.text
        assert world.count("events") == events
    finally:
        client.close()
        harness.close()
