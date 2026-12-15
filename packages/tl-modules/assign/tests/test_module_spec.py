"""The assign module spec (P2-RT1 S2): one record type, one projector, no command yet."""

from __future__ import annotations

from tl_core.modules import ModuleSpec, load_modules
from tl_mod_assign import MODULE
from tl_mod_assign.module import ASSIGN_COMMANDS, projectors, spec
from tl_mod_assign.names import ASSIGNMENT, ASSIGNMENT_EVENTS, RECORD_TYPES
from tl_mod_assign.projectors import AssignmentProjector


def test_spec_loads_with_one_record_type_and_one_projector() -> None:
    built = spec()
    assert isinstance(built, ModuleSpec)
    assert built.name == MODULE == "assign"
    assert built.record_types == frozenset({ASSIGNMENT}) == RECORD_TYPES
    assert [type(p) for p in built.projectors()] == [AssignmentProjector]
    assert [type(p) for p in projectors()] == [AssignmentProjector]


def test_no_command_no_proposal_no_draft_yet() -> None:
    built = spec()
    assert ASSIGN_COMMANDS == ()
    assert dict(built.command_words) == {}
    assert tuple(built.proposable) == ()
    assert dict(built.offline_drafts) == {}  # offline class none: every act is online only
    assert built.commands is None
    assert not built.company_roles


def test_the_platform_discovers_the_module_through_its_entry_point() -> None:
    by_name = {m.name: m for m in load_modules()}
    assert ASSIGNMENT in by_name["assign"].record_types


def test_projector_handles_exactly_the_five_events() -> None:
    assert AssignmentProjector.handles == ASSIGNMENT_EVENTS
    assert ASSIGNMENT_EVENTS == {
        "Assignment.Offered",
        "Assignment.Accepted",
        "Assignment.Done",
        "Assignment.Confirmed",
        "Assignment.Cancelled",
    }
