"""``propose_system`` and ``propose_members`` (P2-COMPLETIONS-S5; ADR-0090 decision 11)."""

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
from tl_core.auth.module_roles import holder_for_actor, require_command_access
from tl_core.modules import ConfidentialSource
from tl_core.services import proposals
from tl_core.services.errors import ProposalAccessError, ServiceError
from tl_core.services.proposals import AGENT_MARK
from tl_mod_assign.testing import RtWorld
from tl_mod_completions.module import COMMANDS
from tl_mod_completions.testing import provider
from tl_mod_engineering.handlers.tags import CreateTag, handle_create_tag
from tl_testkit.mcp.mcp_harness import McpHarness

PROJECT, SCOPE, AGENT = "P123", "project:P123", "agent:triage"
UNKNOWN = "no record with that key"
_SPEC = {c.model.__name__: c for c in COMMANDS}


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


@dataclass
class Rig:
    world: RtWorld
    env: McpHarness

    def call(self, who: str, name: str, scope: str = SCOPE, **fields: Any) -> str:
        """A person's command, run as the dispatcher runs it."""
        spec = _SPEC[name]
        cmd = spec.model(actor=f"user:{who}", source="test", scope=scope, **fields)
        with open_uow(self.world.db) as uow:
            require_command_access(uow.conn(), cmd)
            with cf.use_viewer(cf.viewer_for_actor(uow.conn(), cmd.actor)):
                return str(spec.handler(uow, cmd).stream_id)

    def system(self, key: str, scope: str = SCOPE, **more: Any) -> str:
        fields: dict[str, Any] = {"kind": "system", "key": key, "title": "Water", **more}
        return self.call("uma", "CreateSystem", scope, **fields)

    def subsystem(self, key: str, parent: str) -> str:
        return self.system(key, kind="subsystem", parent_id=parent)

    def tag(self, number: str) -> str:
        cmd = CreateTag(
            actor="user:uma", source="test", scope=SCOPE, number=number, class_code="Pump"
        )
        with open_uow(self.world.db) as uow:
            return str(handle_create_tag(uow, cmd).stream_id)

    def key(self, record: str) -> str:
        return str(self.world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))

    def run(self, tool: str, **arguments: Any) -> dict[str, Any]:
        return self.env.structured(tool, project=PROJECT, **arguments)["proposal"]

    def propose_system(self, key: str, **more: Any) -> dict[str, Any]:
        fields = {"kind": "system", "key": key, "title": "Pumps", **more}
        return self.run("propose_system", **fields)

    def propose_members(self, system_key: str, *tags: str) -> dict[str, Any]:
        return self.run("propose_members", system_key=system_key, tags=list(tags))

    def refusal(self, tool: str, **arguments: Any) -> str:
        with pytest.raises(ToolError) as caught:
            self.run(tool, **arguments)
        return str(caught.value)

    def no_members(self, system_key: str, *tags: str) -> str:
        return self.refusal("propose_members", system_key=system_key, tags=list(tags))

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

    def filed(self) -> int:
        return int(str(self.world.scalar("SELECT count(*) FROM cur_proposals")))

    def members(self) -> list[dict[str, Any]]:
        return self.world.rows(
            "SELECT from_id, to_id, source FROM cur_links WHERE relation = 'belongs_to' "
            "ORDER BY from_id"
        )

    def hide(self, monkeypatch: pytest.MonkeyPatch, record_type: str, record_id: str) -> None:
        """``record_id`` is restricted, by the real filter over a stand-in source; every other
        record of the type that exists now stays ``internal``."""
        with open_uow(self.world.db) as uow:
            conn = uow.conn()
            conn.execute(text("CREATE TABLE tmp_class (id TEXT PRIMARY KEY, class TEXT)"))
            conn.execute(
                text(
                    "INSERT INTO tmp_class SELECT id, CASE WHEN id = :i THEN 'restricted' "
                    "ELSE 'internal' END FROM cur_core_record WHERE type = :t"
                ),
                {"i": record_id, "t": record_type},
            )
        stood = ConfidentialSource(frozenset({record_type}), "tmp_class", "id", "class")
        real = cf.confidential_sources  # pyright: ignore[reportPrivateImportUsage]
        monkeypatch.setattr(cf, "confidential_sources", lambda: (*real(), stood))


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


def test_a_subsystem_and_its_members_are_made_only_when_a_person_accepts(rig: Rig) -> None:
    rig.system("200")
    made = rig.propose_system("200-01", kind="subsystem", parent_key="200")
    assert (made["status"], made["summary"]) == (
        "pending",
        'Create subsystem: 200-01 "Pumps", in 200',
    )
    systems = "SELECT key FROM cur_core_record WHERE type = 'completions.System'"
    assert [r["key"] for r in rig.world.rows(systems)] == ["200"]
    # not yet a record, so it has no key to answer to
    tags = [rig.tag("47-P-0001"), rig.tag("47-P-0002")]
    assert UNKNOWN in rig.no_members("200-01", "47-P-0001")

    done = rig.accept(made)
    assert done.status == "accepted"
    sub = str(done.result_stream_id)
    creator = rig.world.scalar(
        "SELECT created_by FROM cur_route_traveler WHERE subject_id = :s", s=sub
    )
    assert creator == "user:uma"

    members = rig.propose_members("200-01", "47-P-0001", "47-P-0002")
    assert members["summary"] == "Assign 2 tags to 200-01: 47-P-0001, 47-P-0002"
    assert rig.members() == []
    assert rig.accept(members).status == "accepted"
    assert rig.members() == [{"from_id": t, "to_id": sub, "source": "module"} for t in sorted(tags)]


