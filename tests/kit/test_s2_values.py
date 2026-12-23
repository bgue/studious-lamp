"""``Value``: every source and conversion, absent, null, default and required (P2-KIT-S2).

Read through ``apply`` on a connection that records what would be bound, so no database is needed.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, cast

import pytest
from sqlalchemy import Connection
from tl_core.kit.projector import KitProjector
from tl_core.ledger import Event
from tl_schema.kit.ir import EventIR, KitModule, RowOp, Value

TABLE = "cur_awp_cwp"
EVENT = "Test.Happened"
RECORDED = datetime.fromisoformat("2026-03-01T10:00:00+02:00")
EFFECTIVE = datetime.fromisoformat("2026-02-01T00:00:00+00:00")


class _Done:
    rowcount = 1


class _Conn:
    def __init__(self) -> None:
        self.bound: list[dict[str, Any]] = []

    def execute(self, _sql: object, params: dict[str, Any]) -> _Done:
        self.bound.append(dict(params))
        return _Done()


def event(payload: dict[str, Any]) -> Event:
    return Event(
        event_type=EVENT,
        payload=payload,
        seq=7,
        event_id="EV1",
        stream_id="S1",
        stream_type="awp.CWP",
        stream_version=3,
        scope="project:P1",
        actor="user:uma",
        recorded_at=RECORDED,
        effective_at=EFFECTIVE,
        correlation_id="C1",
        causation_id=None,
        source="test",
        prev_hash=None,
        hash="h",
    )


def bound(value: Value, payload: dict[str, Any]) -> Any:
    """What column ``discipline`` of an insert is bound to."""
    op = RowOp(op="insert", table=TABLE, key=(), set=(("discipline", value),))
    kit = KitModule("t", "t_t", (), (EventIR(EVENT, (op,)),), ())
    conn = _Conn()
    KitProjector(kit).apply(cast(Connection, conn), event(payload))
    (found,) = [v for k, v in conn.bound[0].items() if k.endswith("discipline")]
    return found


@pytest.mark.parametrize(
    ("value", "payload", "expected"),
    [
        (Value("payload", "a"), {"a": "x"}, "x"),
        (Value("payload", "a"), {}, None),
        (Value("payload", "a"), {"a": None}, None),
        (Value("payload", "a", default="d"), {}, "d"),
        (Value("payload", "a", default="d"), {"a": None}, "d"),
        (Value("payload", "a", default="d"), {"a": ""}, ""),
        (Value("payload", "a", default=0), {"a": False}, False),
        (Value("payload", "a", default="5", convert="int"), {}, 5),
        (Value("payload", "a", required=True), {"a": "x"}, "x"),
        (Value("payload", "a", required=True), {"a": None}, None),
        (Value("change", "a"), {"changes": {"a": ["old", "new"]}}, "new"),
        (Value("change", "a"), {"changes": {}}, None),
        (Value("change", "a", default="d"), {"changes": {"a": ["old", None]}}, "d"),
        (Value("const", const=4), {}, 4),
        (Value("stream"), {}, "S1"),
        (Value("scope"), {}, "project:P1"),
        (Value("actor"), {}, "user:uma"),
        (Value("seq"), {}, 7),
        (Value("event_id"), {}, "EV1"),
        (Value("correlation_id"), {}, "C1"),
        (Value("recorded_at"), {}, "2026-03-01T08:00:00.000000+00:00"),
        (Value("effective_at"), {}, "2026-02-01T00:00:00.000000+00:00"),
        (Value("recorded_at", convert="date"), {}, "2026-03-01"),
        (Value("payload", "a", convert="int"), {"a": "12"}, 12),
        (Value("payload", "a", convert="bool"), {"a": 1}, True),
        (Value("payload", "a", convert="float"), {"a": "1.5"}, 1.5),
        (Value("payload", "a", convert="text"), {"a": 12}, "12"),
        (Value("payload", "a", convert="json"), {"a": {"b": 1, "a": "é"}}, '{"a":"é","b":1}'),
        (Value("payload", "a", convert="json"), {"a": []}, "[]"),
        (Value("payload", "a", convert="json"), {}, None),
        (
            Value("payload", "a", convert="utc"),
            {"a": "2026-01-02T03:00:00+03:00"},
            "2026-01-02T00:00:00.000000+00:00",
        ),
        (Value("payload", "a", convert="date"), {"a": "2026-01-02T23:00:00Z"}, "2026-01-02"),
        (Value("payload", "a", convert="count"), {"a": [1, 2, 3]}, 3),
        (Value("payload", "a", convert="count"), {"a": []}, 0),
        (Value("payload", "a", convert="int"), {}, None),
        (Value("payload", "a", convert="utc"), {"a": None}, None),
    ],
)
def test_a_value(value: Value, payload: dict[str, Any], expected: Any) -> None:
    found = bound(value, payload)
    assert found == expected and type(found) is type(expected)


@pytest.mark.parametrize(
    ("value", "payload"),
    [
        (Value("payload", "a", required=True), {}),
        (Value("payload", "a", required=True, default="d"), {}),
        (Value("change", "a", required=True), {"changes": {}}),
        (Value("change", "a", required=True), {}),
    ],
)
def test_an_absent_required_field_raises_its_name(value: Value, payload: dict[str, Any]) -> None:
    with pytest.raises(KeyError, match="^'a'$"):
        bound(value, payload)


def test_a_naive_time_is_refused() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        bound(Value("payload", "a", convert="utc"), {"a": "2026-01-02T03:00:00"})


def test_item_and_position() -> None:
    op = RowOp(
        op="insert_rows",
        table=TABLE,
        key=(),
        rows="list",
        set=(
            ("id", Value("item", "n", required=True)),
            ("discipline", Value("item")),
            ("cwa_id", Value("position")),
        ),
    )
    kit = KitModule("t", "t_t", (), (EventIR(EVENT, (op,)),), ())
    conn = _Conn()
    KitProjector(kit).apply(cast(Connection, conn), event({"list": [{"n": "a"}, {"n": "b"}]}))
    rows = [{k.split("_", 1)[1]: v for k, v in p.items() if "_" in k} for p in conn.bound[:2]]
    assert [(r["id"], r["discipline"], r["cwa_id"]) for r in rows] == [
        ("a", {"n": "a"}, 1),
        ("b", {"n": "b"}, 2),
    ]


@pytest.mark.parametrize("payload", [{}, {"list": None}, {"list": []}])
def test_no_rows_is_no_insert(payload: dict[str, Any]) -> None:
    op = RowOp(op="insert_rows", table=TABLE, key=(), rows="list", set=(("id", Value("item")),))
    kit = KitModule("t", "t_t", (), (EventIR(EVENT, (op,)),), ())
    conn = _Conn()
    KitProjector(kit).apply(cast(Connection, conn), event(payload))
    assert len(conn.bound) == 1  # the envelope row only


def _run(op: RowOp, payload: dict[str, Any]) -> None:
    kit = KitModule("t", "t_t", (), (EventIR(EVENT, (op,)),), ())
    KitProjector(kit).apply(cast(Connection, _Conn()), event(payload))


def test_an_absent_required_change_raises_on_an_update_too() -> None:
    """An update leaves an absent change field out of its SET list, unless it is required."""
    op = RowOp(
        op="update",
        table=TABLE,
        key=(("id", Value("stream")),),
        set=(("discipline", Value("change", "a", required=True)),),
    )
    with pytest.raises(KeyError, match="^'a'$"):
        _run(op, {"changes": {}})


def test_an_absent_required_item_field_raises_its_name() -> None:
    op = RowOp(
        op="insert_rows",
        table=TABLE,
        key=(),
        rows="list",
        set=(("id", Value("item", "node", required=True)),),
    )
    with pytest.raises(KeyError, match="^'node'$"):
        _run(op, {"list": [{"row": "a"}]})
