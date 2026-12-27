"""The three Models read tools over MCP: ``get_locations``, ``list_models``, ``get_model``
(P2-MOD2 S5). The proposing tool is pinned here too (P2-MOD3 T6; see ``test_models_propose.py``).

The server runs with the real per-call authorizer (``MCP_ACTIONS`` plus ``AGENT_ACTIONS``). An agent
reads as the lowest clearance: a restricted model is absent, a hidden model answers as a missing
one, and an unknown and a hidden record key are one error. An agent that does not hold the module
word ``models.view`` on the project is refused with one text and nothing is read.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth import accounts, module_roles
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.provider import AGENT_ACTIONS, RoleAuthorizer
from tl_core.auth.queries import find_account
from tl_core.auth.types import Principal
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import Command
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.services.queries import get_record
from tl_core.services.records import create_module_record
from tl_mcp.identity import MCP_ACTIONS, token_authorizer
from tl_mod_models import locations, views
from tl_mod_models import tools as models_tools
from tl_mod_models.module import spec
from tl_mod_models.notice import EXTERNAL_NOTICE
from tl_mod_models.tools import MODELS_MCP_ACTIONS
from tl_testkit.mcp.mcp_harness import McpHarness
from tl_testkit.models.world import FIXTURES, SCOPE, World, without_xref_guard
from tl_testkit.subjects import fill_subjects

PROJECT = "P123"
MISSING = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
REFUSAL = "models.view needs the read access word"
TOOLS = ("get_locations", "list_models", "get_model")
PROPOSAL = "propose_create_from_fragment"
CONTROLLER = cf.Viewer(actor="user:dora", level=1, account="user:dora")


@pytest.fixture(autouse=True)
def schemas() -> Iterator[None]:
    with use_provider(DirectorySchemaProvider(FIXTURES)):
        yield


def raise_record(world: World, key: str, stale: bool = False, **xref: Any) -> str:
    """A public punch item; ``xref`` is written with the guard (a model the writer reads and the
    record may point at). ``stale``: where the guard is not installed, for a value it refuses."""
    command = Command(actor="user:dora", source="test", scope=SCOPE)
    with open_uow(world.db) as uow:
        made = create_module_record(
            uow, command, record_type="quality.PunchItem", title=key, key=key
        )
        fill_subjects(uow.conn(), [made.stream_id])
    if xref:
        with without_xref_guard() if stale else nullcontext(), open_uow(world.db) as uow:
            handle_set_pset_values(
                uow,
                SetPsetValues(
                    actor="user:dora", source="test", scope=SCOPE, stream_id=made.stream_id,
                    expected_version=made.version, pset="xref", layer="standard", values=xref,
                ),
            )  # fmt: skip
    return made.stream_id


class Setup:
    def __init__(self, harness: McpHarness, world: World, token: str) -> None:
        self.harness, self.world, self.token = harness, world, token
        self.open_model = world.stored(title="Open stored")
        self.secret_model = world.stored(doc=world.secret_doc, title="Secret stored")
        self.external = world.register(title="Outside")
        raise_record(world, "K-NONE")
        raise_record(world, "K-OPEN", kind="model", document_id=self.open_model)
        raise_record(world, "K-SECRET", stale=True, kind="model", document_id=self.secret_model)
        raise_record(world, "K-EXT", kind="model", document_id=self.external, location_text="Hall")
        raise_record(world, "K-MISSING", stale=True, kind="model", document_id=MISSING)


@pytest.fixture
def agent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Setup]:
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
            uow, account_id=bot.account_id, label="walk",
            expires_at=datetime.now(UTC) + timedelta(days=1), by="svc:test",
        )  # fmt: skip
    chosen["hook"] = token_authorizer(harness.factory, token)
    try:
        yield Setup(harness, world, token)
    finally:
        harness.close()


@pytest.fixture
def no_view_word(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test-only: the agent's derived role words are removed, so it holds ``models.view`` nowhere
    (it has no explicit grant)."""
    real = module_roles._derived  # pyright: ignore[reportPrivateUsage]

    def derived(table: Any, holder: Any, module: str) -> frozenset[str]:
        if holder.actor == "agent:triage":
            return frozenset()
        return real(table, holder, module)

    monkeypatch.setattr(module_roles, "_derived", derived)


