"""P2-REQ1-C2 over HTTP: a generic command on a constraint answers 422; links and files work."""

from __future__ import annotations

import importlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.constraints import command_table
from tl_testkit.api.harness import Harness

SCOPE = "project:P123"
CMDS = {c.model.__name__: c for c in command_table()}


@pytest.fixture
def made(tmp_path: Path) -> Iterator[tuple[Harness, str, str]]:
    h = Harness.build(tmp_path)
    try:
        target = h.target or h.db
        world = importlib.import_module("tl_testkit.awp.awp_world").World(target)
        world.people()
        world.editions()
        iwp = world.iwp(discipline="PIP", title="Spools")
        cmd = CMDS["RaiseConstraint"].model(
            actor="user:uma",
            source="test",
            scope=SCOPE,
            subject=iwp,
            phase="ready",
            severity="blocking",
            category="materials",
            owner="user:uma",
            due_at="2026-12-01",
        )
        with open_uow(target) as uow, cf.use_viewer(cf.viewer_for_actor(uow.conn(), cmd.actor)):
            raised = CMDS["RaiseConstraint"].handler(uow, cmd)
        yield h, str(raised.stream_id), iwp
    finally:
        h.close()


BODIES: dict[str, dict[str, Any]] = {
    "TransitionWorkflow": {"transition": "withdraw"},
    "UpdateRecord": {"changes": {"title": "x"}},
    "SetPsetValues": {"pset": "valve_data", "layer": "standard", "values": {"a": 1}},
}


@pytest.mark.parametrize("command", sorted(BODIES))
def test_generic_command_is_422(made: tuple[Harness, str, str], command: str) -> None:
    h, cid, _iwp = made
    version = h.client.get(f"/records/{cid}/workflow").json()["version"]
    body = {"scope": SCOPE, "stream_id": cid, "expected_version": version, **BODIES[command]}
    response = h.client.post(f"/commands/{command}", json=body)
    assert response.status_code == 422, response.text
    assert response.json()["error"] == "unsupported_record_type"
    assert response.json()["message"] == (
        f"{command} cannot change a core.Constraint record: it changes through the constraint "
        "commands"
    )


def test_workflow_read_shows_the_state_and_offers_nothing(made: tuple[Harness, str, str]) -> None:
    h, cid, _iwp = made
    found = h.client.get(f"/records/{cid}/workflow").json()
    assert (found["state"], found["options"]) == ("Open", [])


def test_a_link_and_a_file_on_a_constraint(made: tuple[Harness, str, str], tmp_path: Path) -> None:
    h, cid, iwp = made
    link = h.client.post(
        "/commands/AddLink",
        json={"scope": SCOPE, "from_id": cid, "to_id": iwp, "relation": "references"},
    )
    assert link.status_code == 200, link.text
    path = tmp_path / "note.txt"
    path.write_bytes(b"a note")
    stored = h.api().upload_file(SCOPE, cid, path, content_type="text/plain")
    assert stored.file_id
