"""The route module spec (P2-RT1 S2): one record type, one projector, ten commands."""

from __future__ import annotations

from tl_core.modules import ModuleSpec, load_modules
from tl_mod_route import MODULE
from tl_mod_route.module import ROUTE_COMMANDS, projectors, spec
from tl_mod_route.names import RECORD_TYPES, TRAVELER, TRAVELER_EVENTS
from tl_mod_route.projectors import TravelerProjector


def test_spec_loads_with_one_record_type_and_one_projector() -> None:
    built = spec()
    assert isinstance(built, ModuleSpec)
    assert built.name == MODULE == "route"
    assert built.record_types == frozenset({TRAVELER}) == RECORD_TYPES
    assert [type(p) for p in built.projectors()] == [TravelerProjector]
    assert [type(p) for p in projectors()] == [TravelerProjector]


def test_eleven_commands_three_proposals_no_draft() -> None:
    built = spec()
    assert [c.model.__name__ for c in ROUTE_COMMANDS] == [
        "CreateTraveler",
        "RecordStep",
        "ConfirmStep",
        "RefuseStep",
        "LiftHold",
        "HoldStep",
        "WaiveStep",
        "AddStep",
        "VoidTraveler",
        "ReconfigureTraveler",
        "SetTravelerLocation",
    ]
    assert built.commands == "tl_mod_route.module:ROUTE_COMMANDS"
    assert [p.tool for p in built.proposable] == [
        "propose_traveler",
        "propose_step_record",
        "propose_traveler_location",
    ]
    assert dict(built.offline_drafts) == {}
    assert dict(built.generic_commands) == {}
    assert not built.company_roles


def test_the_platform_discovers_the_module_through_its_entry_point() -> None:
    by_name = {m.name: m for m in load_modules()}
    assert TRAVELER in by_name["route"].record_types


def test_projector_handles_exactly_the_eleven_events() -> None:
    # its own events, the record that makes its class row and the class events it follows
    assert TravelerProjector.handles == TRAVELER_EVENTS | {"Record.Created", "Item.ClassSet"}
    assert TRAVELER_EVENTS == {
        "Traveler.Created",
        "Step.Recorded",
        "Step.Confirmed",
        "Step.ConfirmRefused",
        "Step.Held",
        "Step.HoldLifted",
        "Step.Waived",
        "Step.Added",
        "Traveler.Voided",
        "Traveler.Reconfigured",
        "Traveler.LocationSet",
    }
