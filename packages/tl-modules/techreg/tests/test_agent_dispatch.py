"""An agent reaches no record of a closed module through a command line or an accept (SX1 F3).

``propose_dispatch`` carries only the thread's record in its envelope; the line may name a closed
record by key. The planned commands are judged when the proposal is filed, and again when a person
accepts it, for the agent that filed it.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from tl_adapters.db import DbTarget, create_schema, make_uow_factory, open_uow
from tl_api.thread_runner import thread_runner
from tl_core import confidentiality
from tl_core.auth import accounts
from tl_core.kit.common import version_of
from tl_core.proposals.types import ProposalView
from tl_core.services import agent_scope, proposals
from tl_core.services.commands import Command, CreateRecord
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.links import AddLink, handle_add_link
from tl_core.services.psets import SetPsetValues
from tl_core.services.records import handle_create_record
from tl_core.services.settings import ChangeSetting, handle_change_setting
from tl_core.threads.dispatch import build_dispatch_proposal
from tl_core.threads.errors import DispatchRefusedError
from tl_mod_techreg.testing import RULES, ItemWorld, provider, use_rules
from tl_testkit.quality.punch_world import SCOPE

AGENT = "agent:bot"
REFUSED = f"no scope {SCOPE!r}"
FAILED = "InvalidProposalError: an agent cannot propose this change"


@pytest.fixture
def world(new_db: Callable[[], DbTarget], tmp_path: Path) -> Iterator[ItemWorld]:
    with provider(tmp_path):
        target = new_db()
        create_schema(target)
        made = ItemWorld(target)
        made.people()
        with open_uow(target) as uow:
            accounts.create_account(
                uow, username="bot", display_name="Bot", kind="agent",
                roles=["user"], password=None, by="svc:test",
            )  # fmt: skip
        made._grant("bot", "quality", "user")  # pyright: ignore[reportPrivateUsage]
        for key, value in (
            ("threads.enabled", True),
            ("threads.enabled_types", ["core.Record", "techreg.Item"]),
            ("threads.dispatch.enabled", True),
            ("threads.agents.can_dispatch", "propose"),
        ):
            with open_uow(target) as uow:
                change = ChangeSetting(
                    actor="user:ada", source="test", scope="company", key=key,
                    layer="company", value=value, reason="test", accept_risk=True,
                )  # fmt: skip
                handle_change_setting(uow, change)
        with use_rules(RULES):
            yield made


def _item(world: ItemWorld, key: str = "A-1") -> str:
    line = world.item(f"L-{key}", "piping.line")
    return world.item(key, "piping.iso", line)


def _open(world: ItemWorld, key: str) -> str:
    with open_uow(world.db) as uow:
        made = CreateRecord(
            actor="user:uma", source="test", scope=SCOPE, record_type="core.Record",
            title=key, key=key,
        )  # fmt: skip
        return handle_create_record(uow, made).stream_id


def _dispatch(world: ItemWorld, record: str, line: str) -> ProposalView:
    """``propose_dispatch`` as the MCP tool does it: plan, then file."""
    factory = make_uow_factory(world.db)
    try:
        command = build_dispatch_proposal(
            factory, scope=SCOPE, record_id=record, text=line,
            agent=AGENT, runner=thread_runner(),
        )  # fmt: skip
        return proposals.submit(
            factory, tool="propose_dispatch", agent=AGENT, command=command,
            summary="Dispatch", runner=thread_runner(),
        )  # fmt: skip
    finally:
        factory.dispose()


def _file(world: ItemWorld, command: Command, tool: str) -> ProposalView:
    factory = make_uow_factory(world.db)
    try:
        return proposals.submit(factory, tool=tool, agent=AGENT, command=command, summary="s")
    finally:
        factory.dispose()


def _accept(world: ItemWorld, view: ProposalView) -> ProposalView:
    factory = make_uow_factory(world.db)

    try:
        with open_uow(world.db, readonly=True) as uow:
            viewer = confidentiality.viewer_for_actor(uow.conn(), "user:uma")
        with confidentiality.use_viewer(viewer):
            return proposals.accept_or_fail(
                factory, proposal_id=view.proposal_id, by="user:uma",
                holds=lambda level: level == "user", runner=thread_runner(),
            )  # fmt: skip
    finally:
        factory.dispose()


def _links(world: ItemWorld) -> int:
    return len(world.rows("SELECT from_id FROM cur_links"))


def _filed_rows(world: ItemWorld) -> int:
    return len(world.rows("SELECT proposal_id FROM cur_proposals"))


@pytest.mark.parametrize("on_item", [False, True], ids=["line_names_item", "thread_of_item"])
def test_a_line_that_reaches_an_item_is_refused(world: ItemWorld, on_item: bool) -> None:
    item, other = _item(world), _open(world, "RFI-1")
    links = _links(world)
    with pytest.raises(RecordNotFoundError) as said:
        if on_item:
            _dispatch(world, item, "/link RFI-1")
        else:
            _dispatch(world, other, "/link A-1")
    assert str(said.value) == REFUSED
    assert _filed_rows(world) == 0 and _links(world) == links


def test_a_line_to_an_open_record_is_filed_and_accepted(world: ItemWorld) -> None:
    first, _second = _open(world, "RFI-1"), _open(world, "RFI-2")
    links = _links(world)
    done = _accept(world, _dispatch(world, first, "/link RFI-2"))
    assert done.status == "accepted" and _links(world) == links + 1


def test_a_hidden_key_stays_the_answer_of_an_unknown_one(world: ItemWorld) -> None:
    item, other = _item(world), _open(world, "RFI-1")
    world.run("ada", "SetItemClass", item=item, item_class="restricted", reason="held")
    said: list[str] = []
    for key in ("A-1", "Z-9"):
        with pytest.raises(DispatchRefusedError) as error:
            _dispatch(world, other, f"/link {key}")
        said.append(str(error.value).replace(key, "?"))
    assert said[0] == said[1]


@pytest.mark.parametrize("kind", ["psets", "link", "dispatch", "dispatch_on_item"])
def test_accept_runs_nothing_stored_while_the_filing_check_was_off(
    world: ItemWorld, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    item, other = _item(world), _open(world, "RFI-1")
    with open_uow(world.db, readonly=True) as uow:
        version = version_of(uow.conn(), item)
    with monkeypatch.context() as off:
        off.setattr(agent_scope, "names_a_closed_record", lambda *_: False)
        if kind == "psets":
            values = SetPsetValues(
                actor=AGENT, source="mcp:bot", scope=SCOPE, stream_id=item,
                expected_version=version, pset="weld", layer="standard", values={"welder": "x"},
            )  # fmt: skip
            view = _file(world, values, "update_psets")
        elif kind == "link":
            link = AddLink(
                actor=AGENT, source="mcp:bot", scope=SCOPE, note="n",
                from_id=other, to_id=item,
            )  # fmt: skip
            view = _file(world, link, "link_records")
        elif kind == "dispatch":
            view = _dispatch(world, other, "/link A-1")
        else:
            view = _dispatch(world, item, "/link RFI-1")
    links, events = _links(world), len(world.rows("SELECT event_id FROM events"))
    done = _accept(world, view)
    assert done.status == "failed" and done.reason == FAILED
    assert _links(world) == links
    assert len(world.rows("SELECT event_id FROM events")) == events + 1  # Proposal.Failed only


def test_a_person_still_links_an_item_by_hand(world: ItemWorld) -> None:
    item, other = _item(world), _open(world, "RFI-1")
    links = _links(world)
    link = AddLink(
        actor="user:uma", source="test", scope=SCOPE, note="n",
        from_id=other, to_id=item,
    )  # fmt: skip
    with open_uow(world.db) as uow:
        handle_add_link(uow, link)
    assert _links(world) == links + 1


def test_a_planned_module_command_needs_the_grant_of_its_module(world: ItemWorld) -> None:
    other = _open(world, "RFI-1")
    with pytest.raises(RecordNotFoundError) as said:
        _dispatch(world, other, "/raise rfi Where is the weld map?")
    assert str(said.value) == REFUSED
    world._grant("bot", "correspondence", "user")  # pyright: ignore[reportPrivateUsage]
    assert _dispatch(world, other, "/raise rfi Where is the weld map?").status == "pending"
