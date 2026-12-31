"""The assign module spec (P2-RT1 S2, S3; P2-RT2A S2): two record types, two projectors, sixteen
commands."""

from __future__ import annotations

from tl_core.kit.projector import KitProjector
from tl_core.modules import ModuleSpec, load_modules
from tl_mod_assign import MODULE
from tl_mod_assign.module import ASSIGN_COMMANDS, projectors, spec
from tl_mod_assign.names import ASSIGNMENT, ASSIGNMENT_EVENTS, CREW, RECORD_TYPES
from tl_mod_assign.projectors import AssignmentProjector


def test_spec_loads_with_the_assignment_and_the_crew() -> None:
    built = spec()
    assert isinstance(built, ModuleSpec)
    assert built.name == MODULE == "assign"
    assert built.record_types == frozenset({ASSIGNMENT, CREW}) == RECORD_TYPES
    assert [type(p) for p in built.projectors()] == [AssignmentProjector, KitProjector]
    assert [type(p) for p in projectors()] == [AssignmentProjector, KitProjector]


def test_sixteen_commands_one_proposal_no_draft() -> None:
    built = spec()
    assert [c.model.__name__ for c in ASSIGN_COMMANDS] == [
        "OfferAssignment",
        "AcceptAssignment",
        "DeclineAssignment",
        "CounterAssignment",
        "AnswerCounter",
        "MarkOnTheWay",
        "MarkOnSite",
        "MarkMissed",
        "MarkAssignmentDone",
        "ConfirmAssignment",
        "CancelAssignment",
        "FormCrew",
        "AddCrewMember",
        "EndCrewMember",
        "SetForeman",
        "DisbandCrew",
    ]
    assert built.commands == "tl_mod_assign.module:ASSIGN_COMMANDS"
    assert [p.tool for p in built.proposable] == ["propose_assignment_offer"]
    assert dict(built.offline_drafts) == {}  # offline class none: every act is online only
    assert dict(built.generic_commands) == {}
    assert not built.company_roles


def test_the_platform_discovers_the_module_through_its_entry_point() -> None:
    by_name = {m.name: m for m in load_modules()}
    assert ASSIGNMENT in by_name["assign"].record_types


def test_projector_handles_exactly_the_eleven_events() -> None:
    assert AssignmentProjector.handles == ASSIGNMENT_EVENTS
    assert ASSIGNMENT_EVENTS == {
        "Assignment.Offered",
        "Assignment.Accepted",
        "Assignment.Done",
        "Assignment.Confirmed",
        "Assignment.Cancelled",
        "Assignment.Declined",
        "Assignment.Countered",
        "Assignment.CounterAnswered",
        "Assignment.OnTheWay",
        "Assignment.OnSite",
        "Assignment.Missed",
    }
