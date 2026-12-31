"""What the assign module gives the platform (``tl_core.modules``; ADR-0010).

The entry point ``throughline.modules`` / ``assign`` in this package's ``pyproject.toml`` names
``spec``. The platform calls it once per process. ``Assignment`` is offline class ``none``: every
act is online only, so there are no offline drafts. The ``commands`` hook names ``ASSIGN_COMMANDS``:
eleven assignment commands and the five of a crew. An agent may propose one, the offer (ADR-0070
decision 7). The crew
is a kit record (``schema/modules/assign/kit.yaml``, rules in ``hooks.py``; ADR-0070 decision 1);
the assignment is hand-written. ``ConfirmAssignment`` signs off the work of another person
(``delegation: excluded:reserved``); the others carry the same mark, the offer included: no policy
may run one without a person.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from tl_core.kit.engine import KitRow, command_rows
from tl_core.kit.offers import actions_hook
from tl_core.kit.projector import KitProjector
from tl_core.modules import ModuleSpec, ProposableCommand, SubjectLink
from tl_core.projection.types import Projector
from tl_core.services.commands import Command

from tl_mod_assign import MODULE
from tl_mod_assign._kit import KIT, MODELS
from tl_mod_assign.commands import (
    AcceptAssignment,
    AnswerCounter,
    CancelAssignment,
    ConfirmAssignment,
    CounterAssignment,
    DeclineAssignment,
    MarkAssignmentDone,
    MarkMissed,
    MarkOnSite,
    MarkOnTheWay,
    OfferAssignment,
)
from tl_mod_assign.handlers.confirm import handle_confirm_assignment
from tl_mod_assign.handlers.life import (
    handle_accept_assignment,
    handle_answer_counter,
    handle_cancel_assignment,
    handle_counter_assignment,
    handle_decline_assignment,
    handle_mark_assignment_done,
    handle_mark_missed,
    handle_mark_on_site,
    handle_mark_on_the_way,
)
from tl_mod_assign.handlers.offer import handle_offer_assignment
from tl_mod_assign.hooks import HOOKS
from tl_mod_assign.names import ACCEPT, CONFIRM, CREW, OFFER, RECORD_TYPES
from tl_mod_assign.projectors import AssignmentProjector

#: Marks (delegation, ADR-0029 decision 7); ``reserved`` is the closest word of the closed list.
EXCLUDED_RESERVED = "excluded:reserved"


@dataclass(frozen=True)
class AssignCommand:
    """A command row: the model, its handler, its fine access word and its marks."""

    model: type[Command]
    handler: Any  # Callable[[UnitOfWork, Any], CommandResult]
    access: str
    meta: dict[str, str] = field(default_factory=dict[str, str])


#: The hand-written commands of an assignment.
ASSIGNMENT_COMMANDS: tuple[AssignCommand, ...] = (
    AssignCommand(
        OfferAssignment, handle_offer_assignment, OFFER, {"delegation": EXCLUDED_RESERVED}
    ),
    AssignCommand(
        AcceptAssignment, handle_accept_assignment, ACCEPT, {"delegation": EXCLUDED_RESERVED}
    ),
    AssignCommand(
        DeclineAssignment, handle_decline_assignment, ACCEPT, {"delegation": EXCLUDED_RESERVED}
    ),
    AssignCommand(
        CounterAssignment, handle_counter_assignment, ACCEPT, {"delegation": EXCLUDED_RESERVED}
    ),
    AssignCommand(AnswerCounter, handle_answer_counter, OFFER, {"delegation": EXCLUDED_RESERVED}),
    AssignCommand(MarkOnTheWay, handle_mark_on_the_way, ACCEPT, {"delegation": EXCLUDED_RESERVED}),
    AssignCommand(MarkOnSite, handle_mark_on_site, ACCEPT, {"delegation": EXCLUDED_RESERVED}),
    AssignCommand(MarkMissed, handle_mark_missed, OFFER, {"delegation": EXCLUDED_RESERVED}),
    AssignCommand(
        MarkAssignmentDone, handle_mark_assignment_done, ACCEPT, {"delegation": EXCLUDED_RESERVED}
    ),
    AssignCommand(
        ConfirmAssignment, handle_confirm_assignment, CONFIRM, {"delegation": EXCLUDED_RESERVED}
    ),
    AssignCommand(
        CancelAssignment, handle_cancel_assignment, OFFER, {"delegation": EXCLUDED_RESERVED}
    ),
)


#: The crew's commands, from its declaration.
CREW_COMMANDS = command_rows(KIT, MODELS, HOOKS)

#: The module's commands; each row is a command, its handler and its fine word.
ASSIGN_COMMANDS: tuple[AssignCommand | KitRow, ...] = (*ASSIGNMENT_COMMANDS, *CREW_COMMANDS)


#: What an agent may propose through MCP; a person with the command's word accepts.
PROPOSABLE: tuple[ProposableCommand, ...] = (
    ProposableCommand("propose_assignment_offer", OfferAssignment, handle_offer_assignment, "user"),
)


def projectors() -> list[Projector]:
    """Fresh projectors in the order they are registered."""
    return [AssignmentProjector(), KitProjector(KIT, HOOKS)]


def spec() -> ModuleSpec:
    return ModuleSpec(
        name=MODULE,
        record_types=RECORD_TYPES,
        projectors=projectors,
        # an assignment is hidden with its traveler (hop one) and so with the traveler's scope item
        # (hop two). One with no traveler (plain work lines) is its own subject at the lowest class
        # (P2-RT1 S4, ADR-0040 d27).
        subjects=(SubjectLink("assign.Assignment", "cur_assign_assignment", "id", "traveler_id"),),
        # an assignment allows no generic command (its fields and state change only through the
        # module's commands)
        proposable=PROPOSABLE,
        command_words={c.model.__name__: c.access for c in ASSIGN_COMMANDS},
        commands="tl_mod_assign.module:ASSIGN_COMMANDS",
        read_routers=("tl_mod_assign.routes:router",),
        # the crew's register, pages, verbs and forms come from the declaration; a crew names no
        # subject (open), so it adds no subject link, and it takes no generic command
        kit=KIT,
        actions={CREW: actions_hook(KIT, "Crew")},
        offline_drafts={},
        tools=("tl_mod_assign.tools:register_assign_tools",),
        cli_groups=("tl_mod_assign.cli:assign_app",),
    )
