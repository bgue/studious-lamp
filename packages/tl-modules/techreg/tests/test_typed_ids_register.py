"""A typed record id answers alike for a hidden register item and a never-made one (S3b, F7).

``uma`` has no clearance: ``hidden`` is an item she may not read. Every case runs with its id and
with one never made, and compares the answer, and the events she could tell them apart by.
"""

from __future__ import annotations

from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.integration.contract import InvokeAction
from tl_core.services import proposals
from tl_core.services.commands import CreateRecord
from tl_core.services.errors import InvalidProposalError
from tl_core.services.psets import SetPsetValues
from tl_core.text import MSG_RECORD_ID
from tl_core.typed_ids import TypedIdError
from tl_core.util import new_ulid
from tl_mod_techreg.handlers.imports import make_plan
from tl_mod_techreg.imports.mapping import parse_mapping
from tl_mod_techreg.names import T_VOID
from tl_mod_techreg.testing import PACK, ItemWorld
from tl_testkit.quality.punch_world import SCOPE

from .test_set_class import ISO, LINE, events_in, set_class

AGENT = "agent:triage"


@pytest.fixture
def hidden(world: ItemWorld) -> str:
    line = world.item("L-H", LINE)
    set_class(world, "ada", line, "restricted")
    with open_uow(world.db, readonly=True) as uow:
        assert cf.is_hidden(uow.conn(), line, cf.viewer_for_actor(uow.conn(), "user:uma"))
    return line


def answers(world: ItemWorld, hidden: str, act: Any) -> str:
    """The one refusal ``act(ident)`` gives for both ids; nothing is written."""
    said: list[str] = []
    for ident in (hidden, new_ulid()):
        before = events_in(world)
        with pytest.raises((TypedIdError, InvalidProposalError)) as caught:
            act(ident)
        assert events_in(world) == before
        assert ident not in str(caught.value) and MSG_RECORD_ID in str(caught.value)
        said.append(str(caught.value))
    assert said[0] == said[1]
    return said[0]


def nested(value: str, depth: int) -> Any:
    found: Any = value
    for _ in range(depth):
        found = {"a": [found]}
    return found


def command(**update: Any) -> CreateRecord:
    base = CreateRecord(
        actor=AGENT, source="mcp:triage", scope=SCOPE, record_type="core.Record",
        title="A record", key="P-1",
    )  # fmt: skip
    return base.model_copy(update=update)


@pytest.mark.parametrize(
    ("case", "field"),
    [
        (lambda i: {"key": i}, "key"),
        (lambda i: {"psets": {"x": {"comment": i}}}, "comment"),
        (lambda i: {"psets": {"x": {"comment": "." * 400 + " " + i}}}, "comment"),
        (lambda i: {"psets": {"x": {"comment": nested(i, 10)}}}, "a"),
    ],
    ids=["key", "property", "padded", "nested"],
)
def test_a_proposal(world: ItemWorld, hidden: str, case: Any, field: str) -> None:
    def act(ident: str) -> None:
        def factory(readonly: bool = False) -> Any:
            return open_uow(world.db, readonly=readonly)

        proposed = command(**case(ident))
        proposals.submit(
            factory, tool="create_record", agent=AGENT, command=proposed, summary="a change"
        )

    assert answers(world, hidden, act).startswith(f"{field}: ")


def test_a_proposed_action_parameter(world: ItemWorld, hidden: str) -> None:
    def act(ident: str) -> None:
        with open_uow(world.db) as uow:
            proposals.propose_action(
                uow,
                proposer="user:uma",
                command=InvokeAction(
                    actor="user:uma",
                    source="api",
                    scope=SCOPE,
                    action="notify",
                    parameters={"note": ident},
                ),  # fmt: skip
                summary="run it",
            )

    assert answers(world, hidden, act).startswith("note: ")


@pytest.mark.parametrize(
    ("fields", "field"),
    [
        (lambda i: {"key": f"K-1-{i}"}, "key"),
        (lambda i: {"key": "K-2", "local_no": i}, "local_no"),
        (lambda i: {"key": "K-3", "values": {"weld": {"welder": i}}}, "welder"),
    ],
    ids=["key", "local_no", "property"],
)
def test_create_item(world: ItemWorld, hidden: str, fields: Any, field: str) -> None:
    said = answers(
        world, hidden, lambda i: world.create("uma", item_type=LINE, pack=PACK, **fields(i))
    )
    assert said.split(":")[0] in (field, "title")  # an item's title is its key


def test_set_pset_values_void_and_reject(world: ItemWorld, hidden: str) -> None:
    item = world.item("L-2", LINE)
    version = int(world.scalar("SELECT version FROM cur_core_record WHERE id = :i", i=item))

    def psets(ident: str) -> None:
        with open_uow(world.db) as uow:
            proposals.command_table()["SetPsetValues"][1](
                uow,
                SetPsetValues(
                    actor="user:uma",
                    source="test",
                    scope=SCOPE,
                    stream_id=item,
                    expected_version=version,
                    pset="weld",
                    layer="standard",
                    values={"welder": ident},
                ),  # fmt: skip
            )

    answers(world, hidden, psets)
    answers(world, hidden, lambda i: world.run("ada", "VoidItem", item=item, reason=f"dup of {i}"))
    assert world.state(item) != T_VOID

    with open_uow(world.db) as uow:
        view = proposals.propose_action(
            uow,
            proposer="user:uma",
            command=InvokeAction(actor="user:uma", source="api", scope=SCOPE, action="notify"),
            summary="run it",
        )

    def reject(ident: str) -> None:
        with open_uow(world.db) as uow:
            proposals.reject_proposal(
                uow, proposal_id=view.proposal_id, by="user:uma", reason=f"see {ident}"
            )

    assert answers(world, hidden, reject).startswith("reason: ")


def test_an_import_row(world: ItemWorld, hidden: str) -> None:
    mapping = {"name": "lines", "item_type": LINE, "columns": [{"column": "Key", "to": "key"}]}

    def act(ident: str) -> None:
        rows = [{"line": 2, "cells": {"Key": f"L-{ident}"}}]
        with open_uow(world.db, readonly=True) as uow:
            conn = uow.conn()
            with cf.use_viewer(cf.viewer_for_actor(conn, "user:ada")):
                plan = make_plan(conn, SCOPE, PACK, parse_mapping(mapping), rows).plan
        world.run(
            "ada", "ApplyRegisterImport", pack=PACK, mapping=mapping, rows=rows,
            plan_digest=plan.digest(), skip_invalid=False, run="r1",
        )  # fmt: skip

    answers(world, hidden, act)


def test_a_whole_value_reference_still_writes(world: ItemWorld, hidden: str) -> None:
    line = world.item("L-3", LINE)
    assert world.item("I-3", ISO, line)
