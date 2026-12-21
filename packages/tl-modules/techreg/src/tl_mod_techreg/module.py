"""What the register module gives the platform (``tl_core.modules``; ADR-0010, ADR-0043).

The entry point ``throughline.modules`` / ``techreg`` in this package's ``pyproject.toml`` names
``spec``. An item is its own confidentiality source (``CONFIDENTIAL``: ``cur_techreg_item.class``, NULL
means internal), so the module adds no ``SUBJECT_LINKS`` row. ``techreg.Item`` is online only (offline
class ``none``). The ``commands`` hook names ``TECHREG_COMMANDS``: ``CreateItem`` only, not proposable and
``delegation: excluded:reserved`` (the first slice is closed to agents). The only generic command an item
takes is ``SetPsetValues`` (the values of its property sets); no pack guards it before S2.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from tl_core.modules import ConfidentialSource, ModuleSpec
from tl_core.projection.types import Projector
from tl_core.services.commands import Command

from tl_mod_techreg import MODULE
from tl_mod_techreg.commands import CreateItem
from tl_mod_techreg.handlers.create import handle_create_item
from tl_mod_techreg.names import ITEM, ITEM_CREATE, ITEM_TABLE, RECORD_TYPES
from tl_mod_techreg.projectors import ItemProjector

#: Mark (delegation, ADR-0029 decision 7): no agent path exists in the first slice.
EXCLUDED_RESERVED = "excluded:reserved"


@dataclass(frozen=True)
class TechregCommand:
    """A command row: the model, its handler, its fine access word and its marks."""

    model: type[Command]
    handler: Any  # Callable[[UnitOfWork, Any], CommandResult]
    access: str
    meta: dict[str, str] = field(default_factory=dict[str, str])


TECHREG_COMMANDS: tuple[TechregCommand, ...] = (
    TechregCommand(CreateItem, handle_create_item, ITEM_CREATE, {"delegation": EXCLUDED_RESERVED}),
)

#: An item is hidden by its own class: ``restricted`` is read with clearance, NULL is internal.
CONFIDENTIAL = (
    ConfidentialSource(
        record_types=RECORD_TYPES,
        table=ITEM_TABLE,
        id_column="id",
        class_column="class",
        null_class="internal",
    ),
)


def projectors() -> list[Projector]:
    """Fresh projectors in the order they are registered."""
    return [ItemProjector()]


def spec() -> ModuleSpec:
    return ModuleSpec(
        name=MODULE,
        record_types=RECORD_TYPES,
        projectors=projectors,
        # a pack's psets are written with the item's values; no other generic command, and nothing
        # is proposable
        generic_commands={ITEM: frozenset({"SetPsetValues"})},
        proposable=(),
        command_words={c.model.__name__: c.access for c in TECHREG_COMMANDS},
        commands="tl_mod_techreg.module:TECHREG_COMMANDS",
        confidential=CONFIDENTIAL,
        offline_drafts={},
    )
