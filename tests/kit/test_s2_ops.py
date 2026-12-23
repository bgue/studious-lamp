"""Every operation of the IR, on existing tables that have children (P2-KIT-S2)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest
from sqlalchemy import Connection, text
from tl_adapters.db import DbTarget, open_uow
from tl_core.kit.hooks import KitHooks
from tl_core.kit.projector import KitProjector
from tl_core.ledger import Event
from tl_core.modules import ModuleLoadError
from tl_core.projection.record import RecordProjector
from tl_schema.kit.ir import (
    ChildIR,
    EventIR,
    Hidden,
    KitModule,
    RecordIR,
    RowOp,
    Value,
)

PARENT = "cur_awp_cwp"
CHILD = "cur_awp_cwp_allocation"
COUNTED = "cur_scaffold_scaffold"
BARE = "cur_awp_readiness"  # no last_seq column
STREAM = "REC1"
_ID = (("id", Value("stream")),)


def _p(name: str, **more: Any) -> Value:
    return Value("payload", name, **more)


def _c(name: str, **more: Any) -> Value:
    return Value("change", name, **more)


RECORD = RecordIR(
    name="Cwp",
    record_type="awp.CWP",
    table=PARENT,
    view="v_awp_cwp",
    noun="package",
    plural="packages",
    hidden=Hidden(kind="open", reason="test"),
    children=(ChildIR("allocations", "Allocations", CHILD, "cwp_id", (), ("row_id",)),),
)
_ALLOCATIONS = RowOp(
    "insert_rows",
    CHILD,
    (),
    rows="allocations",
    set=(
        ("row_id", Value("item", "row", required=True)),
        ("scope", Value("scope")),
        ("cwp_id", Value("stream")),
        ("wbs_node_id", Value("item", "node", required=True)),
        ("percent", Value("item", "percent", default="0")),
    ),
)
EVENTS = (
    EventIR(
        "T.Made",
        (
            RowOp(
                "insert",
                PARENT,
                (),
                set=(
                    ("id", Value("stream")),
                    ("scope", Value("scope")),
                    ("discipline", _p("discipline", required=True)),
                    ("contractor_text", _p("contractor")),
                ),
            ),
            _ALLOCATIONS,
        ),
    ),
    EventIR(
        "T.Replaced",
        (RowOp("delete_rows", CHILD, (("cwp_id", Value("stream")),)), _ALLOCATIONS),
    ),
    EventIR(
        "T.Kept",
        (
            RowOp(
                "update",
                PARENT,
                _ID,
                set=(("discipline", _p("discipline")), ("contractor_text", _p("contractor"))),
                keep_if_null=("discipline", "contractor_text"),
            ),
        ),
    ),
    EventIR(
        "T.Present",
        (
            RowOp(
                "update",
                PARENT,
                _ID,
                set=(("discipline", _p("discipline")), ("contractor_text", _p("contractor"))),
                if_present=("discipline", "contractor_text"),
            ),
        ),
    ),
    EventIR(
        "T.Changed",
        (
            RowOp(
                "update",
                PARENT,
                _ID,
                set=(("discipline", _c("discipline")), ("contractor_text", _c("contractor"))),
            ),
        ),
    ),
    EventIR(
        "T.Twice",
        (
            RowOp("update", PARENT, _ID, set=(("discipline", Value("const", const="one")),)),
            RowOp("update", PARENT, _ID, set=(("contractor_text", Value("const", const="two")),)),
        ),
    ),
    EventIR("T.Counted", (RowOp("update", COUNTED, _ID, add=(("inspection_count", 2),)),)),
    EventIR(
        "T.Evaluated",
        (
            RowOp(
                "insert",
                BARE,
                (),
                set=(
                    ("iwp_id", Value("stream")),
                    ("scope", Value("scope")),
                    ("evaluated_at", Value("recorded_at")),
                    ("today", Value("recorded_at", convert="date")),
                    ("ready", Value("const", const=1)),
                    ("facts_hash", _p("hash")),
                    ("as_of_seq", Value("seq")),
                ),
            ),
        ),
    ),
    EventIR(
        "T.Rechecked",
        (
            RowOp(
                "update",
                BARE,
                (("iwp_id", Value("stream")),),
                if_present=("facts_hash",),
                set=(("facts_hash", _p("facts_hash")),),
            ),
        ),
    ),
    EventIR("T.Custom", (), custom=True, tables=(CHILD,)),
)
KIT = KitModule("test", "test_cwp", (RECORD,), EVENTS, ())


def _custom(conn: Connection, event: Event) -> None:
    conn.execute(
        text(
            f"INSERT INTO {CHILD} (row_id, scope, cwp_id, wbs_node_id, percent, last_seq) "
            "VALUES ('custom', :scope, :id, 'n', '1', :seq)"
        ),
        {"scope": event.scope, "id": event.stream_id, "seq": event.seq},
    )


HOOKS = KitHooks(events={"T.Custom": _custom})


class Stream:
    def __init__(self, db: DbTarget) -> None:
        self.db = db
        self.projector = KitProjector(KIT, HOOKS)
        self.seq = 0
        with open_uow(db) as uow:
            RecordProjector().apply(
                uow.conn(),
                self.event("Record.Created", {"record_type": "awp.CWP", "title": "t"}),
            )

    def event(self, kind: str, payload: dict[str, Any], stream: str = STREAM) -> Event:
        self.seq += 1
        return Event(
            event_type=kind,
            payload=payload,
            seq=self.seq,
            event_id=f"EV{self.seq}",
            stream_id=stream,
            stream_type="awp.CWP",
            stream_version=self.seq,
            scope="project:P1",
            actor="user:uma",
            recorded_at=datetime.fromisoformat("2026-03-01T10:00:00+00:00"),
            effective_at=datetime.fromisoformat("2026-03-01T10:00:00+00:00"),
            correlation_id="C1",
            causation_id=None,
            source="test",
            prev_hash=None,
            hash="h",
        )

    def apply(self, kind: str, payload: dict[str, Any] | None = None, stream: str = STREAM) -> None:
        with open_uow(self.db) as uow:
            self.projector.apply(uow.conn(), self.event(kind, payload or {}, stream))

    def rows(self, table: str, order: str) -> list[dict[str, Any]]:
        with open_uow(self.db, readonly=True) as uow:
            sql = text(f"SELECT * FROM {table} ORDER BY {order}")
            return [dict(r) for r in uow.conn().execute(sql).mappings()]

    def parent(self) -> dict[str, Any]:
        (row,) = self.rows(PARENT, "id")
        return row

    def envelope(self) -> tuple[int, int]:
        (row,) = self.rows("cur_core_record", "id")
        return int(row["version"]), int(row["last_seq"])


ALLOC = [{"row": "a", "node": "n1", "percent": "40"}, {"row": "b", "node": "n2"}]


@pytest.fixture
def stream(db: DbTarget) -> Stream:
    made = Stream(db)
    made.apply("T.Made", {"discipline": "civil", "contractor": "acme", "allocations": ALLOC})
    return made


def test_insert_and_insert_rows(stream: Stream) -> None:
    assert stream.parent()["contractor_text"] == "acme"
    assert stream.parent()["last_seq"] == 2
    assert [(r["row_id"], r["percent"], r["last_seq"]) for r in stream.rows(CHILD, "row_id")] == [
        ("a", "40", 2),
        ("b", "0", 2),
    ]
    assert stream.envelope() == (2, 2)


def test_delete_rows_then_insert_rows_and_none_is_fine(stream: Stream) -> None:
    stream.apply("T.Replaced", {"allocations": [{"row": "c", "node": "n3"}]})
    assert [r["row_id"] for r in stream.rows(CHILD, "row_id")] == ["c"]
    stream.apply("T.Replaced", {"allocations": []})
    stream.apply("T.Replaced", {"allocations": []})
    assert stream.rows(CHILD, "row_id") == []


def test_keep_if_null_keeps_only_on_null(stream: Stream) -> None:
    stream.apply("T.Kept", {"discipline": "steel", "contractor": None})
    row = stream.parent()
    assert (row["discipline"], row["contractor_text"], row["last_seq"]) == ("steel", "acme", 3)


def test_if_present_sets_only_the_fields_that_came(stream: Stream) -> None:
    stream.apply("T.Present", {"contractor": None})
    row = stream.parent()
    assert (row["discipline"], row["contractor_text"]) == ("civil", None)
    stream.apply("T.Present", {"discipline": "steel"})
    assert stream.parent()["discipline"] == "steel"
    stream.apply("T.Present", {})
    assert stream.parent()["last_seq"] == 5
    assert stream.envelope() == (5, 5)


def test_change_sets_the_new_half_and_leaves_the_rest(stream: Stream) -> None:
    stream.apply("T.Changed", {"changes": {"contractor": ["acme", "bolt"]}})
    row = stream.parent()
    assert (row["discipline"], row["contractor_text"]) == ("civil", "bolt")
    stream.apply("T.Changed", {"changes": {}})
    assert stream.parent()["last_seq"] == 4
    stream.apply("T.Changed", {"changes": {"discipline": ["civil", "pipe"]}})
    assert stream.parent()["discipline"] == "pipe"


def test_two_ops_on_one_table(stream: Stream) -> None:
    stream.apply("T.Twice")
    assert (stream.parent()["discipline"], stream.parent()["contractor_text"]) == ("one", "two")


def test_add(stream: Stream) -> None:
    with open_uow(stream.db) as uow:
        uow.conn().execute(
            text(
                f"INSERT INTO {COUNTED} (id, scope, request_id, inspection_count, last_seq) "
                "VALUES (:id, 'project:P1', 'r', 1, 1)"
            ),
            {"id": STREAM},
        )
    stream.apply("T.Counted")
    stream.apply("T.Counted")
    (row,) = stream.rows(COUNTED, "id")
    assert (row["inspection_count"], row["last_seq"]) == (5, 4)


def test_a_table_without_last_seq(stream: Stream) -> None:
    stream.apply("T.Evaluated", {"hash": "h1"})
    stream.apply("T.Rechecked", {"facts_hash": "h2"})
    stream.apply("T.Rechecked", {})
    assert stream.rows(BARE, "iwp_id")[0]["facts_hash"] == "h2"
    with pytest.raises(LookupError, match=BARE):
        stream.apply("T.Rechecked", {}, "NOPE")


@pytest.mark.parametrize("kind", ["T.Kept", "T.Present", "T.Changed", "T.Twice", "T.Counted"])
def test_an_update_with_no_row_raises(stream: Stream, kind: str) -> None:
    # The envelope exists, so only the missing typed row can raise.
    with open_uow(stream.db) as uow:
        RecordProjector().apply(
            uow.conn(),
            stream.event("Record.Created", {"record_type": "awp.CWP", "title": "t"}, "OTHER"),
        )
    table = COUNTED if kind == "T.Counted" else PARENT
    with pytest.raises(LookupError, match=f"no {table} row"):
        stream.apply(kind, {}, "OTHER")


def test_a_stream_without_an_envelope_raises(stream: Stream) -> None:
    with pytest.raises(LookupError, match="cur_core_record"):
        stream.apply("T.Replaced", {}, "NOPE")


def test_an_unknown_event_type(stream: Stream) -> None:
    with pytest.raises(ValueError, match="test_cwp cannot apply event type: T.Other"):
        stream.apply("T.Other")


def test_custom_runs_the_hook_then_moves_the_envelope(stream: Stream) -> None:
    stream.apply("T.Custom")
    assert [r["row_id"] for r in stream.rows(CHILD, "row_id")] == ["a", "b", "custom"]
    assert stream.envelope() == (3, 3)


def test_reset_leaves_no_stale_row_and_replay_gives_the_same(db: DbTarget) -> None:
    custom_only = KitModule("test", "test_cwp", (), (EVENTS[-1],), ())
    stream = Stream(db)
    stream.projector = KitProjector(custom_only, HOOKS)
    stream.apply("T.Custom")
    before = stream.rows(CHILD, "row_id")
    with open_uow(db) as uow:
        stream.projector.reset(uow.conn())
    assert stream.rows(CHILD, "row_id") == []
    stream.seq -= 1
    stream.apply("T.Custom")
    assert stream.rows(CHILD, "row_id") == before


def test_reset_empties_children_first(stream: Stream) -> None:
    """Every owned table is emptied: a child record listed before its parent still goes first."""
    child_record = RecordIR(
        "Allocation", "awp.Allocation", CHILD, "v_awp_cwp", "a", "a", Hidden(kind="open")
    )
    kit = KitModule("test", "test_cwp", (child_record, RECORD), EVENTS, ())
    deleted: list[str] = []
    projector = KitProjector(kit, HOOKS)
    with open_uow(stream.db) as uow:
        conn = uow.conn()

        class Spy:
            def execute(self, sql: Any) -> Any:
                deleted.append(str(sql).removeprefix("DELETE FROM "))
                return conn.execute(sql)

        projector.reset(Spy())  # pyright: ignore[reportArgumentType]
    assert sorted(deleted) == sorted([PARENT, CHILD, COUNTED, BARE])
    assert deleted.index(CHILD) < deleted.index(PARENT)
    assert stream.rows(PARENT, "id") == [] and stream.rows(CHILD, "row_id") == []


@pytest.mark.parametrize("dialect", ["sqlite", "postgres"])
def test_ddl_is_table_and_view_per_record_then_the_other_tables(dialect: str) -> None:
    ddl = KitProjector(KIT, HOOKS).ddl(dialect)
    named = [s.split("(")[0].split(" AS")[0].split()[-1] for s in ddl if " INDEX " not in s]
    assert named == [PARENT, "v_awp_cwp", CHILD, COUNTED, BARE]
    with pytest.raises(ValueError, match="unsupported dialect"):
        KitProjector(KIT, HOOKS).ddl("oracle")


def _one(op: RowOp) -> KitModule:
    return KitModule("test", "test_cwp", (), (EventIR("T.X", (op,)),), ())


BAD = "x; DROP TABLE events"


@pytest.mark.parametrize(
    "kit",
    [
        _one(RowOp("insert", BAD, (), set=_ID)),
        _one(RowOp("insert", PARENT, (), set=((BAD, Value("seq")),))),
        _one(RowOp("insert", PARENT, (), set=(("Id", Value("seq")),))),
        _one(RowOp("insert", PARENT, (), set=(("id\n", Value("seq")),))),
        _one(RowOp("update", PARENT, ((BAD, Value("seq")),))),
        _one(RowOp("update", PARENT, _ID, add=((BAD, 1),))),
        _one(RowOp("update", PARENT, _ID, keep_if_null=(BAD,))),
        _one(RowOp("update", PARENT, _ID, if_present=(BAD,))),
        _one(RowOp("update", PARENT, ())),
        _one(RowOp("delete_rows", CHILD, ())),
        _one(RowOp("insert", "cur_no_such_table", (), set=_ID)),
        KitModule("t", "t_t", (), (EventIR("T.X", (), custom=True, tables=(BAD,)),), ()),
        KitModule(
            "t", "t_t", (RecordIR("R", "t.R", PARENT, BAD, "r", "r", Hidden("open")),), (), ()
        ),
    ],
)
def test_a_bad_declaration_does_not_load(kit: KitModule) -> None:
    hooks = KitHooks(events={e.event_type: _custom for e in kit.events if e.custom})
    with pytest.raises(ModuleLoadError):
        KitProjector(kit, hooks)


@pytest.mark.parametrize(
    "hooks", [None, KitHooks(), KitHooks(events={"T.Custom": _custom, "T.Made": _custom})]
)
def test_a_missing_or_undeclared_hook_does_not_load(hooks: KitHooks | None) -> None:
    with pytest.raises(ModuleLoadError):
        KitProjector(KIT, hooks)


def test_a_child_table_that_no_event_names_is_still_owned(stream: Stream) -> None:
    projector = KitProjector(KitModule("test", "test_cwp", (RECORD,), (), ()))
    assert any(f"EXISTS {CHILD} (" in statement for statement in projector.ddl("sqlite"))
    assert stream.rows(CHILD, "row_id") != []
    with open_uow(stream.db) as uow:
        projector.reset(uow.conn())
    assert stream.rows(CHILD, "row_id") == []
