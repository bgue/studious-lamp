"""What the channel module gives the platform (``tl_core.modules``; ADR-0010).

The entry point ``throughline.modules`` / ``channel`` in this package's ``pyproject.toml`` names
``spec``. The platform calls it once per process. S2a declares the registry rows of the whole
increment and no command: ``CHANNEL_COMMANDS`` is empty and S2b fills it. ``Binding`` is a record
type of offline class ``none`` with no generic command and nothing proposable.
"""

from __future__ import annotations

from typing import Any

from tl_core.modules import ModuleSpec
from tl_core.projection.types import Projector

from tl_mod_channel import MODULE
from tl_mod_channel.names import RECORD_TYPES
from tl_mod_channel.projectors import BindingProjector

#: The module's commands (S2b fills it); each row is a command, its handler and its fine word.
CHANNEL_COMMANDS: tuple[Any, ...] = ()


def projectors() -> list[Projector]:
    """Fresh projectors in the order they are registered."""
    return [BindingProjector()]


def spec() -> ModuleSpec:
    return ModuleSpec(
        name=MODULE,
        record_types=RECORD_TYPES,
        projectors=projectors,
        # no commands yet: no generic command is allowed on a binding and none is proposable
        proposable=(),
        command_words={c.model.__name__: c.access for c in CHANNEL_COMMANDS},
        commands="tl_mod_channel.module:CHANNEL_COMMANDS",
        offline_drafts={},
    )
