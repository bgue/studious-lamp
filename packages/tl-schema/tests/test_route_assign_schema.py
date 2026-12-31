"""The route and assign schemas and fixtures (P2-RT1 S2): tables, workflows, words, events."""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Any

import pytest
from linkml_runtime.utils.schemaview import SchemaView
from tl_adapters.db import as_target, create_schema, open_uow
from tl_core.auth.access_words import load_access_words, table_word
from tl_core.numbering.allocator import allocate_key, segment_values
from tl_core.numbering.config import load_numbering
from tl_core.workflow.definition import NoOpenBlockingConstraintsGuard
from tl_core.workflow.loader import load_workflow
from tl_schema.ddl_loader import statements
from tl_schema.generated.offline_classes import OFFLINE_CLASSES
from tl_schema.generated.type_labels import TYPE_LABELS

ROOT = Path(__file__).resolve().parents[3]
SCHEMA = ROOT / "schema"
FIXTURES = SCHEMA / "fixtures"
ROUTE = SCHEMA / "modules" / "route"
ASSIGN = SCHEMA / "modules" / "assign"

TRAVELER_COLUMNS = [
    "id",
    "scope",
    "subject_id",
    "subject_type",
    "route_package",
    "route_id",
    "route_version",
    "route_hash",
    "inputs_json",
    "steps_json",
    "gate_inspections_json",
    "activity_ref",
    "location_ref",
    "created_by",
    "last_seq",
]
STEP_COLUMNS = [
    "traveler_id",
    "step_key",
    "attempt",
    "state",
    "done_at",
    "quantity",
    "fact_event_ids_json",
    "recorded_by_json",
    "evidence_json",
    "assignment_id",
    "confirmed_by",
    "confirmed_at",
    "disagrees",
    "held_reason",
    "refused_reason",
]
ASSIGNMENT_COLUMNS = [
    "id",
    "scope",
    "traveler_id",
    "assignee_kind",
    "assignee_id",
    "window_start",
    "window_end",
    "shift",
    "place",
    "location_ref",
    "offered_by",
    "accepted_at",
    "done_at",
    "confirmed_by",
    "confirmed_at",
    "cancel_reason",
    "decline_reason",
    "counter_start",
    "counter_end",
    "counter_shift",
    "counter_reason",
    "on_the_way_at",
    "on_site_at",
    "missed_reason",
    "reassigned_from",
    "last_seq",
]
LINE_COLUMNS = [
    "assignment_id",
    "line_no",
    "kind",
    "traveler_id",
    "step_key",
    "text",
    "qty",
    "unit",
]
STEP_STATES = [
    "not_ready",
    "ready",
    "done",
    "confirmed",
    "held",
    "failed",
    "waived",
    "void",
]
#: (file, class, slot) -> longest accepted text.
LENGTHS = {
    ("route", "traveler.yaml", "Traveler", "subject_type"): 64,
    ("route", "traveler.yaml", "Traveler", "route_package"): 80,
    ("route", "traveler.yaml", "Traveler", "route_id"): 64,
    ("route", "traveler.yaml", "Traveler", "activity_ref"): 64,
    ("route", "traveler.yaml", "Traveler", "location_ref"): 120,
    ("route", "traveler.yaml", "Traveler", "created_by"): 64,
    ("route", "traveler.yaml", "TravelerStep", "held_reason"): 300,
    ("route", "traveler.yaml", "TravelerStep", "refused_reason"): 300,
    ("assign", "assignment.yaml", "Assignment", "assignee_id"): 64,
    ("assign", "assignment.yaml", "Assignment", "shift"): 32,
    ("assign", "assignment.yaml", "Assignment", "place"): 200,
    ("assign", "assignment.yaml", "Assignment", "location_ref"): 120,
    ("assign", "assignment.yaml", "Assignment", "offered_by"): 64,
    ("assign", "assignment.yaml", "Assignment", "cancel_reason"): 300,
    ("assign", "assignment.yaml", "AssignmentLine", "text"): 300,
    ("assign", "assignment.yaml", "AssignmentLine", "unit"): 16,
}
WORDS = {
    "route.view": "read",
    "route.traveler.create": "user",
    "route.step.record": "user",
    "route.step.hold": "user",
    "route.step.confirm": "controller",
    "route.step.waive": "controller",
    "route.traveler.void": "controller",
    "route.traveler.reconfigure": "controller",
    "assign.view": "read",
    "assign.offer": "user",
    "assign.accept": "user",
    "assign.confirm": "controller",
    "assign.crew.manage": "controller",  # P2-RT2A S2
}
ROUTE_EVENTS = {
    "Traveler.Created": "TravelerCreatedPayload",
    "Step.Recorded": "StepRecordedPayload",
    "Step.Confirmed": "StepConfirmedPayload",
    "Step.ConfirmRefused": "StepConfirmRefusedPayload",
    "Step.Held": "StepHeldPayload",
    "Step.HoldLifted": "StepHoldLiftedPayload",
    "Step.Waived": "StepWaivedPayload",
    "Step.Added": "StepAddedPayload",
    "Traveler.Voided": "TravelerVoidedPayload",
    "Traveler.Reconfigured": "TravelerReconfiguredPayload",
    "Traveler.LocationSet": "TravelerLocationSetPayload",
}
ASSIGN_EVENTS = {
    "Assignment.Offered": "AssignmentOfferedPayload",
    "Assignment.Accepted": "AssignmentAcceptedPayload",
    "Assignment.Done": "AssignmentDonePayload",
    "Assignment.Confirmed": "AssignmentConfirmedPayload",
    "Assignment.Cancelled": "AssignmentCancelledPayload",
    "Assignment.Declined": "AssignmentDeclinedPayload",
    "Assignment.Countered": "AssignmentCounteredPayload",
    "Assignment.CounterAnswered": "AssignmentCounterAnsweredPayload",
    "Assignment.OnTheWay": "AssignmentOnTheWayPayload",
    "Assignment.OnSite": "AssignmentOnSitePayload",
    "Assignment.Missed": "AssignmentMissedPayload",
    # P2-RT2A S2
    "Crew.Formed": "CrewFormedPayload",
    "Crew.MemberAdded": "CrewMemberAddedPayload",
    "Crew.MemberEnded": "CrewMemberEndedPayload",
    "Crew.ForemanSet": "CrewForemanSetPayload",
    "Crew.Disbanded": "CrewDisbandedPayload",
}
CREW_DAYS = {
    "CrewFormedPayload": "from",
    "CrewMemberAddedPayload": "from",
    "CrewMemberEndedPayload": "to",
    "CrewForemanSetPayload": "from",
    "CrewDisbandedPayload": "to",
}
TRAVELER_MOVES = {
    ("Open", "In progress"),
    ("In progress", "Complete"),
    ("Complete", "Closed"),
    ("Open", "Void"),
    ("In progress", "Void"),
    # version 2 (P2-COMPLETIONS S10): reopen for a withdrawn certificate; void for a module command
    ("Complete", "In progress"),
    ("Complete", "Void"),
}
ASSIGNMENT_MOVES = {
    ("Offered", "Accepted"),
    ("Offered", "Cancelled"),
    ("Offered", "Declined"),
    ("Offered", "Countered"),
    ("Countered", "Declined"),
    ("Countered", "Accepted"),
    ("Countered", "Offered"),
    ("Countered", "Cancelled"),
    ("Accepted", "Done"),
    ("Accepted", "Cancelled"),
    ("Accepted", "On the way"),
    ("Accepted", "On site"),
    ("Accepted", "Missed"),
    ("On the way", "On site"),
    ("On the way", "Done"),
    ("On the way", "Missed"),
    ("On the way", "Cancelled"),
    ("On site", "Done"),
    ("On site", "Missed"),
    ("Done", "Confirmed"),
    ("Done", "Cancelled"),
}