def locate(env: Setup, key: str, **more: Any) -> dict[str, Any]:
    return env.harness.structured("get_locations", project=PROJECT, record_key=key, **more)


def refusal_text(error: ToolError, tool: str) -> str:
    return str(error).removeprefix(f"Error executing tool {tool}: ")


# --- registration and the allow lines -------------------------------------------------------


def test_the_three_reads_are_read_only_and_the_one_proposal_is_listed(agent: Setup) -> None:
    listed = {t.name: t for t in asyncio.run(agent.harness.server.list_tools())}
    assert set(TOOLS) <= set(listed)
    for name in TOOLS:
        hints = listed[name].annotations
        assert hints is not None and hints.read_only_hint is True
        assert f"mcp.{name}" in MCP_ACTIONS
    assert MODELS_MCP_ACTIONS == {f"mcp.{name}" for name in (*TOOLS, PROPOSAL)}
    assert spec().tools == ("tl_mod_models.tools:register_models_tools",)


def test_every_registered_tool_is_listed_and_every_listed_tool_exists(agent: Setup) -> None:
    registered = {f"mcp.{t.name}" for t in asyncio.run(agent.harness.server.list_tools())}
    assert MODELS_MCP_ACTIONS <= registered
    assert MODELS_MCP_ACTIONS <= MCP_ACTIONS


def test_the_real_authorizer_passes_each_action_for_the_agent(agent: Setup) -> None:
    for action in sorted(MODELS_MCP_ACTIONS):
        token_authorizer(agent.harness.factory, agent.token)("agent:triage", action, "x")
    bot = Principal(
        actor="agent:x", account_id="a", kind="agent", roles=["user"], via="agent_token"
    )
    auth = RoleAuthorizer(agent_actions=AGENT_ACTIONS | MCP_ACTIONS)
    auth.authorize(bot, "locations.read", "x")
    auth.authorize(bot, "models.view", "x")


# --- get_locations ---------------------------------------------------------------------------


def test_an_agent_reads_where_a_record_sits_as_a_person_holding_the_word_would(
    agent: Setup,
) -> None:
    answer = locate(agent, "K-OPEN")
    (hit,) = answer["hits"]
    assert hit["kind"] == "model"
    assert hit["fragment"] == f"tlf:1/m/{agent.open_model}@~"
    assert hit["notice"] is None
    assert hit["open"] == {"kind": "none", "url": None}  # an agent is no one: no pane
    assert answer["offered"] is True and answer["next_cursor"] is None
    external = locate(agent, "K-EXT")["hits"][0]
    assert external["notice"] == EXTERNAL_NOTICE and external["label"] == "Hall"


def test_a_hidden_model_a_missing_model_and_no_xref_are_one_answer_for_an_agent(
    agent: Setup,
) -> None:
    plain = locate(agent, "K-NONE")
    assert plain["hits"] == []
    assert locate(agent, "K-SECRET") == plain  # the control below: a controller would see it
    assert locate(agent, "K-MISSING") == plain
    with open_uow(agent.world.db, readonly=True) as uow, cf.system_view():
        record = get_record(uow, SCOPE, "K-SECRET")
        assert record is not None
        seen = locations.locations_for(  # the same function a person's route calls
            uow, CONTROLLER, None, str(record["id"]), (), 20, None
        )
    assert len(seen.hits) == 1


def test_an_unknown_and_a_hidden_record_key_are_one_error(agent: Setup) -> None:
    errors: list[str] = []
    for record_key in (secret_key(agent), "NO-SUCH-KEY"):
        with pytest.raises(ToolError) as caught:
            locate(agent, record_key)
        errors.append(refusal_text(caught.value, "get_locations"))
    assert errors[0] == errors[1] == "no record with that key"


def secret_key(env: Setup) -> str:
    """The key of a record the agent may not read (the restricted document)."""
    with open_uow(env.world.db, readonly=True) as uow, cf.system_view():
        row = (
            uow.conn()
            .execute(
                text("SELECT key FROM cur_core_record WHERE id = :i"), {"i": env.world.secret_doc}
            )
            .first()
        )
    assert row is not None
    return str(row.key)


