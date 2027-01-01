"""P2-MCPREAD S1: MCP reads a person at the person's own clearance; an agent stays at the lowest.

``guarded`` builds the viewer from the actor (``tl_mcp.errors.reader_of``): an agent or unknown
actor reads as ``LOWEST``, a person or simulated person as the viewer the API gives the account
(``viewer_for_actor``), and a failure to build it reads as ``LOWEST``. The five readers of the walks
(``bob``, ``ctl``, ``boss``, ``amy``, ``bot``) are judged by ``tl_testkit.api.walk.MAY_READ``, the
table the API walk uses, so the two faces cannot drift (ADR-0016, P2-MOD2 D5).
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import pytest
from mcp.server.mcpserver.exceptions import ToolError

# the walk of this package (conftest puts its directory first on sys.path); pyright's extraPaths
# lists the API's file of the same name, so it cannot see these names
from test_confidentiality_walk import (  # noqa: F401
    FAKE_ID,
    resource_text,  # pyright: ignore[reportAttributeAccessIssue]
    text_of,  # pyright: ignore[reportAttributeAccessIssue]
    world,  # pyright: ignore[reportAttributeAccessIssue]
)
from tl_api.auth import Forbidden, authorize
from tl_core import confidentiality as cf
from tl_core.auth import accounts, sessions
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.password import prepare_password
from tl_core.auth.provider import PasswordIdentityProvider
from tl_core.auth.queries import find_account
from tl_core.files.service import FileService
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.proposals import AGENT_MARK
from tl_mcp.context import McpContext
from tl_mcp.errors import guarded, reader_of
from tl_mcp.identity import token_authorizer
from tl_mcp.server import build_server
from tl_mod_correspondence import views as correspondence
from tl_mod_correspondence.confseed import TOKENS, Hidden
from tl_testkit.api.walk import MAY_READ, PASSWORD
from tl_testkit.mcp.mcp_harness import McpHarness
from tl_testkit.models.walk_seed import MODEL_TOKEN
from tl_testkit.models.world import FIXTURES

World = tuple[McpHarness, Hidden, FileService]

PERSONS = ("bob", "ctl", "boss", "amy")
READERS = ("bob", "ctl", "boss", "amy", "bot")
ROLES = {
    "bob": "user",
    "ctl": "document_controller",
    "boss": "admin",
    "amy": "user",
}
#: The kinds that are correspondence items (a number the register and ``get_correspondence`` read).
KINDS = ("restricted", "privileged", "bogus", "commercial", "secret_rfi", "open")
PROJECT = "P123"
SCOPE = "project:P123"
MISSING_NUMBER = "P123-LTR-9999"


@pytest.fixture(autouse=True)
def schemas() -> Iterator[None]:
    with use_provider(DirectorySchemaProvider(FIXTURES)):
        yield


def grant_words(uow: Any, name: str, module: str = "models") -> None:
    """The module role ``user`` for ``module`` on the project (``models``: the word ``models.view``;
    ``*``: every module, which a filing needs)."""
    boss = find_account(uow.conn(), username="boss")
    view = find_account(uow.conn(), username=name)
    assert boss is not None and view is not None
    grant_module_role(
        uow,
        GrantModuleRole(
            actor="user:boss", source="test", scope="company", account_id=view.account_id,
            project=SCOPE, module=module, role="user", reason="test",
        ),
    )  # fmt: skip


@pytest.fixture
def people(world: World) -> World:  # noqa: F811
    """The five accounts of the walks, each holding the Models word on the project."""
    env, _, _ = world
    with env.factory(False) as uow:
        for name, role in ROLES.items():
            accounts.create_account(
                uow, username=name, display_name=name.title(), kind="person", roles=[role],
                password=prepare_password(PASSWORD), by="svc:test",
            )  # fmt: skip
        if find_account(uow.conn(), username="bot") is None:  # the hidden world may have made it
            accounts.create_account(
                uow, username="bot", display_name="Bot", kind="agent", roles=["user"],
                password=None, by="svc:test",
            )  # fmt: skip
    with env.factory(False) as uow:
        for name in (*PERSONS, "bot"):
            grant_words(uow, name)
    return world


def actor_of(reader: str) -> str:
    return f"agent:{reader}" if reader == "bot" else f"user:{reader}"


def server_for(env: McpHarness, reader: str, tmp_path: Path, **more: Any) -> Any:
    return build_server(env.factory, actor=actor_of(reader), lake_dir=tmp_path / "lake", **more)


def context_for(env: McpHarness, actor: str) -> McpContext:
    """The context ``build_server`` builds, with no lake (``reader_of`` reads only the factory)."""
    return McpContext(
        factory=env.factory, actor=actor, authorize=authorize, lake=cast(Any, None), objects=None
    )


def _numbers_in(reply: str) -> list[str]:
    return [
        part
        for part in reply.replace("\\", "").split('"')
        if part.startswith("P123-") and part.count("-") == 2
    ]


# --- 1. five readers, correspondence --------------------------------------------------------------


@pytest.mark.parametrize("reader", READERS)
def test_five_readers_read_correspondence_as_the_api_table_says(
    people: World, reader: str, tmp_path: Path
) -> None:
    env, hidden, _ = people
    server = server_for(env, reader, tmp_path)
    seen = 0
    for kind in KINDS:
        number = hidden.numbers[kind]
        reply = text_of(server, "get_correspondence", {"project": PROJECT, "number": number})
        absent = text_of(
            server, "get_correspondence", {"project": PROJECT, "number": MISSING_NUMBER}
        )
        if kind in MAY_READ[reader]:
            seen += 1
            assert TOKENS[kind] in reply, (reader, kind)
        else:
            assert TOKENS[kind] not in reply, (reader, kind)
            assert reply.replace(number, "X") == absent.replace(MISSING_NUMBER, "X"), (reader, kind)
    assert seen >= 1  # the reader sees something, so the test can fail
    listed = set(_numbers_in(text_of(server, "list_correspondence", {"project": PROJECT})))
    for kind in KINDS:
        assert (hidden.numbers[kind] in listed) == (kind in MAY_READ[reader]), (reader, kind)


def test_a_controller_reads_what_an_agent_may_not(people: World, tmp_path: Path) -> None:
    env, hidden, _ = people
    controller = text_of(
        server_for(env, "ctl", tmp_path), "get_correspondence",
        {"project": PROJECT, "number": hidden.numbers["restricted"]},
    )  # fmt: skip
    agent = text_of(
        server_for(env, "bot", tmp_path), "get_correspondence",
        {"project": PROJECT, "number": hidden.numbers["restricted"]},
    )  # fmt: skip
    assert TOKENS["restricted"] in controller and TOKENS["restricted"] not in agent


# --- 2. five readers, Models (the demo's fact) ----------------------------------------------------


@pytest.mark.parametrize("reader", READERS)
def test_five_readers_read_the_stored_model_as_the_api_table_says(
    people: World, reader: str, tmp_path: Path
) -> None:
    env, hidden, _ = people
    model_id = hidden.ids["model"]
    server = server_for(env, reader, tmp_path)
    listed = text_of(server, "list_models", {"project": PROJECT})
    detail = text_of(server, "get_model", {"project": PROJECT, "model_id": model_id})
    nothing = text_of(server, "get_model", {"project": PROJECT, "model_id": FAKE_ID})
    assert "ERROR" not in listed
    if "model" in MAY_READ[reader]:
        assert model_id in listed and MODEL_TOKEN in listed
        assert "ERROR" not in detail and model_id in detail
    else:
        assert model_id not in listed and MODEL_TOKEN not in listed
        assert detail.replace(model_id, FAKE_ID) == nothing and nothing.startswith("ERROR")


@pytest.mark.parametrize("reader", READERS)
def test_five_readers_read_the_restricted_iwp_as_the_api_table_says(
    people: World, reader: str, tmp_path: Path
) -> None:
    """A second module (awp): the walk gives one IWP a restricted class (a test-only source)."""
    env, hidden, _ = people
    number = hidden.extra_ids["awp_hidden_number"]
    server = server_for(env, reader, tmp_path)
    reply = text_of(server, "get_iwp_progress", {"project": PROJECT, "number": number})
    absent = text_of(server, "get_iwp_progress", {"project": PROJECT, "number": "P123-IWP-8888"})
    if "awp_hidden" in MAY_READ[reader]:
        assert not reply.startswith("ERROR") and number in reply, reader
    else:
        assert reply.startswith("ERROR") and absent.startswith("ERROR"), reader
        assert reply.replace(number, "X") == absent.replace("P123-IWP-8888", "X"), reader


# --- 3. equal to the API's viewer -----------------------------------------------------------------


@pytest.mark.parametrize("name", PERSONS)
def test_the_viewer_is_the_one_the_api_gives_the_account(people: World, name: str) -> None:
    env, _, _ = people
    _, token = sessions.sign_in(env.factory, username=name, password=PASSWORD)
    principal = PasswordIdentityProvider(env.factory).principal_for_bearer(token)
    viewer = cf.viewer_for(principal)
    assert reader_of(context_for(env, f"user:{name}")) == viewer
    assert viewer.level == (1 if name in ("ctl", "boss") else 0)
    assert viewer.account == f"user:{name}"


def test_an_agent_reads_as_the_lowest(people: World) -> None:
    env, _, _ = people
    assert reader_of(context_for(env, "agent:bot")) == cf.LOWEST


# --- 4. fail closed, each case a test -------------------------------------------------------------


class Counting:
    """A factory that counts the units of work it opens, and may fail the first read-only one."""

    def __init__(self, real: Any, *, fail_first_read: bool = False, always: bool = False) -> None:
        self.real, self.fail_first_read, self.always = real, fail_first_read, always
        self.opened = 0

    def __call__(self, readonly: bool = False) -> Any:
        self.opened += 1
        if self.always or (self.fail_first_read and self.opened == 1):
            raise RuntimeError("boom-secret-message")
        return self.real(readonly)


def test_an_agent_actor_reads_no_account(people: World) -> None:  # 4a
    env, _, _ = people
    never = Counting(env.factory, always=True)
    ctx = McpContext(
        factory=never, actor="agent:bot", authorize=authorize, lake=cast(Any, None), objects=None
    )
    assert reader_of(ctx) == cf.LOWEST
    assert never.opened == 0  # the factory was never called (it would have raised)


def test_an_agent_named_as_a_controller_person_reads_as_the_lowest(people: World) -> None:  # 4b
    env, _, _ = people
    assert reader_of(context_for(env, "user:ctl")).level == 1  # the control: the person
    assert reader_of(context_for(env, "agent:ctl")) == cf.LOWEST


def test_a_person_with_no_account_reads_as_the_lowest(people: World) -> None:  # 4c
    env, _, _ = people
    assert reader_of(context_for(env, "user:ghost")) == cf.LOWEST


def test_an_account_of_kind_agent_under_a_user_actor_reads_as_the_lowest(
    people: World,
) -> None:  # 4d
    env, _, _ = people
    with env.factory(False) as uow:
        accounts.create_account(
            uow, username="robo", display_name="Robo", kind="agent", roles=["user"],
            password=None, by="svc:test",
        )  # fmt: skip
    assert reader_of(context_for(env, "user:robo")) == cf.LOWEST


def test_a_disabled_controller_reads_as_the_lowest_on_the_next_call(
    people: World, tmp_path: Path
) -> None:  # 4e
    env, hidden, _ = people
    server = server_for(env, "ctl", tmp_path)
    args = {"project": PROJECT, "number": hidden.numbers["restricted"]}
    assert TOKENS["restricted"] in text_of(server, "get_correspondence", args)
    with env.factory(False) as uow:
        view = find_account(uow.conn(), username="ctl")
        assert view is not None
        accounts.disable(uow, account_id=view.account_id, by="user:boss", reason="left")
    after = text_of(server, "get_correspondence", args)  # the same server: no memo
    assert TOKENS["restricted"] not in after
    assert reader_of(context_for(env, "user:ctl")) == cf.LOWEST
    absent = text_of(server, "get_correspondence", {**args, "number": MISSING_NUMBER})
    assert after.replace(args["number"], "X") == absent.replace(MISSING_NUMBER, "X")


def test_a_failure_to_build_the_viewer_reads_as_the_lowest_and_logs_one_warning(
    people: World, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:  # 4f
    """``get_record`` is a core tool: one ``guarded``, so one viewer lookup (a module tool nests a
    second ``guarded``, which builds the viewer again)."""
    env, hidden, _ = people
    flaky = Counting(env.factory, fail_first_read=True)
    server = build_server(flaky, actor="user:ctl", lake_dir=tmp_path / "lake")
    flaky.opened = 0  # the build may have read; the first unit of work of the call is the viewer's
    args = {"record": hidden.numbers["restricted"], "scope": SCOPE}
    with caplog.at_level(logging.WARNING, logger="tl_mcp.errors"):
        reply = text_of(server, "get_record", args)
    absent = text_of(server, "get_record", {**args, "record": MISSING_NUMBER})
    assert TOKENS["restricted"] not in reply  # read as the lowest, never wider
    assert reply.replace(args["record"], "X") == absent.replace(MISSING_NUMBER, "X")
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    line = warnings[0].getMessage()
    assert "user:ctl" in line and "RuntimeError" in line and "boom-secret-message" not in line
    assert warnings[0].exc_info is None
    # the control: the next call builds the viewer again and reads as the controller
    assert TOKENS["restricted"] in text_of(server, "get_record", args)


def test_a_factory_that_always_fails_never_widens_the_viewer(people: World) -> None:
    env, _, _ = people
    ctx = McpContext(
        factory=Counting(env.factory, always=True), actor="user:ctl", authorize=authorize,
        lake=cast(Any, None), objects=None,
    )  # fmt: skip
    assert reader_of(ctx) == cf.LOWEST


def test_a_simulated_person_reads_as_a_person_does(people: World, tmp_path: Path) -> None:  # 4g
    env, hidden, _ = people
    with env.factory(False) as uow:
        accounts.create_account(
            uow, username="simon", display_name="Simon", kind="sim", roles=["user"],
            password=None, by="svc:test",
        )  # fmt: skip
        grant_words(uow, "simon")
    sim = reader_of(context_for(env, "user:simon"))
    assert sim == cf.Viewer(actor="user:simon", level=0, account="user:simon")
    assert sim.level == reader_of(context_for(env, "user:bob")).level
    server = build_server(env.factory, actor="user:simon", lake_dir=tmp_path / "lake")
    bob = server_for(env, "bob", tmp_path)
    for kind in KINDS:
        args = {"project": PROJECT, "number": hidden.numbers[kind]}
        got, expected = (
            text_of(s, "get_correspondence", args).replace("simon", "bob") for s in (server, bob)
        )
        assert got == expected, kind


# --- 5. hook first --------------------------------------------------------------------------------


def test_a_refused_call_builds_no_viewer_and_opens_no_unit_of_work(
    people: World, tmp_path: Path
) -> None:
    env, hidden, _ = people
    counting = Counting(env.factory)

    def hook(actor: str, action: str, resource: str) -> None:
        if actor == "user:ctl":
            raise Forbidden("closed for this test")

    server = build_server(
        counting, actor="user:ctl", authorize_hook=hook, lake_dir=tmp_path / "lake"
    )
    opened = counting.opened
    with pytest.raises(ToolError, match="not allowed: closed for this test"):
        asyncio.run(
            server.call_tool(
                "get_correspondence", {"project": PROJECT, "number": hidden.numbers["restricted"]}
            )
        )
    assert counting.opened == opened  # no viewer lookup and no body read


def test_the_token_hook_still_refuses_a_person(people: World) -> None:
    env, _, _ = people
    _, token = sessions.sign_in(env.factory, username="ctl", password=PASSWORD)
    hook = token_authorizer(env.factory, token)
    with pytest.raises(Forbidden, match="no longer belongs to this server's agent"):
        hook("user:ctl", "mcp.list_models", "x")


# --- 6. no leak across calls ----------------------------------------------------------------------


def test_the_viewer_does_not_outlive_the_call(people: World, tmp_path: Path) -> None:
    env, hidden, _ = people
    args = {"project": PROJECT, "number": hidden.numbers["restricted"]}
    assert cf.current_viewer() == cf.LOWEST
    ctl = text_of(server_for(env, "ctl", tmp_path), "get_correspondence", args)
    assert TOKENS["restricted"] in ctl
    assert cf.current_viewer() == cf.LOWEST
    bob = text_of(server_for(env, "bob", tmp_path), "get_correspondence", args)
    assert TOKENS["restricted"] not in bob
    assert cf.current_viewer() == cf.LOWEST


def test_guarded_sets_the_actors_viewer_and_resets_it_when_the_block_leaves(
    people: World,
) -> None:
    """In this thread, not through ``asyncio.run`` (whose task copies the context): a leak of the
    context variable would show here."""
    env, _, _ = people
    ctl = context_for(env, "user:ctl")
    expected = reader_of(ctl)
    assert expected.level == 1 and cf.current_viewer() == cf.LOWEST
    with guarded(ctl, "get_settings", "x"):
        assert cf.current_viewer() == expected
    assert cf.current_viewer() == cf.LOWEST
    with pytest.raises(ToolError), guarded(ctl, "get_settings", "x"):
        raise ValueError("a failing body")  # the viewer is reset on an error too
    assert cf.current_viewer() == cf.LOWEST
    with guarded(context_for(env, "agent:bot"), "get_settings", "x"):
        assert cf.current_viewer() == cf.LOWEST
    assert cf.current_viewer() == cf.LOWEST


# --- 7. resources and a proposal ------------------------------------------------------------------


def test_a_resource_answers_the_controller_and_not_the_plain_user(
    people: World, tmp_path: Path
) -> None:
    env, hidden, _ = people
    uri = f"tl://record/{SCOPE}/{hidden.numbers['restricted']}"
    missing = resource_text(server_for(env, "bob", tmp_path), f"tl://record/{SCOPE}/{FAKE_ID}")
    ctl = resource_text(server_for(env, "ctl", tmp_path), uri)
    bob = resource_text(server_for(env, "bob", tmp_path), uri)
    number = hidden.numbers["restricted"]
    assert number in ctl and TOKENS["restricted"] in ctl and not ctl.startswith("ERROR")
    assert bob.startswith("ERROR") and TOKENS["restricted"] not in bob
    assert bob.replace(number, FAKE_ID) == missing  # the error names only the key sent


def test_a_proposal_for_a_hidden_record_is_judged_under_the_proposers_viewer(
    people: World, tmp_path: Path
) -> None:
    env, hidden, _ = people
    with env.factory(False) as uow:  # a filing needs an explicit grant, for both readers alike
        for name in ("bob", "ctl"):
            grant_words(uow, name, module="*")
    args: dict[str, Any] = {
        "project": PROJECT, "number": hidden.numbers["restricted"],
        "domain": "general", "subtype": "letter",
    }  # fmt: skip
    absent = {**args, "number": MISSING_NUMBER}
    bob = text_of(server_for(env, "bob", tmp_path), "propose_triage", args)
    nothing = text_of(server_for(env, "bob", tmp_path), "propose_triage", absent)
    assert bob.startswith("ERROR")
    assert bob.replace(args["number"], "X") == nothing.replace(MISSING_NUMBER, "X")
    ctl = text_of(server_for(env, "ctl", tmp_path), "propose_triage", args)
    assert not ctl.startswith("ERROR"), ctl[:300]


def test_a_misleading_text_stands_after_the_triage(people: World, tmp_path: Path) -> None:
    env, hidden, _ = people
    with env.factory(False) as uow:
        grant_words(uow, "ctl", module="*")
    number = hidden.numbers["open"]
    with env.factory(True) as uow:
        item = correspondence.item_view(uow.conn(), SCOPE, number)
    args: dict[str, Any] = {
        "project": PROJECT, "number": number, "domain": "general", "subtype": "letter",
        "summary": "Files nothing",
    }  # fmt: skip
    server = server_for(env, "ctl", tmp_path)

    other = env.create_record("P123-REC-0777").stream_id

    def summary(**more: Any) -> str:
        out = json.loads(text_of(server, "propose_triage", {**args, **more}))
        return json.loads(out["content"][0]["text"])["proposal"]["summary"]

    assert item.number == number
    assert (
        summary()
        == f"Triage {number} as general/letter, response required: yes{AGENT_MARK}Files nothing"
    )
    assert summary(referenced_ids=[other]) == (
        f"Triage {number} as general/letter, references P123-REC-0777, response required: yes"
        f"{AGENT_MARK}Files nothing"
    )
    # what the subtype does on receipt is said
    assert summary(domain="document_control", subtype="submittal") == (
        f"Triage {number} as document_control/submittal, starts the clocks of the subtype on "
        f"receipt, response required: yes{AGENT_MARK}Files nothing"
    )
