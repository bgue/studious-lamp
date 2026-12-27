"""S4: a hidden record is the same as one that never existed, in every read of the kit."""

from __future__ import annotations

import json
from collections.abc import Generator
from dataclasses import replace
from typing import Any

import pytest
from sqlalchemy import Connection, text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.kit import reads
from tl_core.services.errors import RecordNotFoundError
from tl_mod_scaffold import _kit
from tl_schema.kit.ir import ChildIR, ColumnIR, Hidden, InputIR, RecordIR
from tl_testkit.scaffold.scaffold_world import SCOPE, World
from tl_testkit.subjects import fill_subjects

KIT = _kit.KIT
RECORD = KIT.record("Scaffold")
REQUEST_FIELD = KIT.command("RegisterScaffold").inputs[0]
TODAY = "2999-01-01"
REQUESTS = "cur_requisitions_scaffold_request"
REQUEST_TYPE = "requisitions.ScaffoldRequest"
NEVER = "P123-SCF-9999"


def _set(world: World, table: str, column: str, value: str | int, record: str) -> None:
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text(f"UPDATE {table} SET {column} = :v WHERE id = :i"), {"v": value, "i": record}
        )
        fill_subjects(uow.conn(), [record])


def _key(world: World, record: str) -> str:
    with open_uow(world.db, readonly=True) as uow:
        return str(
            uow.conn()
            .execute(text("SELECT key FROM cur_core_record WHERE id = :i"), {"i": record})
            .scalar_one()
        )


@pytest.fixture
def cleared(world: World) -> cf.Viewer:
    with open_uow(world.db, readonly=True) as uow:
        return cf.viewer_for_actor(uow.conn(), "user:dora")


@pytest.fixture
def conn(world: World) -> Generator[Connection]:
    with open_uow(world.db, readonly=True) as uow:
        yield uow.conn()


def _erected(world: World) -> str:
    made = world.register()
    world.advance_as(made, "Erecting", "uma")
    world.call("sue", "TagScaffoldGreen", scaffold=made)
    return made


def _everything(world: World, viewer: cf.Viewer, keys: list[str]) -> dict[str, Any]:
    """Every answer the register reads give, as one comparable value."""
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        out: dict[str, Any] = {}
        for name in ("all", "due"):
            page = reads.list_register(
                conn, RECORD, SCOPE, list_name=name, today=TODAY, viewer=viewer
            )
            out[name] = (page.total, page.rows)
            for fmt in ("csv", "jsonl"):
                out[f"{name}.{fmt}"] = reads.export_register(RECORD, page, fmt)
        for filters in ({"tag": "green"}, {"state": "Inspected"}, {"overdue": "true"}):
            page = reads.list_register(
                conn, RECORD, SCOPE, filters=filters, today=TODAY, viewer=viewer
            )
            out[json.dumps(filters)] = (page.total, page.rows)
        for key in keys:
            out[key] = reads.read_register(conn, KIT, RECORD, SCOPE, key, viewer=viewer)
        return out


def test_a_hidden_record_is_a_record_that_never_existed(world: World, cleared: cf.Viewer) -> None:
    secret = world.hidden_record()
    _erected(world)
    before = _everything(world, cf.LOWEST, [NEVER])
    hidden = _erected(world)
    _set(world, "cur_scaffold_scaffold", "for_record_id", secret, hidden)
    key = _key(world, hidden)
    after = _everything(world, cf.LOWEST, [NEVER, key])
    assert after.pop(key) is None
    assert after == before
    assert after["all"][0] == 1
    seen = _everything(world, cleared, [key])
    assert seen["all"][0] == seen["due"][0] == 2
    detail = seen[key]
    assert detail.row["for_key"] is not None
    assert len(detail.children["inspections"]) == 1


def _requests(world: World) -> tuple[str, str, str]:
    """A secret record, a visible request and a hidden one (served record set to the secret)."""
    secret = world.hidden_record()
    shown = world.request(body={"subject": "Visible"})
    hidden = world.request(body={"subject": "Visible too"})
    _set(world, REQUESTS, "for_record_id", secret, hidden)
    return secret, shown, hidden