def _view(module: str, name: str) -> Any:
    return SchemaView(str(SCHEMA / "modules" / module / name))


def _annotation(obj: Any, tag: str) -> str | None:
    annotations: Any = getattr(obj, "annotations", None)
    if annotations is None or tag not in annotations:
        return None
    return str(annotations[tag].value)


def _columns(table: str) -> list[str]:
    sql = "\n".join(statements(table, "sqlite"))
    body = sql.split(");", 1)[0]
    return [line.split()[0] for line in body.splitlines()[1:] if line.strip()]


def _moves(path: Path) -> set[tuple[str, str]]:
    return {(s, t.to) for t in load_workflow(path).transitions for s in t.from_states}


def test_type_labels_and_offline_classes() -> None:
    assert TYPE_LABELS["route.Traveler"] == "Traveler"
    assert TYPE_LABELS["assign.Assignment"] == "Assignment"
    assert OFFLINE_CLASSES["route.Traveler"] == "draft_only"
    assert OFFLINE_CLASSES["assign.Assignment"] == "none"


@pytest.mark.parametrize(
    ("table", "columns"),
    [
        ("cur_route_traveler", TRAVELER_COLUMNS),
        ("cur_route_traveler_step", STEP_COLUMNS),
        ("cur_assign_assignment", ASSIGNMENT_COLUMNS),
        ("cur_assign_assignment_line", LINE_COLUMNS),
    ],
)
def test_tables_have_their_columns_in_order(table: str, columns: list[str]) -> None:
    assert _columns(table) == columns
    for dialect in ("sqlite", "postgres"):
        assert statements(table, dialect)


