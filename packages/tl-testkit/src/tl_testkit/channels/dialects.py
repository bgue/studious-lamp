"""The platform-shaped dialects of the fake chat adapter (P2-FIELD-T04a; T04b fills the registry).

A request to ``/fake-chat/<name>`` is parsed by ``DIALECTS[name]`` with its JSON body and the
adapter's clock. The registry is empty here; no dialect is registered by this module.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from tl_core.channels import InboundInteraction, InboundMessage

Parser = Callable[[dict[str, Any], datetime], InboundMessage | InboundInteraction | None]

#: Dialect name to parser. "discord" and "revolt" are added by P2-FIELD-T04b.
DIALECTS: dict[str, Parser] = {}
