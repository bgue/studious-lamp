"""``Step.Recorded.proposal`` (P2-RT2A S7c F5): filled when an accepted proposal wrote the event,
and never from anything a client sends. ``correlation_id`` and ``causation_id`` of a body are free
text, so the ids of a real pending proposal are sent here."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow, rebuild_projections
from tl_core.auth import accounts, sessions
from tl_core.proposals.types import ProposalView
from tl_core.services import proposals
from tl_mod_assign.testing import PASSWORD, provider
from tl_mod_assign.walk_world import WalkWorld
from tl_mod_route.commands import RecordStep
from tl_testkit.api.harness import Harness

SCOPE = "project:P123"
AGENT = "agent:bot"


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


@pytest.fixture
def db(new_db: Callable[[], DbTarget], schema_dir: Path) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


@pytest.fixture
def world(db: DbTarget) -> WalkWorld:
    made = WalkWorld(db)
    made.people()
    made.editions()
    made.build()
    with open_uow(db) as uow:
        accounts.create_account(
            uow, username="bot", display_name="Bot", kind="agent", roles=["user"], password=None,
            by="svc:test",
        )  # fmt: skip
    made.grant("bot", "route", "user")
    return made


@pytest.fixture
def harness(world: WalkWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Harness]:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    root = tmp_path / "http"
    root.mkdir()
    built = Harness.build(root, target=world.db)
    try:
        yield built
    finally:
        built.close()


def as_person(harness: Harness, name: str) -> tuple[Any, dict[str, str]]:
    token = sessions.sign_in(harness.backend, username=name, password=PASSWORD)[1]
    return harness.client_for(None), {"Authorization": f"Bearer {token}"}


def propose(harness: Harness, traveler: str) -> ProposalView:
    command = RecordStep(
        actor=AGENT,
        source="mcp:bot",
        scope=SCOPE,
        traveler_id=traveler,
        step_key="formwork",
        attempt=1,
    )
    return proposals.submit(
        harness.backend,
        tool="propose_step_record",
        agent=AGENT,
        command=command,
        summary="Record formwork",
    )


def recorded(world: WalkWorld, traveler: str) -> Any:
    raw = world.rows(
        "SELECT payload FROM events WHERE stream_id = :i AND event_type = 'Step.Recorded' "
        "ORDER BY stream_version DESC LIMIT 1",
        i=traveler,
    )[0]["payload"]
    return (json.loads(raw) if isinstance(raw, str) else raw)["proposal"]


def test_an_accepted_proposal_is_named_and_a_replay_gives_the_same_row(
    world: WalkWorld, harness: Harness
) -> None:
    traveler = world.traveler("uma")
    pid = propose(harness, traveler).proposal_id
    client, headers = as_person(harness, "uma")
    done = client.post(f"/proposals/{pid}/accept", headers=headers)
    assert done.status_code == 200 and done.json()["status"] == "accepted", done.text
    assert recorded(world, traveler) == {"id": pid, "proposer": AGENT}
    before = world.step_rows(traveler)
    rebuild_projections(world.db)
    assert world.step_rows(traveler) == before
    assert recorded(world, traveler) == {"id": pid, "proposer": AGENT}


@pytest.mark.parametrize("forged", [False, True])
def test_a_direct_record_names_no_proposal_whatever_ids_it_sends(
    world: WalkWorld, harness: Harness, forged: bool
) -> None:
    traveler = world.traveler("uma")
    pending = propose(harness, traveler)
    body: dict[str, Any] = {"scope": SCOPE, "traveler_id": traveler, "step_key": "formwork"}
    if forged:
        created = world.scalar(
            "SELECT created_event_id FROM cur_proposals WHERE proposal_id = :i",
            i=pending.proposal_id,
        )
        body |= {"correlation_id": pending.proposal_id, "causation_id": created}
    client, headers = as_person(harness, "rob")
    done = client.post("/commands/RecordStep", json=body, headers=headers)
    assert done.status_code == 200, done.text
    assert recorded(world, traveler) is None
    if forged:  # the body did carry them to the event
        assert done.json()["events"][0]["correlation_id"] == pending.proposal_id