def test_indexes_of_the_four_tables() -> None:
    def sql(table: str) -> str:
        return "\n".join(statements(table, "sqlite"))

    traveler = sql("cur_route_traveler")
    assert "ix_cur_route_traveler_subject ON cur_route_traveler (subject_id)" in traveler
    assert "ix_cur_route_traveler_route ON cur_route_traveler (route_id)" in traveler
    assert traveler.count("CREATE INDEX") == 2

    step = sql("cur_route_traveler_step")
    assert "UNIQUE INDEX IF NOT EXISTS ux_cur_route_traveler_step_traveler_step_attempt" in step
    assert "(traveler_id, step_key, attempt)" in step
    assert "ix_cur_route_traveler_step_state ON cur_route_traveler_step (state)" in step
    assert (
        "ix_cur_route_traveler_step_assignment ON cur_route_traveler_step (assignment_id)" in step
    )
    assert step.count("CREATE INDEX") == 2
    assert "state TEXT NOT NULL DEFAULT 'not_ready'" in step
    assert "disagrees INTEGER NOT NULL DEFAULT 0" in step

    assignment = sql("cur_assign_assignment")
    assert "ix_cur_assign_assignment_traveler ON cur_assign_assignment (traveler_id)" in assignment
    assert "ix_cur_assign_assignment_assignee ON cur_assign_assignment (assignee_id)" in assignment
    assert assignment.count("CREATE INDEX") == 2

    line = sql("cur_assign_assignment_line")
    assert "UNIQUE INDEX IF NOT EXISTS ux_cur_assign_assignment_line_assignment_line" in line
    assert "(assignment_id, line_no)" in line
    assert (
        "ix_cur_assign_assignment_line_step ON cur_assign_assignment_line (traveler_id, step_key)"
        in line
    )
    assert line.count("CREATE INDEX") == 1
    for view in ("v_route_traveler", "v_assign_assignment"):
        for dialect in ("sqlite", "postgres"):
            assert statements(view, dialect)


def test_no_parent_reassignment_crew_or_party_columns_in_rt1() -> None:
    for table in ("cur_assign_assignment", "cur_assign_assignment_line"):
        for column in _columns(table):
            if column != "reassigned_from":  # P2-RT2A S5 adds it, and only it
                assert not re.search(r"parent|reassign|crew|party", column), column


def test_step_state_enum_keeps_all_eight_words() -> None:
    enum = _view("route", "traveler.yaml").get_enum("StepState")
    assert list(enum.permissible_values) == STEP_STATES
    slot = _view("route", "traveler.yaml").induced_slot("state", "TravelerStep")
    assert slot.range == "StepState" and slot.required


def test_assignee_and_line_kind_enums() -> None:
    view = _view("assign", "assignment.yaml")
    assert list(view.get_enum("AssigneeKind").permissible_values) == ["person", "crew"]
    assert list(view.get_enum("LineKind").permissible_values) == ["step", "work"]


@pytest.mark.parametrize(("key", "limit"), sorted(LENGTHS.items()))
def test_text_columns_have_their_length_limit(key: tuple[str, str, str, str], limit: int) -> None:
    module, file, cls, name = key
    pattern = _view(module, file).induced_slot(name, cls).pattern
    assert re.fullmatch(pattern, "x" * limit), key
    assert not re.fullmatch(pattern, "x" * (limit + 1)), key
    assert not re.fullmatch(pattern, ""), key


def test_traveler_route_pin_bounds() -> None:
    view = _view("route", "traveler.yaml")
    version = view.induced_slot("route_version", "Traveler")
    assert version.range == "integer" and version.minimum_value == 1 and version.required
    pattern = view.induced_slot("route_hash", "Traveler").pattern
    assert re.fullmatch(pattern, "a" * 64)
    assert not re.fullmatch(pattern, "a" * 63) and not re.fullmatch(pattern, "A" * 64)
    assert not re.fullmatch(pattern, "a" * 65)


