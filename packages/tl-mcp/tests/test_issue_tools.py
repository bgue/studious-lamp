"""``propose_issue`` (P2-QUAL Q3a; ADR-0050 decision 7)."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_api.app import create_app
from tl_api.backend import open_backend
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore, add_token
from tl_core import confidentiality as cf
from tl_core.auth.module_roles import holder_for_actor
from tl_core.modules import ConfidentialSource
from tl_core.services import proposals
from tl_core.services.errors import ProposalNotFoundError
from tl_core.services.proposals import AGENT_MARK
from tl_mod_assign.testing import RtWorld
from tl_mod_quality.testing import provider
from tl_mod_route import views as route_views
from tl_testkit.mcp.mcp_harness import McpHarness

PROJECT, SCOPE, AGENT = "P123", "project:P123", "agent:triage"


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


@dataclass
class Rig:
    world: RtWorld
    env: McpHarness

    def key(self, record: str) -> str:
        return str(self.world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))

    def propose(self, **more: Any) -> dict[str, Any]:
        fields = {"issue_type": "car", "title": "Fix it", "severity": "minor", **more}
        return self.env.structured("propose_issue", project=PROJECT, **fields)["proposal"]

    def refusal(self, **more: Any) -> str:
        try:
            self.propose(**more)
        except ToolError as exc:
            return str(exc)
        except AssertionError as exc:
            return str(exc)
        raise AssertionError("the proposal should have been refused")

    def accept(self, made: dict[str, Any], who: str = "uma") -> Any:
        with open_uow(self.world.db) as uow:
            actor = f"user:{who}"
            with cf.use_viewer(cf.viewer_for_actor(uow.conn(), actor)):
                return proposals.accept_proposal(
                    uow,
                    proposal_id=made["proposal_id"],
                    by=actor,
                    holds=lambda level: level == "user",
                    holder=holder_for_actor(uow.conn(), actor),
                )

    def issues(self) -> list[dict[str, Any]]:
        return self.world.rows("SELECT * FROM cur_quality_issue ORDER BY id")


@pytest.fixture
def rig(db: DbTarget, schema_dir: Path, tmp_path: Path) -> Iterator[Rig]:
    create_schema(db)
    world = RtWorld(db)
    world.people()
    world.editions()
    env = McpHarness.build(tmp_path, target=db)
    try:
        yield Rig(world, env)
    finally:
        env.close()


def test_a_proposal_raises_nothing_until_a_person_accepts_it(rig: Rig) -> None:
    ncr = str(
        rig.world.call(
            "uma", "RaiseIssue", issue_type="ncr", title="Crack", severity="minor"
        ).stream_id
    )
    made = rig.propose(about_key=rig.key(ncr), area="A1")
    assert (made["status"], made["summary"]) == (
        "pending",
        f'Raise issue: "Fix it", car, severity minor, about {rig.key(ncr)}, area "A1"',
    )
    assert len(rig.issues()) == 1
    assert rig.accept(made).status == "accepted"
    car = rig.issues()[-1]
    assert (car["about_id"], car["subject_id"], car["area"]) == (ncr, ncr, "A1")
    assert (car["raised_by"], car["owner_ref"]) == ("user:uma", None)


def test_a_proposal_about_the_traveler_of_an_issue_is_refused(rig: Rig) -> None:
    ncr = str(
        rig.world.call(
            "uma", "RaiseIssue", issue_type="ncr", title="Crack", severity="minor"
        ).stream_id
    )
    traveler = str(rig.issues()[0]["traveler_id"])
    assert "raise it against the issue itself" in rig.refusal(about_key=rig.key(traveler))
    assert [i["id"] for i in rig.issues()] == [ncr]


def test_an_unknown_and_a_hidden_about_key_answer_one_text(rig: Rig) -> None:
    rig.world.person("dora", ("user", "document_controller"))
    secret = rig.world.hidden_record()
    said = {rig.refusal(about_key=key) for key in ("P123-NOPE-0001", rig.key(secret))}
    assert len(said) == 1
    assert "no record with that key" in said.pop()
    assert rig.issues() == []


def test_the_server_has_one_issue_tool_and_it_names_no_owner(rig: Rig) -> None:
    tools = asyncio.run(rig.env.server.list_tools())
    found = {t.name: t for t in tools if "issue" in t.name}
    assert set(found) == {"propose_issue"}
    assert not [n for n in found["propose_issue"].input_schema["properties"] if "owner" in n]


def test_a_pending_proposal_is_missing_once_its_root_turns_restricted(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = rig.world.record("awp.IWP", "I-1")
    ncr = str(
        rig.world.call(
            "uma", "RaiseIssue", issue_type="ncr", title="Crack", severity="minor", about_id=root
        ).stream_id
    )
    made = rig.propose(about_key=rig.key(ncr))
    with open_uow(rig.world.db) as uow:
        conn = uow.conn()
        conn.execute(text("CREATE TABLE tmp_class (id TEXT PRIMARY KEY, class TEXT)"))
        conn.execute(text("INSERT INTO tmp_class VALUES (:i, 'restricted')"), {"i": root})
    stood = ConfidentialSource(frozenset({"awp.IWP"}), "tmp_class", "id", "class")
    real = cf.confidential_sources  # pyright: ignore[reportPrivateImportUsage]
    monkeypatch.setattr(cf, "confidential_sources", lambda: (*real(), stood))
    events = rig.world.count("events")
    for who in (AGENT, "user:uma"):
        with open_uow(rig.world.db, readonly=True) as uow:
            conn = uow.conn()
            with cf.use_viewer(cf.viewer_for_actor(conn, who)):
                assert proposals.list_proposals(conn, SCOPE) == []
                with pytest.raises(ProposalNotFoundError):
                    proposals.get_proposal(conn, made["proposal_id"])
    with pytest.raises(ProposalNotFoundError) as caught:
        rig.accept(made)
    assert str(caught.value) == f"no proposal {made['proposal_id']!r}"
    assert rig.world.count("events") == events


@pytest.mark.parametrize("name", ["RaiseIssue", "VoidIssue"])
def test_an_agent_runs_neither_command_itself(rig: Rig, tmp_path: Path, name: str) -> None:
    tokens = tmp_path / "tokens.json"
    token = add_token(tokens, AGENT)
    settings = ApiSettings(db_path=rig.world.db, tokens_path=tokens)
    app = create_app(open_backend(rig.world.db), settings=settings, tokens=TokenStore(tokens))
    client = TestClient(app, raise_server_exceptions=False)
    client.headers.update({"Authorization": f"Bearer {token}"})
    issue = str(
        rig.world.call(
            "uma", "RaiseIssue", issue_type="ncr", title="Crack", severity="minor"
        ).stream_id
    )
    body = {
        "RaiseIssue": {"issue_type": "ncr", "title": "x", "severity": "minor"},
        "VoidIssue": {"issue": issue, "reason": "no"},
    }[name]
    events = rig.world.count("events")
    answer = client.post(f"/commands/{name}", json={"scope": SCOPE, **body})
    assert answer.status_code == 403, answer.text
    assert answer.json()["error"] == "agent_must_propose"
    assert rig.world.count("events") == events


def test_to_an_agent_the_traveler_of_an_issue_is_a_missing_one(rig: Rig) -> None:
    """Issues are closed to agents, and the traveler carries the issue's key and title (P2-RT2A S7a,
    review F1). A person still reads it."""
    ncr = str(
        rig.world.call(
            "uma", "RaiseIssue", issue_type="ncr", title="Crack", severity="minor"
        ).stream_id
    )
    traveler = rig.key(
        str(rig.world.scalar("SELECT id FROM cur_route_traveler WHERE subject_id = :i", i=ncr))
    )
    never = f"{traveler[:-4]}9999"

    def said(key: str) -> str:
        with pytest.raises(ToolError) as refused:
            asyncio.run(rig.env.server.call_tool("get_traveler", {"project": "P123", "key": key}))
        return str(refused.value).replace(key, "KEY")

    assert said(traveler) == said(never)
    scope = "project:P123"
    with open_uow(rig.world.db, readonly=True) as uow:
        for actor, reads in (("agent:claude", False), ("agent:uma", False), ("user:uma", True)):
            found = route_views.traveler_detail_for(uow.conn(), scope, traveler, actor)
            assert (found is not None) is reads, actor


def test_a_misleading_text_stands_after_the_issue(rig: Rig) -> None:
    made = rig.propose(issue_type="ncr", severity="critical", summary="A small remark")
    assert made["summary"] == (
        f'Raise issue: "Fix it", ncr, severity critical{AGENT_MARK}A small remark'
    )


def test_a_deficiency_with_no_category_says_the_default(rig: Rig) -> None:
    assert rig.propose(issue_type="deficiency", severity=None)["summary"] == (
        'Raise issue: "Fix it", deficiency, category B'
    )
