"""What the assign module gives the platform (``tl_core.modules``; ADR-0010).

The entry point ``throughline.modules`` / ``assign`` in this package's ``pyproject.toml`` names
``spec``. The platform calls it once per process. ``Assignment`` is offline class ``none``: every
act is online only, so there are no offline drafts. No command exists in this piece:
``ASSIGN_COMMANDS`` is empty and S3 fills it.
"""

from __future__ import annotations

from typing import Any

from tl_core.modules import ModuleSpec
from tl_core.projection.types import Projector

from tl_mod_assign import MODULE
from tl_mod_assign.names import RECORD_TYPES
from tl_mod_assign.projectors import AssignmentProjector

#: The module's commands (S3 fills it); each row is a command, its handler and its fine word.
ASSIGN_COMMANDS: tuple[Any, ...] = ()


def projectors() -> list[Projector]:
    """Fresh projectors in the order they are registered."""
    return [AssignmentProjector()]


def spec() -> ModuleSpec:
    return ModuleSpec(
        name=MODULE,
        record_types=RECORD_TYPES,
        projectors=projectors,
        # no commands yet, so no generic command is allowed on an assignment and none is proposable
        proposable=(),
        command_words={c.model.__name__: c.access for c in ASSIGN_COMMANDS},
        offline_drafts={},
    )