def test_dates_of_the_window_are_iso_dates() -> None:
    view = _view("assign", "assignment.yaml")
    for name in ("window_start", "window_end"):
        pattern = view.induced_slot(name, "Assignment").pattern
        assert re.fullmatch(pattern, "2026-12-31")
        assert not re.fullmatch(pattern, "31/12/2026")


def test_traveler_workflow_moves_terminal_states_and_the_start_guard() -> None:
    path = FIXTURES / "workflows" / "route-traveler.yaml"
    definition = load_workflow(path)
    assert definition.record_type == "route.Traveler"
    assert definition.initial_state == "Open"
    assert definition.state_names() == ["Open", "In progress", "Complete", "Closed", "Void"]
    assert _moves(path) == TRAVELER_MOVES
    for refused in (
        ("Open", "Complete"),
        ("Closed", "Open"),
        ("Void", "Open"),
        ("Complete", "Open"),
    ):
        assert refused not in TRAVELER_MOVES
    sources = {s for t in definition.transitions for s in t.from_states}
    assert [n for n in definition.state_names() if n not in sources] == ["Closed", "Void"]
    guarded = {t.name: t.guards for t in definition.transitions if t.guards}
    assert set(guarded) == {"start"}
    (start,) = guarded["start"]
    assert isinstance(start, NoOpenBlockingConstraintsGuard)
    assert start.phase == "start"
    (move,) = [t for t in definition.transitions if t.name == "start"]
    assert (move.from_states, move.to) == (["Open"], "In progress")


def test_assignment_workflow_moves_and_terminal_states_and_one_guard() -> None:
    path = FIXTURES / "workflows" / "assign-assignment.yaml"
    definition = load_workflow(path)
    assert definition.record_type == "assign.Assignment"
    assert definition.initial_state == "Offered"
    assert definition.state_names() == [
        "Offered",
        "Countered",
        "Declined",
        "Accepted",
        "On the way",
        "On site",
        "Missed",
        "Done",
        "Confirmed",
        "Cancelled",
    ]
    assert _moves(path) == ASSIGNMENT_MOVES
    for refused in (("Offered", "Done"), ("Confirmed", "Cancelled")):
        assert refused not in ASSIGNMENT_MOVES
    sources = {s for t in definition.transitions for s in t.from_states}
    final = ["Declined", "Missed", "Confirmed", "Cancelled"]
    assert [n for n in definition.state_names() if n not in sources] == final
    assert [t.name for t in definition.transitions if t.guards] == ["on_the_way"]


@pytest.mark.parametrize(
    ("record_type", "code", "first", "second"),
    [
        ("route.Traveler", "TRV", "P123-TRV-0001", "P123-TRV-0002"),
        ("assign.Assignment", "ASG", "P123-ASG-0001", "P123-ASG-0002"),
    ],
)
def test_numbering_pattern_is_gap_free_and_allocates(
    record_type: str, code: str, first: str, second: str
) -> None:
    patterns = load_numbering(FIXTURES / "numbering" / "patterns.yaml")
    pattern = patterns.find("project:P123", record_type)
    assert pattern is not None and pattern.type_code == code
    assert pattern.gap_free is True
    assert pattern.template == "{project}-{type}-{seq:4}"
    assert pattern.id == record_type
    with tempfile.TemporaryDirectory() as tmp:
        target = as_target(Path(tmp) / "ledger.db")
        create_schema(target)
        keys: list[str] = []
        for _ in range(2):
            with open_uow(target) as uow:
                keys.append(
                    allocate_key(
                        uow,
                        pattern=pattern,
                        scope="project:P123",
                        values=segment_values(pattern, "project:P123"),
                        record_id=None,
                        record_type=record_type,
                        actor="user:seed",
                        source="test",
                    ).key
                )
    assert keys == [first, second]


def test_exactly_thirteen_words_with_their_table_words() -> None:
    words = load_access_words()
    found = {w: t for w, t in words.items() if w.startswith(("route.", "assign."))}
    assert found == WORDS
    assert len(found) == 13
    for word, table in WORDS.items():
        assert table_word(word) == table


