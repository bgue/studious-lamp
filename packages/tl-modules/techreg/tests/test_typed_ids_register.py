"""A typed record id answers alike for a hidden register item and a never-made one (S3b, F7).

``uma`` has no clearance: ``hidden`` is an item she may not read. Every case runs with its id and
with one never made, and compares the answer, and the events she could tell them apart by.
"""

from __future__ import annotations

import json
from typing import Any, cast

import pytest
from tl_adapters import _unit
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.integration.contract import InvokeAction
from tl_core.kit.errors import KitRuleError
from tl_core.services import proposals
from tl_core.services.commands import CreateRecord
from tl_core.services.errors import InvalidProposalError
from tl_core.services.psets import SetPsetValues
from tl_core.text import MSG_RECORD_ID
from tl_core.threads.dispatch import (
    DispatchFromThread,
    build_dispatch_proposal,
    handle_dispatch_from_thread,
)
from tl_core.threads.messages import (
    EditThreadMessage,
    PostThreadMessage,
    RetractThreadMessage,
    handle_edit_thread_message,
    handle_post_thread_message,
    handle_retract_thread_message,
)
from tl_core.typed_ids import TypedIdError
from tl_core.util import new_ulid
from tl_mod_techreg.errors import MSG_INVALID_ROWS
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


def test_a_whole_value_reference_still_writes(world: ItemWorld, hidden: str) -> None:
    line = world.item("L-3", LINE)
    assert world.item("I-3", ISO, line)


def test_a_thread_message_and_a_dispatch_refuse_an_id(world: ItemWorld, hidden: str) -> None:
    """Round 3 F4: typed message text answers alike, on post, edit and dispatch."""
    record = world.item("L-4", LINE)
    base: dict[str, Any] = {"actor": "user:uma", "source": "t", "scope": SCOPE}

    def post(ident: str) -> None:
        with open_uow(world.db) as uow:
            cmd = PostThreadMessage(**base, record_id=record, body=f"see {ident}")
            handle_post_thread_message(uow, cmd)

    def edit(ident: str) -> None:
        with open_uow(world.db) as uow:
            cmd = EditThreadMessage(
                **base, record_id=record, message_id=new_ulid(), body=f"see {ident}"
            )
            handle_edit_thread_message(uow, cmd)

    def retract(ident: str) -> None:
        with open_uow(world.db) as uow:
            cmd = RetractThreadMessage(
                **base, record_id=record, message_id=new_ulid(), reason=f"see {ident}"
            )
            handle_retract_thread_message(uow, cmd)

    def dispatch(ident: str) -> None:
        with open_uow(world.db) as uow:
            cmd = DispatchFromThread(
                **base, record_id=record, text=f"/notify @uma see {ident}", token="0" * 64
            )
            handle_dispatch_from_thread(uow, cmd, holds=lambda level: True, runner=cast(Any, None))

    assert answers(world, hidden, post).startswith("body: ")
    assert answers(world, hidden, edit).startswith("body: ")
    assert answers(world, hidden, retract).startswith("reason: ")
    assert answers(world, hidden, dispatch).startswith("text: ")

    def planned(ident: str) -> None:
        build_dispatch_proposal(
            lambda readonly=False: open_uow(world.db, readonly=readonly),
            scope=SCOPE, record_id=record, text=f"/notify @uma see {ident}",
            agent=AGENT, runner=cast(Any, None),
        )  # fmt: skip

    assert answers(world, hidden, planned).startswith("text: ")

    def proposed(ident: str) -> None:
        with open_uow(world.db) as uow:
            cmd = DispatchFromThread(
                actor=AGENT, source="mcp:triage", scope=SCOPE, record_id=record,
                text=f"/notify @uma see {ident}", token="0" * 64,
            )  # fmt: skip
            proposals.propose(
                uow, tool="propose_dispatch", agent=AGENT, command=cmd, summary="a note"
            )

    assert answers(world, hidden, proposed).startswith("text: ")


