"""Relay option B (ADR-0038 B): a person's thread message sent as text to readers who opted in.

``plan`` picks the candidates and refuses what may never relay, ``text`` makes the one line, and
``send`` judges each recipient again at send time and sends within the caps. The channel module's
command ``RelayThreadMessage`` is the only caller; no tool of an agent reaches it.
"""

from tl_core.channels.relay.plan import (
    Candidate,
    RelayRefused,
    Source,
    candidates,
    person_of,
    source_of,
)
from tl_core.channels.relay.send import RelayOutcome, RelayRequest, line_of, relay
from tl_core.channels.relay.text import RELAY_TEMPLATE, TextTooLong, relay_text

__all__ = [
    "RELAY_TEMPLATE",
    "Candidate",
    "RelayOutcome",
    "RelayRefused",
    "RelayRequest",
    "Source",
    "TextTooLong",
    "candidates",
    "line_of",
    "person_of",
    "relay",
    "relay_text",
    "source_of",
]
