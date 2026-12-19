"""The fake chat adapter: in-process, scripted, no network and no wall clock (P2-FIELD-T04a).

It keeps an outbox (the message store, with edits and the actions of each message), builds the
canonical JSON requests the tests feed back in, and parses them into the channel contract types.
Platform-shaped requests go to the dialect registry in ``dialects.py``.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from typing import Any

from tl_core.channels import (
    Address,
    ChannelCapabilities,
    ChannelRequest,
    DeliveryStatus,
    InboundAttachment,
    InboundInteraction,
    InboundMessage,
    OutboundMessage,
    RateLimit,
    SendFailed,
    SendReceipt,
)
from tl_core.channels.types import DeliveryState

from tl_testkit.channels import dialects as _dialects
from tl_testkit.channels.scripted import ScriptedBase

CAPABILITIES = ChannelCapabilities(
    address_kind="chat_user_id",
    rooms=("direct", "room"),
    threads=True,
    actions=("buttons", "reactions"),
    edit=True,
    max_body_chars=2000,
    rate_limit=RateLimit(per="route", max_per_second=5),
    max_attachments=4,
    media_kinds=("image", "file"),
    max_attachment_bytes=8_000_000,
    fetch_hosts=("files.fake-chat.invalid",),
    read_receipts=False,
    reports_bot_flag=True,
    reserved_optout_words=("LEAVE",),
)

_CANONICAL = "/fake-chat/canonical"
_STATUS = "/fake-chat/status"
_PREFIX = "/fake-chat/"


def _flag(value: object) -> bool:
    if not isinstance(value, bool):
        raise TypeError("a flag is true or false")
    return value


def _at(value: object) -> datetime:
    if not isinstance(value, str):
        raise TypeError("a time is text")
    return datetime.fromisoformat(value)


def _body(request: ChannelRequest) -> dict[str, Any] | None:
    try:
        data: object = json.loads(request.body.decode("utf-8"))
    except (ValueError, RecursionError):  # bad text, bad JSON, or nesting too deep to parse
        return None
    return data if isinstance(data, dict) else None


def _post(path: str, body: dict[str, Any]) -> ChannelRequest:
    return ChannelRequest(
        method="POST", path=path, headers=(), body=json.dumps(body, sort_keys=True).encode()
    )


def _media(attachment: InboundAttachment) -> dict[str, Any]:
    return {
        "kind": attachment.kind,
        "ref": attachment.ref,
        "size_bytes": attachment.size_bytes,
        "media_type": attachment.media_type,
    }


class FakeChat(ScriptedBase):
    """A scripted chat platform. ``send`` records into the outbox; ``parse_*`` reads requests."""

    name = "fake-chat"
    capabilities = CAPABILITIES

    def __init__(self, *, clock: Callable[[], datetime] | None = None) -> None:
        super().__init__(adapter_name="fake-chat", clock=clock)
        self._inbound = 0

    def reset(self) -> None:
        """Clear the base state and the in-message id counter."""
        super().reset()
        self._inbound = 0

    def send(self, message: OutboundMessage) -> SendReceipt:
        """Record an accepted send; a phone address is refused as the wrong kind."""
        self.check_send(message)
        if message.to is not None and message.to.kind != "chat_user_id":
            raise SendFailed("wrong_address_kind")
        return self.record(message, 1)

    def edit(self, receipt: SendReceipt, message: OutboundMessage) -> SendReceipt:
        """Append ``message`` to the edits of the outbox entry that ``receipt`` names."""
        self.check_send(message)
        entry = next(
            (
                e
                for e in self.outbox
                if e.receipt.provider_message_id == receipt.provider_message_id
            ),
            None,
        )
        if entry is None:
            raise SendFailed("unknown_message")
        entry.edits.append(message)
        return SendReceipt(
            adapter=self.adapter_name,
            provider_message_id=receipt.provider_message_id,
            units=1,
            at=self.now(),
        )

    def parse_inbound(self, request: ChannelRequest) -> InboundMessage | InboundInteraction | None:
        """A message, press, reaction or leave from a canonical or dialect request; else None."""
        if request.path == _CANONICAL:
            body = _body(request)
            if body is None:
                return None
            try:
                return _canonical(self.name, body)
            except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
                return None
        if request.path.startswith(_PREFIX):
            parser = _dialects.DIALECTS.get(request.path[len(_PREFIX) :])
            body = _body(request)
            if parser is None or body is None:
                return None
            try:
                return parser(body, self.now())
            except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
                return None
        return None

    def parse_status(self, request: ChannelRequest) -> DeliveryStatus | None:
        """The delivery report in a status request; else None."""
        if request.path != _STATUS:
            return None
        body = _body(request)
        if body is None:
            return None
        try:
            return DeliveryStatus(
                adapter=self.name,
                provider_message_id=body["id"],
                state=body["state"],
                at=_at(body["at"]),
                error_code=body.get("error"),
            )
        except (KeyError, TypeError, ValueError, AttributeError):
            return None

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
        """A canonical message request; without an id, the next ``in-<n>`` id."""
        body: dict[str, Any] = {
            "kind": "message",
            "id": self._provider_id(provider_message_id),
            "sender": sender.value,
            "bot": sender_is_bot,
            "at": self.now().isoformat(),
            "text": text,
            "attachments": [_media(a) for a in attachments],
        }
        if room_id is not None:
            body["room_id"] = room_id
        if thread_id is not None:
            body["thread_id"] = thread_id
        return _post(_CANONICAL, body)

    def request_for_status(
        self, provider_message_id: str, state: DeliveryState, *, error_code: str | None = None
    ) -> ChannelRequest:
        """A delivery status request for ``provider_message_id``."""
        body = {
            "at": self.now().isoformat(),
            "error": error_code,
            "id": provider_message_id,
            "state": state,
        }
        return _post(_STATUS, body)

    def request_for_press(
        self,
        sender: Address,
        message_ref: str,
        action_id: str,
        *,
        provider_message_id: str | None = None,
        bot: bool = False,
    ) -> ChannelRequest:
        """A button press on ``message_ref`` in a direct message."""
        return _post(
            _CANONICAL,
            {
                "kind": "press",
                "id": self._provider_id(provider_message_id),
                "sender": sender.value,
                "bot": bot,
                "at": self.now().isoformat(),
                "message_ref": message_ref,
                "action_id": action_id,
            },
        )

    def request_for_reaction(
        self,
        sender: Address,
        message_ref: str,
        emoji_id: str,
        *,
        provider_message_id: str | None = None,
        bot: bool = False,
    ) -> ChannelRequest:
        """A reaction on ``message_ref`` in a direct message."""
        return _post(
            _CANONICAL,
            {
                "kind": "reaction",
                "id": self._provider_id(provider_message_id),
                "sender": sender.value,
                "bot": bot,
                "at": self.now().isoformat(),
                "message_ref": message_ref,
                "emoji_id": emoji_id,
            },
        )

    def request_for_leave(
        self,
        sender: Address,
        room_id: str,
        *,
        provider_message_id: str | None = None,
        bot: bool = False,
    ) -> ChannelRequest:
        """A person leaving ``room_id``."""
        return _post(
            _CANONICAL,
            {
                "kind": "leave",
                "id": self._provider_id(provider_message_id),
                "sender": sender.value,
                "bot": bot,
                "at": self.now().isoformat(),
                "room_id": room_id,
            },
        )

    def _provider_id(self, provider_message_id: str | None) -> str:
        if provider_message_id is not None:
            return provider_message_id
        self._inbound += 1
        return f"in-{self._inbound}"


def _canonical(adapter: str, body: dict[str, Any]) -> InboundMessage | InboundInteraction | None:
    kind = body["kind"]
    sender = Address(kind="chat_user_id", value=body["sender"])
    bot = _flag(body.get("bot", False))
    at = _at(body["at"])
    provider_id = body["id"]
    if kind == "message":
        room_id = body.get("room_id")
        return InboundMessage(
            adapter=adapter,
            provider_message_id=provider_id,
            sender=sender,
            text=body["text"],
            received_at=at,
            room_kind="direct" if room_id is None else "room",
            room_id=room_id,
            thread_id=body.get("thread_id"),
            sender_is_bot=bot,
            attachments=tuple(InboundAttachment(**item) for item in body.get("attachments", [])),
        )
    if kind == "press":
        return InboundInteraction(
            adapter=adapter,
            provider_message_id=provider_id,
            sender=sender,
            action_id=body["action_id"],
            message_ref=body["message_ref"],
            kind="button",
            received_at=at,
            sender_is_bot=bot,
        )
    if kind == "reaction":
        return InboundInteraction(
            adapter=adapter,
            provider_message_id=provider_id,
            sender=sender,
            action_id=body["emoji_id"],
            message_ref=body["message_ref"],
            kind="reaction",
            received_at=at,
            sender_is_bot=bot,
        )
    if kind == "leave":
        return InboundInteraction(
            adapter=adapter,
            provider_message_id=provider_id,
            sender=sender,
            kind="left",
            received_at=at,
            room_kind="room",
            room_id=body["room_id"],
            sender_is_bot=bot,
        )
    raise ValueError("unknown kind")


_PROVIDER: FakeChat | None = None


def provider() -> FakeChat:
    """The one process-wide fake chat, created on the first call."""
    global _PROVIDER
    if _PROVIDER is None:
        _PROVIDER = FakeChat()
    return _PROVIDER
