"""What the channel module gives the platform (``tl_core.modules``; ADR-0010).

The entry point ``throughline.modules`` / ``channel`` in this package's ``pyproject.toml`` names
``spec``. The platform calls it once per process. ``Binding`` is a record type of offline class
``none`` with no generic command. The nine commands (six of S2b, three relay commands of S5) are
self-service: each is the actor's own, none is proposable, and each carries
``delegation: excluded:reserved`` (no agent acts for a person on their own address; no delegation
policy may name them).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from tl_core.modules import ModuleSpec
from tl_core.projection.types import Projector
from tl_core.services.commands import Command

from tl_mod_channel import MODULE
from tl_mod_channel.commands import (
    ConfirmBinding,
    EndBinding,
    OptIn,
    OptInRelay,
    OptOut,
    OptOutRelay,
    RelayThreadMessage,
    SetNoticesOnly,
    StartBinding,
)
from tl_mod_channel.handlers.confirm import handle_confirm_binding
from tl_mod_channel.handlers.consent import (
    handle_end_binding,
    handle_opt_in,
    handle_opt_out,
    handle_set_notices_only,
)
from tl_mod_channel.handlers.relay import (
    handle_opt_in_relay,
    handle_opt_out_relay,
    handle_relay_thread_message,
)
from tl_mod_channel.handlers.start import handle_start_binding
from tl_mod_channel.names import BIND, RECORD_TYPES, RELAY_OPTIN, RELAY_SEND
from tl_mod_channel.projectors import BindingProjector

EXCLUDED_RESERVED = "excluded:reserved"


@dataclass(frozen=True)
class ChannelCommand:
    """A command row: the model, its handler, its fine access word and its marks."""

    model: type[Command]
    handler: Any  # Callable[[UnitOfWork, Any], CommandResult]
    access: str
    meta: dict[str, str] = field(default_factory=dict[str, str])


#: The module's commands. The six binding commands sit under ``channel.bind``; ending another
#: account's binding also needs ``channel.end``, which the handler asks for. The three relay
#: commands (S5) sit under ``channel.relay.send`` and ``channel.relay.optin``.
CHANNEL_COMMANDS: tuple[ChannelCommand, ...] = (
    ChannelCommand(StartBinding, handle_start_binding, BIND, {"delegation": EXCLUDED_RESERVED}),
    ChannelCommand(ConfirmBinding, handle_confirm_binding, BIND, {"delegation": EXCLUDED_RESERVED}),
    ChannelCommand(OptOut, handle_opt_out, BIND, {"delegation": EXCLUDED_RESERVED}),
    ChannelCommand(OptIn, handle_opt_in, BIND, {"delegation": EXCLUDED_RESERVED}),
    ChannelCommand(EndBinding, handle_end_binding, BIND, {"delegation": EXCLUDED_RESERVED}),
    ChannelCommand(
        SetNoticesOnly, handle_set_notices_only, BIND, {"delegation": EXCLUDED_RESERVED}
    ),
    ChannelCommand(
        RelayThreadMessage,
        handle_relay_thread_message,
        RELAY_SEND,
        {"delegation": EXCLUDED_RESERVED},
    ),
    ChannelCommand(OptInRelay, handle_opt_in_relay, RELAY_OPTIN, {"delegation": EXCLUDED_RESERVED}),
    ChannelCommand(
        OptOutRelay, handle_opt_out_relay, RELAY_OPTIN, {"delegation": EXCLUDED_RESERVED}
    ),
)


def projectors() -> list[Projector]:
    """Fresh projectors in the order they are registered."""
    return [BindingProjector()]


def spec() -> ModuleSpec:
    return ModuleSpec(
        name=MODULE,
        record_types=RECORD_TYPES,
        projectors=projectors,
        # no generic command is allowed on a binding and none of the nine commands is proposable
        proposable=(),
        command_words={c.model.__name__: c.access for c in CHANNEL_COMMANDS},
        commands="tl_mod_channel.module:CHANNEL_COMMANDS",
        cli_groups=("tl_mod_channel.cli:channel_app",),
        offline_drafts={},
    )
