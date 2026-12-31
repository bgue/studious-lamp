"""What the route module gives the platform (``tl_core.modules``; ADR-0010).

The entry point ``throughline.modules`` / ``route`` in this package's ``pyproject.toml`` names
``spec``. The platform calls it once per process. ``Traveler`` is ``draft_only``, with no offline
drafts yet: every act is online. The ``commands`` hook names ``ROUTE_COMMANDS``: eleven commands.
An agent may propose three of them (``PROPOSABLE``; ADR-0070 decision 7). ``Confirm``, ``Refuse``
and ``LiftHold`` are signing acts (``delegation: excluded:reserved``; no delegation policy may name
them); the others carry the same mark, the proposable ones included: no policy may run one without
a person.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from tl_core.modules import (
    ConfidentialSource,
    ModuleSpec,
    ProposableCommand,
    SubjectLink,
)
from tl_core.projection.types import Projector
from tl_core.services.commands import Command

from tl_mod_route import MODULE
from tl_mod_route.commands import (
    AddStep,
    ConfirmStep,
    CreateTraveler,
    HoldStep,
    LiftHold,
    ReconfigureTraveler,
    RecordStep,
    RefuseStep,
    SetTravelerLocation,
    VoidTraveler,
    WaiveStep,
)
from tl_mod_route.credit_source import register as register_credit_source
from tl_mod_route.handlers.acts import (
    handle_add_step,
    handle_set_traveler_location,
    handle_void_traveler,
    handle_waive_step,
)
from tl_mod_route.handlers.confirm import handle_confirm_step, handle_refuse_step
from tl_mod_route.handlers.create import handle_create_traveler
from tl_mod_route.handlers.reconfigure import handle_reconfigure_traveler
from tl_mod_route.handlers.step import handle_hold_step, handle_lift_hold, handle_record_step
from tl_mod_route.names import (
    CLASS_TABLE,
    CREATE,
    RECORD_TYPES,
    STEP_CONFIRM,
    STEP_HOLD,
    STEP_RECORD,
    STEP_WAIVE,
    TRAVELER,
    TRAVELER_RECONFIGURE,
    TRAVELER_VOID,
)
from tl_mod_route.projectors import TravelerProjector

#: Marks (delegation, ADR-0029 decision 7). The reason is the closest word of the closed list:
#: confirming, refusing and lifting a hold sign off the work of another person (``reserved``).
EXCLUDED_RESERVED = "excluded:reserved"


@dataclass(frozen=True)
class RouteCommand:
    """A command row: the model, its handler, its fine access word and its marks."""

    model: type[Command]
    handler: Any  # Callable[[UnitOfWork, Any], CommandResult]
    access: str
    meta: dict[str, str] = field(default_factory=dict[str, str])


#: The module's commands; each row is a command, its handler and its fine word.
ROUTE_COMMANDS: tuple[RouteCommand, ...] = (
    RouteCommand(CreateTraveler, handle_create_traveler, CREATE, {"delegation": EXCLUDED_RESERVED}),
    RouteCommand(RecordStep, handle_record_step, STEP_RECORD, {"delegation": EXCLUDED_RESERVED}),
    RouteCommand(ConfirmStep, handle_confirm_step, STEP_CONFIRM, {"delegation": EXCLUDED_RESERVED}),
    RouteCommand(RefuseStep, handle_refuse_step, STEP_CONFIRM, {"delegation": EXCLUDED_RESERVED}),
    RouteCommand(LiftHold, handle_lift_hold, STEP_CONFIRM, {"delegation": EXCLUDED_RESERVED}),
    RouteCommand(HoldStep, handle_hold_step, STEP_HOLD, {"delegation": EXCLUDED_RESERVED}),
    RouteCommand(WaiveStep, handle_waive_step, STEP_WAIVE, {"delegation": EXCLUDED_RESERVED}),
    RouteCommand(AddStep, handle_add_step, STEP_CONFIRM, {"delegation": EXCLUDED_RESERVED}),
    RouteCommand(
        VoidTraveler, handle_void_traveler, TRAVELER_VOID, {"delegation": EXCLUDED_RESERVED}
    ),
    RouteCommand(
        ReconfigureTraveler,
        handle_reconfigure_traveler,
        TRAVELER_RECONFIGURE,
        {"delegation": EXCLUDED_RESERVED},
    ),
    RouteCommand(
        SetTravelerLocation,
        handle_set_traveler_location,
        STEP_RECORD,
        {"delegation": EXCLUDED_RESERVED},
    ),
)


#: What an agent may propose through MCP; a person with the command's word accepts.
PROPOSABLE: tuple[ProposableCommand, ...] = (
    ProposableCommand("propose_traveler", CreateTraveler, handle_create_traveler, "user"),
    ProposableCommand("propose_step_record", RecordStep, handle_record_step, "user"),
    ProposableCommand(
        "propose_traveler_location", SetTravelerLocation, handle_set_traveler_location, "user"
    ),
)


def projectors() -> list[Projector]:
    """Fresh projectors in the order they are registered."""
    return [TravelerProjector()]


def spec() -> ModuleSpec:
    register_credit_source()  # the traveler is a progress source of the awp engine (P2-RT1 S5)
    return ModuleSpec(
        name=MODULE,
        record_types=RECORD_TYPES,
        projectors=projectors,
        # a traveler is hidden with its scope item (P2-RT1 S4, ADR-0040 d27); its gate
        # inspections can name it before its subject is known
        subjects=(SubjectLink(TRAVELER, "cur_route_traveler", "id", "subject_id", late=True),),
        # the traveler carries its subject's class: a chain that ends at a traveler (a scan code on
        # a hold inspection) is past the hops that reach the subject
        confidential=(
            ConfidentialSource(
                frozenset({TRAVELER}), CLASS_TABLE, "id", "class", null_class="internal"
            ),
        ),
        # a traveler allows no generic command (its fields and state change only through the
        # module's commands)
        proposable=PROPOSABLE,
        command_words={c.model.__name__: c.access for c in ROUTE_COMMANDS},
        commands="tl_mod_route.module:ROUTE_COMMANDS",
        read_routers=("tl_mod_route.routes:router",),
        offline_drafts={},
        tools=("tl_mod_route.tools:register_route_tools",),
        cli_groups=("tl_mod_route.cli:traveler_app",),
    )