def test_the_limit_kinds_and_a_bad_cursor_are_checked(agent: Setup) -> None:
    assert locate(agent, "K-OPEN", kinds=["drawing"])["hits"] == []
    assert len(locate(agent, "K-OPEN", kinds=["model"])["hits"]) == 1
    for bad in (0, 51):
        with pytest.raises(ToolError):
            locate(agent, "K-OPEN", limit=bad)
    with pytest.raises(ToolError, match="bad cursor"):
        locate(agent, "K-OPEN", cursor="nope")


# --- list_models and get_model ---------------------------------------------------------------


def test_list_models_leaves_out_what_an_agent_may_not_read(agent: Setup) -> None:
    rows = agent.harness.structured("list_models", project=PROJECT)["result"]
    assert {row["id"] for row in rows} == {agent.open_model, agent.external}
    by_id = {row["id"]: row for row in rows}
    assert by_id[agent.external]["notice"] == EXTERNAL_NOTICE
    assert by_id[agent.open_model]["notice"] is None
    only = agent.harness.structured("list_models", project=PROJECT, storage="external")["result"]
    assert [row["id"] for row in only] == [agent.external]
    after = agent.harness.structured("list_models", project=PROJECT, after=agent.open_model)
    assert {row["id"] for row in after["result"]} == {agent.external}


def test_get_model_a_hidden_model_is_a_missing_one(agent: Setup) -> None:
    detail = agent.harness.structured("get_model", project=PROJECT, model_id=agent.external)
    assert detail["model"]["id"] == agent.external
    assert detail["revisions"][0]["notice"] == EXTERNAL_NOTICE
    texts: list[str] = []
    for model_id in (agent.secret_model, MISSING):
        with pytest.raises(ToolError) as caught:
            agent.harness.call("get_model", project=PROJECT, model_id=model_id)
        texts.append(refusal_text(caught.value, "get_model"))
    assert texts[0] == texts[1] == "no such model"


# --- the word --------------------------------------------------------------------------------

CALLS: tuple[tuple[str, dict[str, Any]], ...] = (
    ("get_locations", {"project": PROJECT, "record_key": "K-OPEN"}),
    ("list_models", {"project": PROJECT}),
    ("get_model", {"project": PROJECT, "model_id": "x"}),
)


def test_an_agent_without_the_word_is_refused_with_one_text_and_reads_nothing(
    agent: Setup, no_view_word: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    def must_not_read(*args: object, **kwargs: object) -> None:
        raise AssertionError("a refused agent must not read the Models module")

    for target in ("list_models", "get_model", "revisions_of", "list_scopes", "get_models"):
        monkeypatch.setattr(views, target, must_not_read)
    monkeypatch.setattr(models_tools, "locations_for", must_not_read)
    monkeypatch.setattr(models_tools, "get_record", must_not_read)
    texts: set[str] = set()
    for tool, arguments in CALLS:
        with pytest.raises(ToolError, match=REFUSAL) as refused:
            agent.harness.call(tool, **arguments)
        texts.add(refusal_text(refused.value, tool))
    assert len(texts) == 1, "one refusal text for every tool"
    # the same token still passes an action it holds, so the refusal is the word and not the token
    token_authorizer(agent.harness.factory, agent.token)("agent:triage", "mcp.get_settings", "x")


def test_the_word_on_another_project_does_not_read_this_one(
    agent: Setup, no_view_word: None
) -> None:
    with agent.harness.factory(False) as uow:
        view = find_account(uow.conn(), username="triage")
        assert view is not None
        grant_module_role(
            uow,
            GrantModuleRole(
                actor="user:ada", source="test", scope="company", account_id=view.account_id,
                project="project:OTHER", module="models", role="viewer", reason="test",
            ),
        )  # fmt: skip
    # past the word on the other project: an empty list, not a refusal (the control)
    assert agent.harness.structured("list_models", project="OTHER")["result"] == []
    with pytest.raises(ToolError, match=REFUSAL):
        agent.harness.call("list_models", project=PROJECT)


def test_no_tool_writes_and_no_command_of_the_module_is_an_agent_action() -> None:
    names = {n for n in AGENT_ACTIONS | MCP_ACTIONS}
    for command in spec().command_words:
        assert f"command.{command}" not in names and f"control.command.{command}" not in names
    assert not {n for n in names if n.startswith("mcp.") and "register_model" in n}
