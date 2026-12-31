"""No agent proposes, and no policy runs, an act of a route or of work that is not a person's to
hand on (P2-RT2A S7b; ADR-0040 decision 17, ADR-0070 decision 7).

The list of what may be proposed is closed: every command of the route and assign modules is in it
or in the never-delegable list, so a new command fails here until someone places it.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

from tl_core.modules import module_commands, module_proposables

TOOLS = Path(__file__).resolve().parents[1] / "tools"
MODULES = ("route", "assign")

#: What an agent may propose; a person with the command's word accepts.
MAY_PROPOSE = frozenset({"CreateTraveler", "RecordStep", "SetTravelerLocation", "OfferAssignment"})
#: Confirm, refuse, lift, waive, hold, add, void, reconfigure; every act on an assignment but the
#: offer; every act on a crew.
NEVER = frozenset(
    {
        "ConfirmStep",
        "RefuseStep",
        "LiftHold",
        "WaiveStep",
        "HoldStep",
        "AddStep",
        "VoidTraveler",
        "ReconfigureTraveler",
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
    }
)


#: Acts of another module that are a person's too: the result and the check of an inspection.
NEVER_ELSEWHERE = frozenset({"RecordInspectionResult", "VerifyInspection"})


def test_every_route_and_assign_command_is_placed() -> None:
    commands = {c.name for c in module_commands() if c.module in MODULES}
    assert commands == MAY_PROPOSE | NEVER, "place a new command in one of the two lists"
    assert not MAY_PROPOSE & NEVER


def test_no_module_proposes_a_never_delegable_command() -> None:
    proposed = {item.model.__name__ for item in module_proposables().values()}
    assert NEVER_ELSEWHERE <= {c.name for c in module_commands()}
    assert not proposed & (NEVER | NEVER_ELSEWHERE)
    assert proposed >= MAY_PROPOSE


def test_nothing_of_route_or_assign_is_eligible_for_delegation() -> None:
    marks = tomllib.loads((TOOLS / "delegation_marks.toml").read_text())
    eligible = set(marks.get("eligible", {}))
    eligible |= {c.name for c in module_commands() if c.meta.get("delegation") == "eligible"}
    assert not eligible & (NEVER | NEVER_ELSEWHERE | MAY_PROPOSE)
    for command in module_commands():
        if command.module in MODULES:
            assert command.meta["delegation"] == "excluded:reserved", command.name
