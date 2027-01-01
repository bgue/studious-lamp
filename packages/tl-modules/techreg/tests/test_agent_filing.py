"""An agent files no generic command on a record of a module closed to agents (SX1 F3).

The register, like the scaffold register, has no command an agent may propose: every command is
``delegation: excluded:reserved``. A grant in another module does not open its records to the
generic proposal tools, and a hidden item answers as one that was never made.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from tl_adapters.db import DbTarget, create_schema, make_uow_factory, open_uow
from tl_core.auth import accounts
from tl_core.kit.common import version_of
from tl_core.services import agent_scope, proposals
from tl_core.services.commands import Command
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.links import AddLink
from tl_core.services.psets import SetPsetValues
from tl_core.services.records import create_module_record
from tl_core.util import new_ulid
from tl_mod_techreg.testing import RULES, ItemWorld, provider, use_rules
from tl_testkit.quality.punch_world import SCOPE
from tl_testkit.subjects import fill_subjects

AGENT = "agent:bot"
REFUSED = f"no scope {SCOPE!r}"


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
        with use_rules(RULES):
            yield made


def _values(record: str, version: int = 1) -> SetPsetValues:
    return SetPsetValues(
        actor=AGENT, source="mcp:bot", scope=SCOPE, stream_id=record, expected_version=version,
        pset="weld", layer="standard", values={"size_in": "4"},
    )  # fmt: skip


def _filed(world: ItemWorld, command: Command, tool: str = "update_psets") -> str:
    """What filing ``command`` answers: the text of the refusal, or ``filed``."""
    factory = make_uow_factory(world.db)
    try:
        proposals.submit(factory, tool=tool, agent=AGENT, command=command, summary="Set a value")
    except RecordNotFoundError as error:
        return str(error)
    finally:
        factory.dispose()
    return "filed"


def _item(world: ItemWorld) -> str:
    line = world.item("L-1", "piping.line")
    return world.item("200-1045-01", "piping.iso", line)


def _record(world: ItemWorld, record_type: str) -> str:
    key = f"X-{new_ulid()[-12:]}"
    with open_uow(world.db) as uow:
        cmd = Command(actor="user:uma", source="test", scope=SCOPE)
        made = create_module_record(uow, cmd, record_type=record_type, title=key, key=key)
        fill_subjects(uow.conn(), [made.stream_id])
        return made.stream_id


def test_an_agent_files_no_value_on_a_register_item(world: ItemWorld) -> None:
    item = _item(world)
    with open_uow(world.db, readonly=True) as uow:
        version = version_of(uow.conn(), item)
    events = len(world.rows("SELECT event_id FROM events"))
    assert _filed(world, _values(item, version)) == REFUSED
    assert world.rows("SELECT proposal_id FROM cur_proposals") == []
    assert len(world.rows("SELECT event_id FROM events")) == events


def test_a_hidden_item_answers_as_an_id_never_made(world: ItemWorld) -> None:
    item, never = _item(world), new_ulid()
    world.run("ada", "SetItemClass", item=item, item_class="restricted", reason="held")
    hidden, absent = _filed(world, _values(item)), _filed(world, _values(never))
    assert hidden == absent.replace(never, item)
    assert hidden != REFUSED


@pytest.mark.parametrize("end", ["from_id", "to_id"])
def test_a_link_with_an_item_at_either_end_is_refused(world: ItemWorld, end: str) -> None:
    item, other = _item(world), _record(world, "correspondence.TechnicalItem")
    command = AddLink(
        actor=AGENT, source="mcp:bot", scope=SCOPE, relation="relates_to",
        from_id=item if end == "from_id" else other, to_id=item if end == "to_id" else other,
    )  # fmt: skip
    assert _filed(world, command, "link_records") == REFUSED


@pytest.mark.parametrize(
    ("record_type", "closed"),
    [
        ("scaffold.Scaffold", True),  # every scaffold command is excluded:reserved too
        ("correspondence.TechnicalItem", False),
        ("engineering.Tag", False),
    ],
)
def test_the_refusal_is_for_the_modules_closed_to_agents(
    world: ItemWorld, record_type: str, closed: bool
) -> None:
    record = _record(world, record_type)
    with open_uow(world.db, readonly=True) as uow:
        if closed:
            with pytest.raises(RecordNotFoundError) as said:
                agent_scope.check_filing(uow.conn(), AGENT, _values(record))
            assert str(said.value) == REFUSED
        else:
            agent_scope.check_filing(uow.conn(), AGENT, _values(record))
