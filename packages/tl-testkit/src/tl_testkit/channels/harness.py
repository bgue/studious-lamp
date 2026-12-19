"""The shape every fake channel adapter shares: the outbox entry and the scripted protocols.

No network, no wall clock: a fake answers from its script and injected clock (ADR-0035 d13, D14).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from tl_core.channels import (
    Address,
    ChannelAdapter,
    ChannelRequest,
    InboundAttachment,
    OutboundMessage,
    SendReceipt,
)
from tl_core.channels.types import DeliveryState


@dataclass
class OutboxEntry:
    """One accepted send: what was sent, what the fake answered, and the edits made since."""

    message: OutboundMessage
    receipt: SendReceipt
    edits: list[OutboundMessage] = field(default_factory=list)


class ScriptedAdapter(ChannelAdapter, Protocol):
    """A fake adapter: a send outbox, request builders for the tests, and scripted failures."""

    outbox: list[OutboxEntry]

    def reset(self) -> None: ...

    def request_for_message(
        self,
        sender: Address,
        text: str,
        *,
        provider_message_id: str | None = None,
        room_id: str | None = None,
        thread_id: str | None = None,
        sender_is_bot: bool = False,
        attachments: tuple[InboundAttachment, ...] = (),
    ) -> ChannelRequest: ...

    def request_for_status(
        self, provider_message_id: str, state: DeliveryState, *, error_code: str | None = None
    ) -> ChannelRequest: ...

    def fail_next(self, reason: str, count: int = 1) -> None: ...

    def rate_limit(self, retry_after_s: int, count: int = 1) -> None: ...

    def block(self, address: Address) -> None: ...

    def unblock(self, address: Address) -> None: ...


class ScriptedChat(ScriptedAdapter, Protocol):
    """A scripted adapter for a chat platform: button presses, reactions and departures too."""

    def request_for_press(
        self,
        sender: Address,
        message_ref: str,
        action_id: str,
        *,
        provider_message_id: str | None = None,
    ) -> ChannelRequest: ...

    def request_for_reaction(
        self,
        sender: Address,
        message_ref: str,
        emoji_id: str,
        *,
        provider_message_id: str | None = None,
    ) -> ChannelRequest: ...

    def request_for_leave(
        self, sender: Address, room_id: str, *, provider_message_id: str | None = None
    ) -> ChannelRequest: ...
