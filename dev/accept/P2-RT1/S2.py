"""Acceptance for P2-RT1 S2: route.Traveler and assign.Assignment schema and module specs (SQLite).

Run: ``uv run python dev/accept/P2-RT1/S2.py``. The schema checks are the tests of
``packages/tl-schema/tests/test_route_assign_schema.py``; the module checks run each projector on
hand-written events: a traveler (``Record.Created``, ``Traveler.Created``, ``Step.Recorded`` twice
by two accounts, ``Step.Confirmed``, ``Step.Held``, ``Step.HoldLifted``, ``Step.ConfirmRefused``)
and an assignment with two lines.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

from sqlalchemy import Connection, create_engine, text
from tl_core.ledger import Event
from tl_core.modules import load_modules
from tl_core.projection.record import RecordProjector
from tl_mod_assign.names import ASSIGNMENT, ASSIGNMENT_TABLE, LINE_TABLE
from tl_mod_assign.projectors import AssignmentProjector
from tl_mod_route.names import STEP_TABLE, TRAVELER
from tl_mod_route.projectors import TravelerProjector

ROOT = Path(__file__).resolve().parents[3]
TESTS = ROOT / "packages" / "tl-schema" / "tests" / "test_route_assign_schema.py"
STREAM = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
SUBJECT = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P3"

CHECKS: list[tuple[str, str, tuple[Any, ...]]] = [
    (
        "both types are in TYPE_LABELS and OFFLINE_CLASSES",
        "test_type_labels_and_offline_classes",
        (),
    ),
    ("tables, columns and indexes in the DDL", "test_indexes_of_the_four_tables", ()),
    ("step state enum keeps all eight words", "test_step_state_enum_keeps_all_eight_words", ()),
    (
        "traveler workflow: moves, terminal states, the start guard",
        "test_traveler_workflow_moves_terminal_states_and_the_start_guard",
        (),
    ),
    (
        "assignment workflow: moves, terminal states, no guard",
        "test_assignment_workflow_moves_and_terminal_states_and_no_guard",
        (),
    ),
    (
        "numbering P123-TRV-0001, -0002, gap-free",
        "test_numbering_pattern_is_gap_free_and_allocates",
        ("route.Traveler", "TRV", "P123-TRV-0001", "P123-TRV-0002"),
    ),
    (
        "numbering P123-ASG-0001, -0002, gap-free",
        "test_numbering_pattern_is_gap_free_and_allocates",
        ("assign.Assignment", "ASG", "P123-ASG-0001", "P123-ASG-0002"),
    ),
    ("ten words with their table words", "test_exactly_ten_words_with_their_table_words", ()),
    (
        "confirm words state that neither implies the other",
        "test_the_two_confirm_words_state_that_neither_implies_the_other",
        (),
    ),
    (
        "route events: type, record_id, feed_policy none",
        "test_every_event_has_a_type_the_record_id_and_feed_policy_none",
        ("route", "ROUTE_EVENTS"),
    ),
    (
        "assign events: type, record_id, feed_policy none",
        "test_every_event_has_a_type_the_record_id_and_feed_policy_none",
        ("assign", "ASSIGN_EVENTS"),
    ),
    (
        "Step.Recorded done_at is valid-time tagged",
        "test_step_recorded_is_a_fact_with_a_tagged_done_at_and_a_stamped_recorder",
        (),
    ),
    (
        "every event has one valid-time tag",
        "test_assignment_acts_tag_at_and_the_other_events_tag_an_optional_at",
        (),
    ),
    (
        "no route or assign line in the valid-time baseline",
        "test_the_valid_time_baseline_has_no_route_or_assign_line",
        (),
    ),
]


def load_tests() -> ModuleType:
    spec = importlib.util.spec_from_file_location("test_route_assign_schema", TESTS)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def check_module_specs() -> None:
    by_name = {m.name: m for m in load_modules()}
    assert TRAVELER in by_name["route"].record_types
    assert ASSIGNMENT in by_name["assign"].record_types


class Feed:
    def __init__(self, stream_type: str) -> None:
        self.seq = 0
        self.stream_type = stream_type

    def make(self, kind: str, payload: dict[str, object]) -> Event:
        self.seq += 1
        at = datetime(2026, 12, 1, 9, self.seq, tzinfo=UTC)
        return Event(
            event_type=kind,
            payload={"record_id": STREAM, "feed_policy": "none", **payload},
            seq=self.seq,
            event_id=f"EVT{self.seq:06d}",
            stream_id=STREAM,
            stream_type=self.stream_type,
            stream_version=self.seq,
            scope="project:P123",
            actor="user:uma",
            recorded_at=at,
            effective_at=at,
            correlation_id="c",
            causation_id=None,
            source="accept",
            prev_hash=None,
            hash=f"h{self.seq}",
        )


def loaded(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


def step_rows(conn: Connection) -> dict[tuple[str, int], dict[str, Any]]:
    rows = conn.execute(text(f"SELECT * FROM {STEP_TABLE}")).mappings().all()
    return {(r["step_key"], r["attempt"]): dict(r) for r in rows}


def check_traveler_projector() -> None:
    feed = Feed(TRAVELER)
    engine = create_engine("sqlite://")
    record, traveler = RecordProjector(), TravelerProjector()
    with engine.begin() as conn:
        for stmt in record.ddl("sqlite") + traveler.ddl("sqlite"):
            conn.execute(text(stmt))

        def step(kind: str, **fields: Any) -> Event:
            return feed.make(kind, {"step_key": "fit", "attempt": 1, **fields})

        record.apply(
            conn,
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
        )
        traveler.apply(
            conn,
            feed.make(
                "Traveler.Created",
                {
                    "subject_id": SUBJECT,
                    "subject_type": "awp.ScopeItem",
                    "route_package": "co.acme.routes@1.0.0",
                    "route_id": "pipe-spool",
                    "route_version": 1,
                    "route_hash": "a" * 64,
                    "inputs": {},
                    "steps": [
                        {"key": "fit", "included": True, "reason": "always"},
                        {"key": "weld", "included": True, "reason": "always"},
                        {"key": "paint", "included": False, "reason": "dry service"},
                    ],
                    "gate_inspections": {},
                    "activity_ref": None,
                    "location_ref": None,
                    "created_by": "user:uma",
                },
            ),
        )
        rows = step_rows(conn)
        assert sorted(rows) == [("fit", 1), ("weld", 1)]
        assert {r["state"] for r in rows.values()} == {"not_ready"}

        first = step(
            "Step.Recorded", done_at="2026-12-02T09:30:00Z", quantity="12", recorded_by="user:rob"
        )
        second = step(
            "Step.Recorded", done_at="2026-12-02T09:40:00Z", quantity="12", recorded_by="user:ann"
        )
        traveler.apply(conn, first)
        traveler.apply(conn, second)
        rows = step_rows(conn)
        row = rows[("fit", 1)]
        assert len(rows) == 2 and row["state"] == "done"
        assert loaded(row["recorded_by_json"]) == ["user:rob", "user:ann"]
        assert loaded(row["fact_event_ids_json"]) == [first.event_id, second.event_id]

        traveler.apply(
            conn,
            step(
                "Step.Confirmed",
                seen_fact_event_ids=[first.event_id, second.event_id],
                confirmed_by="user:sue",
            ),
        )
        row = step_rows(conn)[("fit", 1)]
        assert row["state"] == "confirmed" and row["confirmed_by"] == "user:sue"

        traveler.apply(conn, step("Step.Held", reason="wrong gasket", held_by="user:rob"))
        assert step_rows(conn)[("fit", 1)]["state"] == "held"
        traveler.apply(conn, step("Step.HoldLifted", reason="replaced", lifted_by="user:sue"))
        assert step_rows(conn)[("fit", 1)]["state"] == "done"  # it has a fact

        traveler.apply(
            conn, step("Step.ConfirmRefused", reason="wrong spool", refused_by="user:sue")
        )
        rows = step_rows(conn)
        assert rows[("fit", 1)]["state"] == "failed"
        assert rows[("fit", 2)]["state"] == "not_ready"


def check_assignment_projector() -> None:
    feed = Feed(ASSIGNMENT)
    engine = create_engine("sqlite://")
    record, assignment = RecordProjector(), AssignmentProjector()
    with engine.begin() as conn:
        for stmt in record.ddl("sqlite") + assignment.ddl("sqlite"):
            conn.execute(text(stmt))
        record.apply(
            conn,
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
        )
        assignment.apply(
            conn,
            feed.make(
                "Assignment.Offered",
                {
                    "traveler_id": SUBJECT,
                    "assignee_kind": "person",
                    "assignee_id": "user:rob",
                    "window_start": "2026-12-02",
                    "window_end": "2026-12-03",
                    "shift": "day",
                    "place": "Bay 4",
                    "location_ref": None,
                    "offered_by": "user:uma",
                    "lines": [
                        {"kind": "step", "traveler_id": SUBJECT, "step_key": "fit"},
                        {"kind": "work", "text": "Clean up", "qty": "2", "unit": "h"},
                    ],
                },
            ),
        )
        row = conn.execute(text(f"SELECT * FROM {ASSIGNMENT_TABLE}")).mappings().one()
        lines = conn.execute(text(f"SELECT * FROM {LINE_TABLE} ORDER BY line_no")).mappings().all()
    assert row["assignee_id"] == "user:rob" and row["traveler_id"] == SUBJECT
    assert [(r["line_no"], r["kind"]) for r in lines] == [(1, "step"), (2, "work")]
    assert lines[0]["step_key"] == "fit" and lines[1]["text"] == "Clean up"


def main() -> int:
    tests = load_tests()
    for label, name, args in CHECKS:
        values = tuple(getattr(tests, a) if a.endswith("_EVENTS") else a for a in args)
        getattr(tests, name)(*values)
        print(f"PASS {label}")
    check_module_specs()
    print("PASS both module specs load through tl_core.modules")
    check_traveler_projector()
    print("PASS traveler round trip: create, record twice, confirm, hold, lift, refuse")
    check_assignment_projector()
    print("PASS assignment round trip: offer with two lines")
    print("S2 ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
