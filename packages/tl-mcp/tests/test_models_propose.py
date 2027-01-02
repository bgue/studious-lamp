"""The proposing Models tool over MCP: ``propose_create_from_fragment`` (P2-MOD3 T6).

An agent files a proposal holding one ``CreateFromFragment``; nothing is written until a person
who holds ``models.annotate`` and the target's own word accepts it, and that person is the actor of
everything the accept writes. The agent holds no annotate word and attaches no photo.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth import accounts, module_roles
from tl_core.auth.provider import AGENT_ACTIONS
from tl_core.proposals.types import ProposalView
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services import proposals
from tl_core.text import MSG_RECORD_ID
from tl_core.typed_ids import TypedIdError, walk_typed_ids
from tl_mcp.identity import MCP_ACTIONS, token_authorizer
from tl_mcp.write_tools import PROPOSES
from tl_mod_models import tools as models_tools
from tl_mod_models.create_from_fragment import (
    MSG_RESERVED_ARG,
    MSG_TARGET,
    CreateFromFragment,
)
from tl_mod_models.names import MAX_TITLE
from tl_mod_models.resolve import REFUSAL_TEXT
from tl_mod_models.tools import MODELS_MCP_ACTIONS
from tl_testkit.mcp.mcp_harness import McpHarness
from tl_testkit.models.world import FIXTURES, World, viewpoint_body

PROJECT = "P123"
PROJECT_SCOPE = f"project:{PROJECT}"
MISSING = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
REFUSAL = "models.view needs the read access word"
TOOL = "propose_create_from_fragment"
PUNCH = {"target_command": "RaisePunchItem", "target_args": {"subject": "Crack in slab"}}


@pytest.fixture(autouse=True)
def schemas() -> Iterator[None]:
    with use_provider(DirectorySchemaProvider(FIXTURES)):
        yield


class Env:
    def __init__(self, harness: McpHarness, world: World, token: str) -> None:
        self.harness, self.world, self.token = harness, world, token
        self.open_model = world.register(title="Open unit")  # external: a place with a revision
        self.secret_model = world.stored(doc=world.secret_doc, title="Secret stored")

    def frag(self, model: str) -> str:
        return f"tlf:1/m/{model}@~"

    def pending(self) -> list[ProposalView]:
        with open_uow(self.world.db, readonly=True) as uow, cf.system_view():
            return proposals.list_proposals(uow.conn(), PROJECT_SCOPE, status=None)

    def state(self) -> tuple[int, int, int]:
        return (
            self.world.count("cur_core_record"),
            self.world.count("cur_models_viewpoint"),
            len(self.pending()),
        )


@pytest.fixture
def agent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Env]:
    monkeypatch.setenv("TL_LOCATOR", "xref")
    chosen: dict[str, Any] = {}

    def hook(actor: str, action: str, resource: str) -> None:
        chosen["hook"](actor, action, resource)

    harness = McpHarness.build(tmp_path, authorize_hook=hook)
    world = World(harness.db)
    with harness.factory(False) as uow:
        bot = accounts.create_account(
            uow, username="triage", display_name="Triage", kind="agent", roles=["user"],
            password=None, by="svc:test",
        )  # fmt: skip
        _, token = accounts.issue_agent_token(
            uow, account_id=bot.account_id, label="propose",
            expires_at=datetime.now(UTC) + timedelta(days=1), by="svc:test",
        )  # fmt: skip
    chosen["hook"] = token_authorizer(harness.factory, token)
    try:
        yield Env(harness, world, token)
    finally:
        harness.close()


@contextmanager
def no_view_word(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Test-only: the agent holds ``models.view`` nowhere (its derived role words are removed)."""
    real = module_roles._derived  # pyright: ignore[reportPrivateUsage]

    def derived(table: Any, holder: Any, module: str) -> frozenset[str]:
        if holder.actor == "agent:triage":
            return frozenset()
        return real(table, holder, module)

    monkeypatch.setattr(module_roles, "_derived", derived)
    yield


def refusal_text(error: ToolError) -> str:
    return str(error).removeprefix(f"Error executing tool {TOOL}: ")


def file_punch(env: Env, model: str, **more: Any) -> dict[str, Any]:
    arguments: dict[str, Any] = {"project": PROJECT, "fragment": env.frag(model), **PUNCH, **more}
    return env.harness.structured(TOOL, **arguments)