def test_options_and_resolution(world: World, cleared: cf.Viewer) -> None:
    _, shown, hidden = _requests(world)
    types = [REQUEST_TYPE]
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        lowest = reads.record_options(conn, REQUEST_FIELD, SCOPE, types=types)
        assert [o.id for o in lowest] == [shown]
        assert lowest[0].title == "Visible"
        both = reads.record_options(conn, REQUEST_FIELD, SCOPE, types=types, viewer=cleared)
        assert [o.id for o in both] == [shown, hidden]
        for query in ("Visible too", _key(world, hidden)):
            assert reads.record_options(conn, REQUEST_FIELD, SCOPE, types=types, query=query) == []

        def refusal(key: str, viewer: cf.Viewer = cf.LOWEST) -> str:
            with pytest.raises(RecordNotFoundError) as refused:
                reads.resolve_record(conn, REQUEST_FIELD, SCOPE, key, types=types, viewer=viewer)
            return str(refused.value)

        assert refusal(_key(world, hidden)) == refusal("P123-NOPE-1") == reads.MSG_NOT_FOUND
        assert (
            reads.resolve_record(
                conn, REQUEST_FIELD, SCOPE, _key(world, hidden), types=types, viewer=cleared
            )
            == hidden
        )


def test_options_take_only_live_records_of_the_types_and_states(world: World) -> None:
    approved = world.request(body={"subject": "Approved one"})
    waiting = world.request(approve=False, body={"subject": "Waiting one"})
    voided = world.request(body={"subject": "Voided one"})
    _set(world, "cur_core_record", "voided", 1, voided)
    iwp = world.iwp("IWP-1")
    types = [REQUEST_TYPE, "awp.IWP"]
    any_state = InputIR(
        name="x", label="X", kind="record", record_types=(REQUEST_TYPE,), record_states=()
    )
    first_states = InputIR(
        name="x",
        label="X",
        kind="record",
        record_types=(REQUEST_TYPE, "awp.IWP"),
        record_states=("Requested", "Draft"),
    )
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()

        def ids(field: InputIR, **kw: Any) -> set[str]:
            kw.setdefault("types", types)
            scope = kw.pop("scope", SCOPE)
            return {o.id for o in reads.record_options(conn, field, scope, **kw)}

        assert ids(REQUEST_FIELD) == {approved}
        assert ids(any_state) == {approved, waiting}  # the IWP is not a type the input names
        assert ids(first_states) == {waiting, iwp}  # an IWP with no status is in its first state
        assert ids(first_states, types=["awp.IWP"]) == {iwp}
        assert ids(first_states, types=[]) == set()
        assert ids(REQUEST_FIELD, types=["awp.IWP"]) == set()
        assert ids(any_state, scope="project:P999") == set()
        for record, types_ in ((waiting, types), (voided, types), (approved, ["awp.IWP"])):
            with pytest.raises(RecordNotFoundError) as refused:
                reads.resolve_record(conn, REQUEST_FIELD, SCOPE, _key(world, record), types=types_)
            assert str(refused.value) == reads.MSG_NOT_FOUND


def test_the_query_matches_the_start_of_the_key_or_any_part_of_the_title(world: World) -> None:
    plain = world.request(body={"subject": "Tower North"})
    odd = world.request(body={"subject": "50% of a_b \\ done"})
    types = [REQUEST_TYPE]
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()

        def ids(query: str, **kw: Any) -> list[str]:
            found = reads.record_options(conn, REQUEST_FIELD, SCOPE, types=types, query=query, **kw)
            return [o.id for o in found]

        key = _key(world, plain)
        assert ids("NORTH") == [plain]
        assert ids(key.lower()) == [plain]
        assert ids(key[2:]) == []  # the key matches from its start only
        assert ids("%") == [odd]
        assert ids("_") == [odd]
        assert ids("\\") == [odd]
        assert ids("a\x00") == []
        assert ids("", limit=1) == [plain]
        assert ids("", limit=0) == [plain]


def test_the_query_finds_a_non_ascii_capital(world: World) -> None:
    floor = world.request(body={"subject": "\u00c9tage 1 NORTH"})
    with open_uow(world.db, readonly=True) as uow:
        for query in ("\u00c9tage", "\u00c9TAGE 1", "north"):
            found = reads.record_options(
                uow.conn(), REQUEST_FIELD, SCOPE, types=[REQUEST_TYPE], query=query
            )
            assert [o.id for o in found] == [floor], query