def test_the_import_preview_marks_a_row_with_an_id_invalid(world: ItemWorld, hidden: str) -> None:
    """Round 3 F7: the preview says which line, for a new row and a changed one."""
    world.item("L-5", LINE)
    mapping = {
        "name": "lines",
        "item_type": LINE,
        "columns": [
            {"column": "Key", "to": "key"},
            {"column": "Welder", "to": "psets.weld.welder"},
            {"column": "Rev", "to": "revision"},
        ],
    }
    seen: list[list[tuple[int, tuple[str, ...]]]] = []
    for ident in (hidden, new_ulid()):
        rows = [
            {"line": 2, "cells": {"Key": "L-100", "Welder": "W1", "Rev": "A"}},
            {"line": 3, "cells": {"Key": "L-101", "Welder": f"see {ident}", "Rev": "A"}},
            {"line": 4, "cells": {"Key": "L-5", "Welder": f"see \u2013{ident}", "Rev": "A"}},
        ]
        with open_uow(world.db, readonly=True) as uow:
            conn = uow.conn()
            with cf.use_viewer(cf.viewer_for_actor(conn, "user:ada")):
                plan = make_plan(conn, SCOPE, PACK, parse_mapping(mapping), rows).plan
        assert [row.key for row in plan.new] == ["L-100"] and not plan.changed
        seen.append([(row.line, row.problems) for row in plan.invalid])
        with pytest.raises(KitRuleError) as caught:
            world.run(
                "ada", "ApplyRegisterImport", pack=PACK, mapping=mapping, rows=rows,
                plan_digest=plan.digest(), skip_invalid=False, run="r1",
            )  # fmt: skip
        assert str(caught.value) == MSG_INVALID_ROWS and not world.has("L-100")
    assert seen[0] == seen[1] == [(n, (f"Welder: {MSG_RECORD_ID}",)) for n in (3, 4)]


@pytest.mark.parametrize("new", ["W1", None])
def test_a_value_from_before_the_rule_is_corrected_by_act_and_by_import(
    world: ItemWorld, monkeypatch: pytest.MonkeyPatch, new: str | None
) -> None:
    old = {"weld": {"welder": f"see {new_ulid()}"}}
    items = [world.item(key, LINE) for key in ("L-1", "L-2")]

    def welder(item: str) -> Any:
        found = world.rows("SELECT psets_json FROM cur_core_record WHERE id = :i", i=item)[0][
            "psets_json"
        ]
        psets = json.loads(found) if isinstance(found, str) else found
        return psets.get("weld", {}).get("welder")

    with monkeypatch.context() as before:
        before.setattr(_unit, "refuse_typed_ids", lambda *_a: None)
        for item in items:
            world.run("ada", "ReviseRegisterItem", item=item, revision="A", values=old)
            assert welder(item) == old["weld"]["welder"]
    world.run(
        "ada", "ReviseRegisterItem", item=items[0], revision="A", values={"weld": {"welder": new}}
    )
    assert welder(items[0]) == new
    if new is None:
        return  # a blank cell of a file changes nothing
    columns = [{"column": "Key", "to": "key"}, {"column": "Welder", "to": "psets.weld.welder"},
               {"column": "Rev", "to": "revision"}]  # fmt: skip
    mapping = {"name": "lines", "item_type": LINE, "columns": columns}
    rows = [{"line": 2, "cells": {"Key": "L-2", "Welder": new, "Rev": "A"}}]
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        with cf.use_viewer(cf.viewer_for_actor(conn, "user:ada")):
            plan = make_plan(conn, SCOPE, PACK, parse_mapping(mapping), rows).plan
    assert len(plan.changed) == 1 and not plan.invalid
    world.run(
        "ada", "ApplyRegisterImport", pack=PACK, mapping=mapping, rows=rows,
        plan_digest=plan.digest(), skip_invalid=False, run="r1",
    )  # fmt: skip
    assert welder(items[1]) == new
