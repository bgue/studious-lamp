"""The fake SMS adapter: an in-process phone channel that answers from its script (ADR-0035 d12).

It speaks the SMS shape only: direct messages, no threads, no buttons, no edit, 160 GSM or 70
Unicode characters a segment, one photo, no bot flag and no reserved words of its own. Its requests
are JSON bodies it parses itself; it never opens a socket (ADR-0035 d13).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal

from tl_core.channels import (
    Address,
    ChannelCapabilities,
    ChannelRequest,
    DeliveryStatus,
    InboundAttachment,
    InboundMessage,
    OutboundMessage,
    RateLimit,
    SendFailed,
    SendReceipt,
)
from tl_core.channels.types import DeliveryState, InboundInteraction

from tl_testkit.channels.scripted import ScriptedBase

ADAPTER_NAME = "fake-sms"
INBOUND_PATH = "/fake-sms/inbound"
STATUS_PATH = "/fake-sms/status"
GSM_SEGMENT_CHARS = 160
UNICODE_SEGMENT_CHARS = 70

CAPABILITIES = ChannelCapabilities(
    address_kind="phone_e164",
    rooms=("direct",),
    threads=False,
    actions=(),
    edit=False,
    max_body_chars=1600,
    segment_chars=GSM_SEGMENT_CHARS,
    unicode_segment_chars=UNICODE_SEGMENT_CHARS,
    rate_limit=RateLimit(per="number", max_per_second=1),
    max_attachments=1,
    media_kinds=("image",),
    max_attachment_bytes=5_000_000,
    fetch_hosts=("media.fake-sms.invalid",),
    read_receipts=False,
    reports_bot_flag=False,
    reserved_optout_words=(),
)


def _segments(body: str) -> int:
    """Segments of a body: 160 a segment when all ASCII, 70 when any character is not."""
    size = GSM_SEGMENT_CHARS if body.isascii() else UNICODE_SEGMENT_CHARS
    return -(-len(body) // size)


def _kind_of(media_type: str) -> Literal["image", "file"]:
    return "image" if media_type.startswith("image/") else "file"


class FakeSms(ScriptedBase):
    """A scripted SMS adapter. It has no edit method: ``capabilities.edit`` is false."""

    name = ADAPTER_NAME
    capabilities = CAPABILITIES

    def __init__(self, *, clock: Callable[[], datetime] | None = None) -> None:
        super().__init__(adapter_name=ADAPTER_NAME, clock=clock)
        self._inbound_count = 0

    def reset(self) -> None:
        """Clear what the base clears, and restart the inbound id counter."""
        super().reset()
        self._inbound_count = 0

    def send(self, message: OutboundMessage) -> SendReceipt:
        """Accept an SMS to a phone number, or raise SendFailed with the reason."""
        self.check_send(message)
        if message.room_id is not None:
            raise SendFailed("direct_only")
        if message.actions:
            raise SendFailed("actions_unsupported")
        if len(message.body) > CAPABILITIES.max_body_chars:
            raise SendFailed("body_too_long")
        if message.to is None or message.to.kind != "phone_e164":
            raise SendFailed("wrong_address_kind")
        return self.record(message, _segments(message.body))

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
    ) -> ChannelRequest:
        """An inbound SMS request. A given provider id is repeated as is (a redelivery)."""
        if room_id is not None:
            raise ValueError("SMS has no rooms")
        if thread_id is not None:
            raise ValueError("SMS has no threads")
        if sender_is_bot:
            raise ValueError("SMS has no bot flag")
        if sender.kind != "phone_e164":
            raise ValueError("an SMS sender is a phone number")
        if provider_message_id is None:
            self._inbound_count += 1
            provider_message_id = f"in-{self._inbound_count:06d}"
        body: dict[str, Any] = {
            "at": self.now().isoformat(),
            "from": sender.value,
            "id": provider_message_id,
            "media": [
                {"media_type": item.media_type, "ref": item.ref, "size_bytes": item.size_bytes}
                for item in attachments
            ],
            "text": text,
        }
        return _request(INBOUND_PATH, body)

    def request_for_status(
        self, provider_message_id: str, state: DeliveryState, *, error_code: str | None = None
    ) -> ChannelRequest:
        """A delivery report request for a message this double sent or will be asked about."""
        body: dict[str, Any] = {
            "at": self.now().isoformat(),
            "error": error_code,
            "id": provider_message_id,
            "state": state,
        }
        return _request(STATUS_PATH, body)

    def parse_inbound(self, request: ChannelRequest) -> InboundMessage | InboundInteraction | None:
        """The SMS in ``request``, or ``None`` for another path or a body that does not fit."""
        if request.path != INBOUND_PATH:
            return None
        body = _json_object(request.body)
        if body is None:
            return None
        try:
            attachments = tuple(
                InboundAttachment(
                    kind=_kind_of(item["media_type"]),
                    ref=item["ref"],
                    size_bytes=item["size_bytes"],
                    media_type=item["media_type"],
                )
                for item in body.get("media", [])
            )
            return InboundMessage(
                adapter=ADAPTER_NAME,
                provider_message_id=body["id"],
                sender=Address(kind="phone_e164", value=body["from"]),
                text=body["text"],
                received_at=datetime.fromisoformat(body["at"]),
                attachments=attachments,
            )
        except (ValueError, TypeError, KeyError, AttributeError):
            return None

    def parse_status(self, request: ChannelRequest) -> DeliveryStatus | None:
        """The delivery report in ``request``, or ``None`` for another path or a bad body."""
        if request.path != STATUS_PATH:
            return None
        body = _json_object(request.body)
        if body is None:
            return None
        try:
            return DeliveryStatus(
                adapter=ADAPTER_NAME,
                provider_message_id=body["id"],
                state=body["state"],
                at=datetime.fromisoformat(body["at"]),
                error_code=body.get("error"),
            )
        except (ValueError, TypeError, KeyError, AttributeError):
            return None


def _request(path: str, body: dict[str, Any]) -> ChannelRequest:
    payload = json.dumps(body, sort_keys=True).encode()
    return ChannelRequest(method="POST", path=path, headers=(), body=payload)


def _json_object(raw: bytes) -> dict[str, Any] | None:
    try:
        value = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


_PROVIDER: FakeSms | None = None


def provider() -> FakeSms:
    """The one process-wide instance, created on the first call; the registry and demos share it."""
    global _PROVIDER
    if _PROVIDER is None:
        _PROVIDER = FakeSms()
    return _PROVIDER