def test_the_two_confirm_words_state_that_neither_implies_the_other() -> None:
    text = (SCHEMA / "settings" / "access-words.yaml").read_text(encoding="utf-8")
    note = (
        "`assign.confirm` writes `Step.Confirmed` only when the actor also holds "
        "`route.step.confirm`"
    )
    assert text.count(note) == 2
    assert text.index(note) < text.index("  route.step.confirm: controller")
    assert text.index("  route.step.confirm: controller") < text.index("  assign.view: read")
    assert text.rindex(note) < text.index("  assign.confirm: controller")
    assert text.count("neither word implies the other") == 2


@pytest.mark.parametrize(("module", "events"), [("route", ROUTE_EVENTS), ("assign", ASSIGN_EVENTS)])
def test_every_event_has_a_type_the_record_id_and_feed_policy_none(
    module: str, events: dict[str, str]
) -> None:
    view = _view(module, "events.yaml")
    found: dict[str, str] = {}
    for name in view.schema.classes:
        event = _annotation(view.get_class(name), "tl:event_type")
        if event is not None:
            found[event] = name
    assert found == events
    for name in events.values():
        slots = {s.name: s for s in view.class_induced_slots(name)}
        assert slots["record_id"].required, name
        assert slots["feed_policy"].equals_string == "none" and slots["feed_policy"].required, name


def _slots(module: str, cls: str) -> dict[str, Any]:
    return {s.name: s for s in _view(module, "events.yaml").class_induced_slots(cls)}


def test_step_recorded_is_a_fact_with_a_tagged_done_at_and_a_stamped_recorder() -> None:
    slots = _slots("route", "StepRecordedPayload")
    assert _annotation(slots["done_at"], "tl:valid_time") == "at"
    assert slots["done_at"].range == "datetime" and slots["done_at"].required
    assert slots["recorded_by"].required
    for name in ("step_key", "attempt"):
        assert slots[name].required
    for name in ("quantity", "evidence", "assignment_id", "proposal"):
        assert not slots[name].required
    assert "at" not in slots


def test_step_confirmed_carries_the_facts_the_confirmer_saw() -> None:
    slots = _slots("route", "StepConfirmedPayload")
    assert slots["seen_fact_event_ids"].required and slots["confirmed_by"].required
    assert not slots["assignment_id"].required


def test_assignment_acts_tag_at_and_the_other_events_tag_an_optional_at() -> None:
    for module, events in (("route", ROUTE_EVENTS), ("assign", ASSIGN_EVENTS)):
        for cls_name in events.values():
            slots = _slots(module, cls_name)
            if cls_name in CREW_DAYS:  # a span has a first or a last day, not a moment
                day = f"{CREW_DAYS[cls_name]}_day"
                days = [n for n, s in slots.items() if _annotation(s, "tl:valid_time") is not None]
                assert days == [day] and slots[day].range == "date", cls_name
                assert _annotation(slots[day], "tl:valid_time") == CREW_DAYS[cls_name], cls_name
                continue
            tagged = [n for n, s in slots.items() if _annotation(s, "tl:valid_time") == "at"]
            assert len(tagged) == 1, cls_name
            assert slots[tagged[0]].range == "datetime", cls_name
    for cls_name in (
        "AssignmentAcceptedPayload",
        "AssignmentDonePayload",
        "AssignmentConfirmedPayload",
    ):
        assert _slots("assign", cls_name)["at"].required, cls_name
    for cls_name in ("AssignmentOfferedPayload", "AssignmentCancelledPayload"):
        assert not _slots("assign", cls_name)["at"].required, cls_name
    for cls_name in (
        "TravelerCreatedPayload",
        "StepConfirmedPayload",
        "StepConfirmRefusedPayload",
        "StepHeldPayload",
        "StepHoldLiftedPayload",
    ):
        assert not _slots("route", cls_name)["at"].required, cls_name


def test_the_valid_time_baseline_has_no_route_or_assign_line() -> None:
    baseline = (ROOT / "tests" / "tools" / "valid_time_baseline.toml").read_text()
    assert "tl_mod_route_events" not in baseline
    assert "tl_mod_assign_events" not in baseline


def test_assignment_lines_are_a_table_with_the_step_and_work_fields() -> None:
    slots = {
        s.name: s for s in _view("assign", "assignment.yaml").class_induced_slots("AssignmentLine")
    }
    assert set(slots) == set(LINE_COLUMNS)
    assert slots["kind"].required and slots["assignment_id"].required and slots["line_no"].required
    assert not slots["traveler_id"].required and not slots["step_key"].required
    offered = _slots("assign", "AssignmentOfferedPayload")
    assert offered["lines"].required and offered["assignee_kind"].range == "AssigneeKind"