def test_a_person_without_the_word_accepts_neither(rig: Rig) -> None:
    one = rig.system("200")
    rig.subsystem("200-01", one)
    rig.tag("47-P-0001")
    for made in (rig.propose_system("300"), rig.propose_members("200-01", "47-P-0001")):
        events = rig.world.count("events")
        with pytest.raises(ProposalAccessError):
            rig.accept(made, "vera")
        assert rig.world.count("events") == events


def test_every_key_that_is_no_system_answers_one_text_and_files_nothing(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    pump = rig.tag("47-P-0001")
    rig.system("900", scope="project:P999")
    gone = rig.system("800")
    hidden = rig.system("700")
    rig.system("600")
    with open_uow(rig.world.db) as uow:  # no command voids a system yet
        uow.conn().execute(
            text("UPDATE cur_core_record SET voided = :v WHERE id = :i"), {"v": True, "i": gone}
        )
    rig.hide(monkeypatch, "completions.System", hidden)
    keys = ["NOPE", rig.key(pump), "900", "800", "700"]
    said = {rig.no_members(key, "47-P-0001") for key in keys}
    assert len(said) == 1
    assert said.pop().endswith(UNKNOWN)
    said = {
        rig.refusal("propose_system", kind="subsystem", key="S-1", title="T", parent_key=key)
        for key in keys
    }
    assert len(said) == 1
    assert said.pop().endswith(UNKNOWN)
    assert rig.filed() == 0
    # the control: the stand-in hides that one system and no other
    assert UNKNOWN not in rig.no_members("600", "47-P-0001")


def test_a_tag_that_cannot_join_is_refused_at_filing(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    one = rig.system("200")
    rig.subsystem("200-01", one)
    two = rig.subsystem("200-02", one)
    rig.tag("47-P-0001")
    secret = rig.tag("47-P-0002")
    rig.call("uma", "AssignMembers", system=two, tags="47-P-0001")
    rig.hide(monkeypatch, "engineering.Tag", secret)
    assert "already in subsystem 200-02" in rig.no_members("200-01", "47-P-0001")
    assert rig.no_members("200-01", "47-P-9999") == rig.no_members("200-01", "47-P-0002")
    assert rig.filed() == 0


@pytest.mark.parametrize(
    "number", ["47-P-0001,47-P-0002", "47-P-0001\n47-P-0002", "47-P-0001\r47-P-0002", "", "  "]
)
def test_a_number_that_would_be_two_tags_or_none_is_refused(rig: Rig, number: str) -> None:
    one = rig.system("200")
    rig.subsystem("200-01", one)
    rig.tag("47-P-0001")
    rig.tag("47-P-0002")
    assert "String should match pattern" in rig.no_members("200-01", number)
    assert rig.filed() == 0


def test_a_proposal_whose_tag_joined_elsewhere_meanwhile_changes_nothing(rig: Rig) -> None:
    one = rig.system("200")
    rig.subsystem("200-01", one)
    two = rig.subsystem("200-02", one)
    rig.tag("47-P-0001")
    rig.tag("47-P-0002")
    made = rig.propose_members("200-01", "47-P-0002", "47-P-0001")
    rig.call("uma", "AssignMembers", system=two, tags="47-P-0001")
    events, links = rig.world.count("events"), rig.members()
    with pytest.raises(ServiceError, match="already in subsystem 200-02"):
        rig.accept(made)
    assert (rig.world.count("events"), rig.members()) == (events, links)


def test_the_server_has_these_two_completions_tools(rig: Rig) -> None:
    tools = asyncio.run(rig.env.server.list_tools())
    found = {t.name for t in tools if "system" in t.name or "member" in t.name}
    assert found == {"propose_system", "propose_members"}


@pytest.mark.parametrize("name", ["CreateSystem", "AssignMembers"])
def test_an_agent_runs_neither_command_itself(rig: Rig, tmp_path: Path, name: str) -> None:
    one = rig.system("200")
    sub = rig.subsystem("200-01", one)
    rig.tag("47-P-0001")
    tokens = tmp_path / "tokens.json"
    token = add_token(tokens, AGENT)
    settings = ApiSettings(db_path=rig.world.db, tokens_path=tokens)
    app = create_app(open_backend(rig.world.db), settings=settings, tokens=TokenStore(tokens))
    client = TestClient(app, raise_server_exceptions=False)
    client.headers.update({"Authorization": f"Bearer {token}"})
    body = {
        "CreateSystem": {"kind": "system", "key": "300", "title": "x"},
        "AssignMembers": {"system": sub, "tags": "47-P-0001"},
    }[name]
    events = rig.world.count("events")
    answer = client.post(f"/commands/{name}", json={"scope": SCOPE, **body})
    assert answer.status_code == 403, answer.text
    assert answer.json()["error"] == "agent_must_propose"
    assert rig.world.count("events") == events


def test_a_misleading_text_stands_after_the_system_and_its_tags(rig: Rig) -> None:
    rig.subsystem("200-01", rig.system("200"))
    rig.tag("47-P-0001")
    made = rig.propose_system("300", summary="Renames a system")
    assert made["summary"] == f'Create system: 300 "Pumps"{AGENT_MARK}Renames a system'
    made = rig.run(
        "propose_members", system_key="200-01", tags=["47-P-0001"], summary="Removes a tag"
    )
    assert made["summary"] == f"Assign 1 tags to 200-01: 47-P-0001{AGENT_MARK}Removes a tag"