def accept(env: Env, out: dict[str, Any], by: str) -> ProposalView:
    assert out["proposal"]["status"] == "pending"
    return proposals.accept_or_fail(
        env.harness.factory, proposal_id=out["proposal"]["proposal_id"], by=by
    )


# --- registration and the allow lines -------------------------------------------------------


def test_the_tool_is_registered_as_a_proposal_and_its_action_is_listed(agent: Env) -> None:
    tools = {t.name: t for t in asyncio.run(agent.harness.server.list_tools())}
    hints = tools[TOOL].annotations
    assert hints is not None and hints.read_only_hint is False
    assert hints == PROPOSES
    assert f"mcp.{TOOL}" in MCP_ACTIONS
    assert f"mcp.{TOOL}" in MODELS_MCP_ACTIONS


def test_the_agent_holds_no_annotate_word_and_no_photo_parameter(agent: Env) -> None:
    held = {*AGENT_ACTIONS, *MCP_ACTIONS}
    for name in ("CreateFromFragment", "AttachView"):
        assert f"command.{name}" not in held and f"control.command.{name}" not in held
    listed = {t.name: t for t in asyncio.run(agent.harness.server.list_tools())}
    assert "snapshot_upload_id" not in str(listed[TOOL].input_schema)


# --- filing and accepting --------------------------------------------------------------------


def test_the_agent_files_a_pending_proposal_and_nothing_is_written(agent: Env) -> None:
    before = agent.state()
    out = file_punch(agent, agent.open_model)
    assert out["message"].startswith("Proposal ")
    assert out["proposal"]["status"] == "pending"
    assert agent.state() == (before[0], before[1], before[2] + 1)


def test_a_person_who_accepts_writes_the_record_xref_and_viewpoint_as_the_actor(
    agent: Env,
) -> None:
    out = file_punch(agent, agent.open_model, viewpoint={"body": viewpoint_body()})
    accepted = accept(agent, out, "user:uma")
    assert accepted.status == "accepted"
    record = str(accepted.result_stream_id)
    assert agent.world.count("cur_models_viewpoint") == 1
    assert agent.world.rows("SELECT created_by FROM cur_models_viewpoint") == [
        {"created_by": "user:uma"}
    ]
    actors = agent.world.rows("SELECT DISTINCT actor FROM events WHERE stream_id = :i", i=record)
    assert actors == [{"actor": "user:uma"}]  # the accepting person, never the agent


# --- refusals: one text and no proposal ------------------------------------------------------


def test_a_hidden_model_and_a_missing_model_give_one_text_and_no_proposal(agent: Env) -> None:
    before = agent.state()
    texts: list[str] = []
    for model in (agent.secret_model, MISSING):
        with pytest.raises(ToolError) as caught:
            file_punch(agent, model)
        texts.append(refusal_text(caught.value))
    assert texts[0] == texts[1] == REFUSAL_TEXT
    assert agent.state() == before


def test_a_target_outside_the_four_is_refused_and_files_nothing(agent: Env) -> None:
    before = agent.state()
    with pytest.raises(ToolError):
        agent.harness.call(
            TOOL, project=PROJECT, fragment=agent.frag(agent.open_model),
            target_command="RaiseSomethingElse", target_args={"subject": "x"},
        )  # fmt: skip
    assert agent.state() == before
    with pytest.raises(ValueError, match=MSG_TARGET):
        CreateFromFragment.model_validate(
            {
                "actor": "agent:triage", "source": "mcp:triage", "scope": PROJECT_SCOPE,
                "target_command": "RaiseSomethingElse", "target_args": {"subject": "x"},
                "fragment": agent.frag(agent.open_model),
            }
        )  # fmt: skip


@pytest.mark.parametrize("name", ["actor", "psets"])
def test_a_reserved_target_argument_is_refused_with_the_fixed_text(agent: Env, name: str) -> None:
    before = agent.state()
    with pytest.raises(ToolError) as caught:
        file_punch(agent, agent.open_model, target_args={"subject": "x", name: "user:uma"})
    assert MSG_RESERVED_ARG in str(caught.value)
    assert agent.state() == before


