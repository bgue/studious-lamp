"""AssignmentProjector: the assignment row and its lines from hand-written events (P2-RT1 S2)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, text
from tl_core.ledger import Event
from tl_core.projection.record import RecordProjector
from tl_mod_assign.names import ASSIGNMENT, ASSIGNMENT_TABLE, LINE_TABLE
from tl_mod_assign.projectors import AssignmentProjector

BASE = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
STREAM = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
TRAVELER = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3"
LINES = [
    {"kind": "step", "traveler_id": TRAVELER, "step_key": "fit"},
    {"kind": "work", "text": "Clean up the bay", "qty": "2.50", "unit": "h"},
]


class Feed:
    def __init__(self) -> None:
        self.seq = 0
        self.version = 0

    def make(self, event_type: str, payload: dict[str, Any]) -> Event:
        self.seq += 1
        self.version += 1
        at = BASE + timedelta(minutes=self.seq)
        return Event(
            event_type=event_type,
            payload={"record_id": STREAM, "feed_policy": "none", **payload},
            seq=self.seq,
            event_id=f"EVT{self.seq:06d}",
            stream_id=STREAM,
            stream_type=ASSIGNMENT,
            stream_version=self.version,
            scope="project:P123",
            actor="user:uma",
            recorded_at=at,
            effective_at=at,
            correlation_id="corr-1",
            causation_id=None,
            source="test",
            prev_hash=None,
            hash=f"hash-{self.seq}",
        )


@pytest.fixture
def engine(new_engine: Callable[[], Engine], dialect: str) -> Iterator[Engine]:
    eng = new_engine()
    with eng.begin() as conn:
        for stmt in RecordProjector().ddl(dialect) + AssignmentProjector().ddl(dialect):
            conn.execute(text(stmt))
    yield eng
    eng.dispose()


def _apply(engine: Engine, *events: Event) -> None:
    record, assignment = RecordProjector(), AssignmentProjector()
    for event in events:
        with engine.begin() as conn:
            (assignment if event.event_type in assignment.handles else record).apply(conn, event)


def _row(engine: Engine) -> dict[str, Any]:
    with engine.connect() as conn:
        row = conn.execute(text(f"SELECT * FROM {ASSIGNMENT_TABLE}")).mappings().one()
    return dict(row)


def _lines(engine: Engine) -> list[dict[str, Any]]:
    with engine.connect() as conn:
        rows = conn.execute(text(f"SELECT * FROM {LINE_TABLE} ORDER BY line_no")).mappings().all()
    return [dict(r) for r in rows]


def _offered(feed: Feed) -> list[Event]:
    return [
        feed.make(
            "Record.Created",
            {
                "record_type": ASSIGNMENT,
                "key": "P123-ASG-0001",
                "title": "Fit spool 12",
                "description": "",
                "psets": {},
            },
        ),
        feed.make(
            "Assignment.Offered",
            {
                "traveler_id": TRAVELER,
                "assignee_kind": "person",
                "assignee_id": "user:rob",
                "window_start": "2026-12-02",
                "window_end": "2026-12-03",
                "shift": "day",
                "place": "Bay 4",
                "location_ref": None,
                "offered_by": "user:uma",
                "lines": LINES,
            },
        ),
    ]


def test_offered_makes_the_row_and_one_line_row_per_line(engine: Engine) -> None:
    feed = Feed()
    _apply(engine, *_offered(feed))
    row = _row(engine)
    assert (row["traveler_id"], row["assignee_kind"], row["assignee_id"]) == (
        TRAVELER,
        "person",
        "user:rob",
    )
    assert (row["window_start"], row["window_end"], row["shift"]) == (
        "2026-12-02",
        "2026-12-03",
        "day",
    )
    assert row["place"] == "Bay 4" and row["offered_by"] == "user:uma"
    assert row["accepted_at"] is None and row["confirmed_by"] is None
    lines = _lines(engine)
    assert [(line["line_no"], line["kind"]) for line in lines] == [(1, "step"), (2, "work")]
    assert (lines[0]["traveler_id"], lines[0]["step_key"]) == (TRAVELER, "fit")
    assert lines[0]["text"] is None and lines[0]["qty"] is None
    assert (lines[1]["text"], lines[1]["unit"]) == ("Clean up the bay", "h")
    assert float(lines[1]["qty"]) == 2.5
    assert lines[1]["traveler_id"] is None and lines[1]["step_key"] is None
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version FROM cur_core_record")).scalar_one()
    assert version == feed.version


def test_accept_done_confirm_store_who_and_when(engine: Engine) -> None:
    feed = Feed()
    _apply(engine, *_offered(feed))
    _apply(engine, feed.make("Assignment.Accepted", {"accepted_by": "user:rob", "at": "T1"}))
    assert _row(engine)["accepted_at"] == "T1"
    _apply(engine, feed.make("Assignment.Done", {"done_by": "user:rob", "at": "T2"}))
    assert _row(engine)["done_at"] == "T2"
    confirmed = feed.make(
        "Assignment.Confirmed",
        {
            "confirmed_by": "user:sue",
            "at": "T3",
            "step_confirmations": [{"traveler_id": TRAVELER, "step_key": "fit", "attempt": 1}],
        },
    )
    _apply(engine, confirmed)
    row = _row(engine)
    assert (row["confirmed_by"], row["confirmed_at"]) == ("user:sue", "T3")
    assert len(_lines(engine)) == 2


def test_cancel_stores_the_reason(engine: Engine) -> None:
    feed = Feed()
    _apply(engine, *_offered(feed))
    _apply(
        engine, feed.make("Assignment.Cancelled", {"cancelled_by": "user:uma", "reason": "moved"})
    )
    assert _row(engine)["cancel_reason"] == "moved"


def test_an_event_for_a_missing_row_is_a_broken_stream(engine: Engine) -> None:
    feed = Feed()
    _apply(engine, _offered(feed)[0])
    with pytest.raises(LookupError):
        _apply(engine, feed.make("Assignment.Accepted", {"accepted_by": "user:rob", "at": "T1"}))


def test_reset_clears_both_tables(engine: Engine) -> None:
    feed = Feed()
    _apply(engine, *_offered(feed))
    with engine.begin() as conn:
        AssignmentProjector().reset(conn)
    assert _lines(engine) == []
    with engine.connect() as conn:
        assert conn.execute(text(f"SELECT count(*) FROM {ASSIGNMENT_TABLE}")).scalar_one() == 0
