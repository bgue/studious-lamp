"""`tl proposal accept` of a step record: the event names the proposal (P2-RT2A S7c F5)."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_cli.main import app
from tl_core.auth import accounts
from tl_core.services import proposals
from tl_mod_assign.testing import RtWorld, provider
from tl_mod_route.commands import RecordStep
from typer.testing import CliRunner

SCOPE = "project:P123"
AGENT = "agent:bot"


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


def test_accept_from_the_command_line_names_the_proposal(
    new_db: Callable[[], DbTarget],
    schema_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    db = new_db()
    create_schema(db)
    world = RtWorld(db)
    world.people()
    world.editions()
    with open_uow(db) as uow:
        accounts.create_account(
            uow, username="bot", display_name="Bot", kind="agent", roles=["user"], password=None,
            by="svc:test",
        )  # fmt: skip
    world.grant("bot", "route", "user")
    traveler = world.traveler("uma")

    def factory(readonly: bool = False) -> object:
        return open_uow(db, readonly=readonly)

    command = RecordStep(
        actor=AGENT,
        source="mcp:bot",
        scope=SCOPE,
        traveler_id=traveler,
        step_key="formwork",
        attempt=1,
    )
    pid = proposals.submit(
        factory,  # type: ignore[arg-type]
        tool="propose_step_record",
        agent=AGENT,
        command=command,
        summary="Record formwork",
    ).proposal_id
    # tl-cli's conftest signs the named person in on Postgres
    result = CliRunner().invoke(
        app, ["proposal", "accept", pid, "--actor", "user:uma"], env={"TL_DB": str(db)}
    )
    assert result.exit_code == 0, result.output
    raw = world.rows(
        "SELECT payload FROM events WHERE stream_id = :i AND event_type = 'Step.Recorded'",
        i=traveler,
    )[0]["payload"]
    body = json.loads(raw) if isinstance(raw, str) else raw
    assert body["proposal"] == {"id": pid, "proposer": AGENT}
    assert body["recorded_by"] == "user:uma"