def test_a_viewpoint_over_the_title_cap_is_refused_and_files_nothing(agent: Env) -> None:
    before = agent.state()
    too_long = {"body": viewpoint_body(), "title": "x" * (MAX_TITLE + 1)}
    with pytest.raises(ToolError):
        file_punch(agent, agent.open_model, viewpoint=too_long)
    assert agent.state() == before


def test_the_agent_without_the_view_word_is_refused_and_reads_nothing(
    agent: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    def must_not_read(*args: object, **kwargs: object) -> None:
        raise AssertionError("a refused agent must not read the Models module")

    monkeypatch.setattr(models_tools, "resolve_fragment", must_not_read)
    # the filing grant (ensure_agent) would give the word explicitly: no grant here, so the word is
    # refused for the propose call exactly as it is for a read
    monkeypatch.setattr(agent.harness, "ensure_agent", lambda *args, **kwargs: None)
    before = agent.state()
    with no_view_word(monkeypatch), pytest.raises(ToolError, match=REFUSAL) as caught:
        file_punch(agent, agent.open_model)
    assert refusal_text(caught.value).startswith(REFUSAL)
    assert agent.state() == before


# --- target_args is walked as the command it is the body of (P2-READY S3b, G1) ----------------


def _punch(env: Env) -> str:
    return str(accept(env, file_punch(env, env.open_model), "user:uma").result_stream_id)


def test_a_reference_in_target_args_files_and_a_person_accepts_it(agent: Env) -> None:
    subject = _punch(agent)
    plan = {"title": "Hold point", "subject_id": subject, "point": "hold"}
    filed = file_punch(
        agent, agent.open_model, target_command="PlanInspection", target_args=plan
    )
    assert accept(agent, filed, "user:dc").status == "accepted"
    source = agent.world.document("D-900")
    again = {"subject": "From a document", "from_record_id": source}
    filed = file_punch(agent, agent.open_model, target_args=again)
    assert accept(agent, filed, "user:uma").status == "accepted"


def test_a_hidden_and_a_never_made_subject_in_target_args_answer_alike(agent: Env) -> None:
    answers: list[str] = []
    for subject in (agent.world.secret_doc, MISSING):
        before = agent.state()
        plan = {"title": "Hold point", "subject_id": subject, "point": "hold"}
        try:
            out = file_punch(
                agent, agent.open_model, target_command="PlanInspection", target_args=plan
            )
            answer = out["proposal"]["status"]
        except ToolError as error:
            answer = refusal_text(error)
        assert MSG_RECORD_ID not in answer
        assert subject not in answer
        answers.append(f"{answer} {[a - b for a, b in zip(agent.state(), before, strict=True)]}")
    assert answers[0] == answers[1]


def test_an_id_in_a_title_inside_target_args_is_refused(agent: Env) -> None:
    plan = {"title": f"Hold {MISSING}", "subject_id": _punch(agent), "point": "hold"}
    before = agent.state()
    with pytest.raises(ToolError, match=MSG_RECORD_ID) as caught:
        file_punch(agent, agent.open_model, target_command="PlanInspection", target_args=plan)
    assert MISSING not in str(caught.value)
    assert agent.state() == before


def test_an_unknown_target_command_gives_no_reference(agent: Env) -> None:
    before = agent.state()
    with pytest.raises(ToolError):
        file_punch(
            agent, agent.open_model, target_command="RaiseSomethingElse",
            target_args={"subject_id": MISSING},
        )  # fmt: skip
    assert agent.state() == before
    for target in ("RaiseSomethingElse", None, "CreateFromFragment"):
        body = {"target_command": target, "target_args": {"subject_id": MISSING}}
        with pytest.raises(TypedIdError):
            walk_typed_ids("CreateFromFragment", body)
    for args in (MISSING, [{"subject_id": MISSING}]):
        with pytest.raises(TypedIdError):
            walk_typed_ids(
                "CreateFromFragment", {"target_command": "PlanInspection", "target_args": args}
            )
    body = {"target_command": "PlanInspection", "target_args": {"subject_id": MISSING}}
    assert walk_typed_ids("CreateFromFragment", body) == {MISSING}
    typed = {"target_command": "PlanInspection", "target_args": {"psets": {"x_id": MISSING}}}
    with pytest.raises(TypedIdError):
        walk_typed_ids("CreateFromFragment", typed)
