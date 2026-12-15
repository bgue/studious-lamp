"""What the route module gives the platform (``tl_core.modules``; ADR-0010).

The entry point ``throughline.modules`` / ``route`` in this package's ``pyproject.toml`` names
``spec``. The platform calls it once per process. ``Traveler`` is ``draft_only``, with no offline
drafts yet. No command exists in this piece: ``ROUTE_COMMANDS`` is empty and S3 fills it.
"""

from __future__ import annotations

from typing import Any

from tl_core.modules import ModuleSpec
from tl_core.projection.types import Projector

from tl_mod_route import MODULE
from tl_mod_route.names import RECORD_TYPES
from tl_mod_route.projectors import TravelerProjector

#: The module's commands (S3 fills it); each row is a command, its handler and its fine word.
ROUTE_COMMANDS: tuple[Any, ...] = ()


def projectors() -> list[Projector]:
    """Fresh projectors in the order they are registered."""
    return [TravelerProjector()]


def spec() -> ModuleSpec:
    return ModuleSpec(
        name=MODULE,
        record_types=RECORD_TYPES,
        projectors=projectors,
        # no commands yet, so no generic command is allowed on a traveler and none is proposable
        proposable=(),
        command_words={c.model.__name__: c.access for c in ROUTE_COMMANDS},
        offline_drafts={},
    )
