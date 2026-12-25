"""TravelerProjector: the traveler row and the step rows from hand-written events (P2-RT1 S2)."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, text
from tl_core.ledger import Event
from tl_core.projection.record import RecordProjector
from tl_mod_route.names import STEP_TABLE, TRAVELER, TRAVELER_TABLE
from tl_mod_route.projectors import TravelerProjector

BASE = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
STREAM = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
SUBJECT = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3"
STEPS = [
    {"key": "fit", "included": True, "reason": "always", "quantity_planned": "12"},
    {"key": "weld", "included": True, "reason": "always"},
    {"key": "paint", "included": False, "reason": "dry service"},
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
            payload=payload,
            seq=self.seq,
            event_id=f"EVT{self.seq:06d}",
            stream_id=STREAM,
            stream_type=TRAVELER,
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
        for stmt in RecordProjector().ddl(dialect) + TravelerProjector().ddl(dialect):
            conn.execute(text(stmt))
    yield eng
    eng.dispose()


def _apply(engine: Engine, *events: Event) -> None:
    record, traveler = RecordProjector(), TravelerProjector()
    for event in events:
        with engine.begin() as conn:
            for projector in (record, traveler):  # registry order
                if event.event_type in projector.handles:
                    projector.apply(conn, event)


def _steps(engine: Engine) -> dict[tuple[str, int], dict[str, Any]]:
    with engine.connect() as conn:
        rows = conn.execute(text(f"SELECT * FROM {STEP_TABLE}")).mappings().all()
    return {(r["step_key"], r["attempt"]): dict(r) for r in rows}


def _json(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


def _created(feed: Feed) -> list[Event]:
    return [
        feed.make(
            "Record.Created",
            {
                "record_type": TRAVELER,
                "key": "P123-TRV-0001",
                "title": "Spool 12",
                "description": "",
                "psets": {},
            },
        ),
        feed.make(
            "Traveler.Created",
            {
                "record_id": STREAM,
                "subject_id": SUBJECT,
                "subject_type": "awp.ScopeItem",
                "route_package": "co.acme.routes@1.0.0",
                "route_id": "pipe-spool",
                "route_version": 2,
                "route_hash": "a" * 64,
                "inputs": {"length": "12"},
                "steps": STEPS,
                "gate_inspections": {"weld": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"},
                "activity_ref": None,
                "location_ref": "Bay 4",
                "created_by": "user:uma",
                "feed_policy": "none",
            },
        ),
    ]


def _recorded(feed: Feed, who: str, quantity: str | None, attempt: int = 1) -> Event:
    return feed.make(
        "Step.Recorded",
        {
            "record_id": STREAM,
            "step_key": "fit",
            "attempt": attempt,
            "done_at": "2026-12-02T09:30:00Z",
            "quantity": quantity,
            "evidence": {"file_ids": ["F1"]},
            "assignment_id": None,
            "recorded_by": who,
            "feed_policy": "none",
        },
    )


def _act(feed: Feed, kind: str, **fields: Any) -> Event:
    payload = {"record_id": STREAM, "step_key": "fit", "attempt": 1, "feed_policy": "none"}
    return feed.make(kind, {**payload, **fields})


def test_created_makes_the_traveler_row_and_one_not_ready_row_per_included_step(
    engine: Engine,
) -> None:
    feed = Feed()
    _apply(engine, *_created(feed))
    with engine.connect() as conn:
        row = conn.execute(text(f"SELECT * FROM {TRAVELER_TABLE}")).mappings().one()
        version = conn.execute(text("SELECT version FROM cur_core_record")).scalar_one()
    assert (row["subject_id"], row["route_id"], row["route_version"]) == (SUBJECT, "pipe-spool", 2)
    assert row["route_hash"] == "a" * 64 and row["created_by"] == "user:uma"
    assert _json(row["inputs_json"]) == {"length": "12"}
    assert [s["key"] for s in _json(row["steps_json"])] == ["fit", "weld", "paint"]
    assert _json(row["gate_inspections_json"]) == {"weld": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"}
    assert version == feed.version
    steps = _steps(engine)
    assert sorted(steps) == [("fit", 1), ("weld", 1)]  # the excluded step has no row
    assert {s["state"] for s in steps.values()} == {"not_ready"}  # `ready` is never stored
    assert not steps[("fit", 1)]["disagrees"]


def test_first_fact_sets_done_and_a_second_recorder_corroborates(engine: Engine) -> None:
    feed = Feed()
    _apply(engine, *_created(feed))
    first = _recorded(feed, "user:rob", "12")
    _apply(engine, first)
    row = _steps(engine)[("fit", 1)]
    assert row["state"] == "done" and row["quantity"] == "12"
    assert row["done_at"] == "2026-12-02T09:30:00Z"
    assert _json(row["fact_event_ids_json"]) == [first.event_id]
    assert _json(row["recorded_by_json"]) == ["user:rob"]
    assert _json(row["evidence_json"]) == {"file_ids": ["F1"]}

    second = _recorded(feed, "user:ann", "12")
    _apply(engine, second)
    steps = _steps(engine)
    row = steps[("fit", 1)]
    assert len(steps) == 2  # one row, not a second one
    assert _json(row["fact_event_ids_json"]) == [first.event_id, second.event_id]
    assert _json(row["recorded_by_json"]) == ["user:rob", "user:ann"]
    assert row["state"] == "done" and row["quantity"] == "12" and not row["disagrees"]


def test_a_differing_corroborating_quantity_sets_disagrees_and_the_first_stays(
    engine: Engine,
) -> None:
    feed = Feed()
    _apply(engine, *_created(feed))
    _apply(engine, _recorded(feed, "user:rob", "12"), _recorded(feed, "user:ann", "11.5"))
    row = _steps(engine)[("fit", 1)]
    assert row["disagrees"] and row["quantity"] == "12"
    _apply(engine, _recorded(feed, "user:cy", "12.0"))  # agrees with the first: the flag stays set
    assert _steps(engine)[("fit", 1)]["disagrees"]


def test_a_corroboration_without_a_quantity_does_not_disagree(engine: Engine) -> None:
    feed = Feed()
    _apply(engine, *_created(feed))
    _apply(engine, _recorded(feed, "user:rob", "12"), _recorded(feed, "user:ann", None))
    assert not _steps(engine)[("fit", 1)]["disagrees"]


def test_confirmed_stores_the_confirmer(engine: Engine) -> None:
    feed = Feed()
    _apply(engine, *_created(feed))
    recorded = _recorded(feed, "user:rob", "12")
    _apply(engine, recorded)
    _apply(
        engine,
        _act(
            feed,
            "Step.Confirmed",
            seen_fact_event_ids=[recorded.event_id],
            confirmed_by="user:sue",
            at="2026-12-03T08:00:00Z",
        ),
    )
    row = _steps(engine)[("fit", 1)]
    assert row["state"] == "confirmed" and row["confirmed_by"] == "user:sue"
    assert row["confirmed_at"] == "2026-12-03T08:00:00Z"


def test_hold_then_lift_returns_to_done_with_a_fact_and_not_ready_without(engine: Engine) -> None:
    feed = Feed()
    _apply(engine, *_created(feed))
    _apply(engine, _recorded(feed, "user:rob", "12"))
    _apply(engine, _act(feed, "Step.Held", reason="wrong gasket", held_by="user:rob"))
    row = _steps(engine)[("fit", 1)]
    assert row["state"] == "held" and row["held_reason"] == "wrong gasket"
    _apply(engine, _act(feed, "Step.HoldLifted", reason="replaced", lifted_by="user:sue"))
    row = _steps(engine)[("fit", 1)]
    assert row["state"] == "done" and row["held_reason"] is None

    # the weld step never had a fact: its hold lifts back to not_ready
    weld: dict[str, Any] = {"step_key": "weld"}
    _apply(engine, _act(feed, "Step.Held", reason="no rod", held_by="user:rob", **weld))
    assert _steps(engine)[("weld", 1)]["state"] == "held"
    _apply(engine, _act(feed, "Step.HoldLifted", reason="rod", lifted_by="user:sue", **weld))
    assert _steps(engine)[("weld", 1)]["state"] == "not_ready"


def test_confirm_refused_fails_attempt_one_and_opens_attempt_two(engine: Engine) -> None:
    feed = Feed()
    _apply(engine, *_created(feed))
    _apply(engine, _recorded(feed, "user:rob", "12"))
    _apply(engine, _act(feed, "Step.ConfirmRefused", reason="wrong spool", refused_by="user:sue"))
    steps = _steps(engine)
    assert steps[("fit", 1)]["state"] == "failed"
    assert steps[("fit", 1)]["refused_reason"] == "wrong spool"
    assert steps[("fit", 2)]["state"] == "not_ready"
    assert steps[("fit", 2)]["fact_event_ids_json"] is None
    # attempt 2 takes its own first fact
    _apply(engine, _recorded(feed, "user:rob", "12", attempt=2))
    assert _steps(engine)[("fit", 2)]["state"] == "done"


def test_a_step_event_for_a_missing_row_is_a_broken_stream(engine: Engine) -> None:
    feed = Feed()
    _apply(engine, *_created(feed))
    with pytest.raises(LookupError):
        _apply(engine, _act(feed, "Step.Held", step_key="paint", reason="x", held_by="user:rob"))


def test_reset_clears_both_tables(engine: Engine) -> None:
    feed = Feed()
    _apply(engine, *_created(feed))
    with engine.begin() as conn:
        TravelerProjector().reset(conn)
    assert _steps(engine) == {}
    with engine.connect() as conn:
        assert conn.execute(text(f"SELECT count(*) FROM {TRAVELER_TABLE}")).scalar_one() == 0