def test_text_a_database_cannot_take_matches_nothing(world: World) -> None:
    world.request()
    bad = "a\ud800"
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        types = [REQUEST_TYPE]
        assert reads.record_options(conn, REQUEST_FIELD, SCOPE, types=types, query=bad) == []
        with pytest.raises(RecordNotFoundError) as refused:
            reads.resolve_record(conn, REQUEST_FIELD, SCOPE, bad, types=types)
        assert str(refused.value) == reads.MSG_NOT_FOUND
        assert reads.read_register(conn, KIT, RECORD, SCOPE, bad) is None
        # a filter with no list of choices, so the text would reach the database
        free = replace(RECORD, filters=(replace(RECORD.filters[1], choices=()),))
        for value in (bad, "a\x00"):
            with pytest.raises(ValueError) as choice:
                reads.list_register(conn, free, SCOPE, today=TODAY, filters={"tag": value})
            assert str(choice.value) == reads.MSG_CHOICE


#: A register over the request table: it has columns that point at records which hide nothing.
REFS = RecordIR(
    name="Request",
    record_type=REQUEST_TYPE,
    table=REQUESTS,
    view="v_unused",
    noun="request",
    plural="requests",
    hidden=Hidden(kind="with_record", column="for_record_id"),
    states=("Requested",),
    columns=(
        ColumnIR(name="key", label="Number", source="envelope", column="key"),
        ColumnIR(name="order_key", label="Order", source="ref_key", column="work_order_id"),
        ColumnIR(name="order_title", label="Order", source="ref_title", column="work_order_id"),
    ),
)


def test_a_reference_to_a_hidden_or_missing_record_is_empty(
    world: World, cleared: cf.Viewer
) -> None:
    secret, shown, hidden = _requests(world)
    _set(world, REQUESTS, "work_order_id", secret, shown)

    def read(viewer: cf.Viewer) -> dict[str, Any]:
        with open_uow(world.db, readonly=True) as uow:
            conn = uow.conn()
            page = reads.list_register(conn, REFS, SCOPE, today=TODAY, viewer=viewer)
            detail = reads.read_register(conn, KIT, REFS, SCOPE, _key(world, shown), viewer=viewer)
            row = next(r for r in page.rows if r["id"] == shown)
            assert detail is not None and detail.row == row
            assert secret not in reads.export_register(REFS, page, "jsonl")
            return row

    lowest = read(cf.LOWEST)
    assert (lowest["order_key"], lowest["order_title"]) == (None, None)
    assert read(cleared)["order_title"] == "Secret"
    _set(world, REQUESTS, "work_order_id", "01NOSUCHRECORD000000000000", shown)
    assert read(cf.LOWEST) == lowest
    assert read(cleared) == lowest
    _set(world, REQUESTS, "work_order_id", hidden, shown)
    assert read(cf.LOWEST) == lowest


def test_a_child_that_is_a_record_is_filtered_itself(world: World, cleared: cf.Viewer) -> None:
    parent = world.register()
    _, shown, hidden = _requests(world)
    for request in (shown, hidden):
        _set(world, REQUESTS, "gridline", parent, request)
    kid = KIT.record("Scaffold").children[0]
    child = ChildIR(
        name="requests",
        label="Requests",
        table=REQUESTS,
        parent_column="gridline",
        columns=(
            kid.columns[0],
            ColumnIR(name="for_key", label="For", source="ref_key", column="for_record_id"),
        ),
        order=("key",),
        record="Request",
    )
    plain = ChildIR(
        name="rows",
        label="Rows",
        table=REQUESTS,
        parent_column="gridline",
        columns=(
            ColumnIR(name="purpose", label="Purpose", source="typed", column="purpose"),
            ColumnIR(name="for_key", label="For", source="ref_key", column="for_record_id"),
        ),
        order=("purpose",),
    )
    kit = replace(KIT, records=(*KIT.records, REFS))
    record = replace(RECORD, children=(child, plain))
    key = _key(world, parent)

    def read(viewer: cf.Viewer) -> reads.KitDetail:
        with open_uow(world.db, readonly=True) as uow:
            found = reads.read_register(uow.conn(), kit, record, SCOPE, key, viewer=viewer)
            assert found is not None
            return found

    lowest = read(cf.LOWEST)
    assert [c["id"] for c in lowest.children["requests"]] == [shown]
    # a child that is not a record follows its parent; what it points at is still looked up
    assert [r["for_key"] for r in lowest.children["rows"]] == [None, None]
    assert [c["id"] for c in read(cleared).children["requests"]] == [shown, hidden]
    assert sum(r["for_key"] is not None for r in read(cleared).children["rows"]) == 1
    _set(world, "cur_core_record", "voided", 1, shown)
    assert read(cf.LOWEST).children["requests"] == []
