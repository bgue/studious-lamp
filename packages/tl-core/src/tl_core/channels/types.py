"""The channel contract: one frozen shape for an SMS and a chat adapter (ADR-0035, ADR-0037 d2).

Frozen once merged: change only by orchestrator decision.

An adapter turns a platform's messages into the bounded types below and back. Every type is
closed (``extra="forbid"``), immutable and bounded; none carries a provider field, a secret, or a
name or id that a platform merely shows (a phone number or a chat user id is an opaque address plus
its kind). Adapters are plugins found through the entry-point group CHANNEL_ENTRY_POINT
(``registry.py``); this module opens no network, reads no setting and imports no web, CLI, MCP or
module code.

The dedupe id of a provider message is ``<adapter>:<provider message id>`` (:func:`replay_id`). A
send that the platform answers with "slow down" raises :class:`RateLimited`; a person who blocked
the bot or closed direct messages raises :class:`Blocked`; anything else is :class:`SendFailed`.
These three are the whole closed error set of a send.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal, Protocol, TypeGuard, cast, runtime_checkable

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

CHANNEL_ENTRY_POINT = "throughline.channels"

MAX_ADAPTERS = 8
MAX_BODY_CHARS = 2000
MAX_INBOUND_CHARS = 4000
MAX_ACTIONS = 3
MAX_ACTION_LABEL_CHARS = 20
MAX_ID_CHARS = 128
MAX_ADDRESS_CHARS = 64
MAX_ATTACHMENTS = 4
MAX_REF_CHARS = 512
MAX_RESERVED_WORDS = 16
MAX_FETCH_HOSTS = 8
MAX_REQUEST_BYTES = 65536
MAX_RETRY_AFTER_S = 3600

#: An adapter name, and the name of its entry point.
ADAPTER_NAME_PATTERN = r"^[a-z][a-z0-9-]{1,31}$"
PHONE_E164_PATTERN = r"^\+[1-9][0-9]{7,14}$"
CHAT_ID_PATTERN = r"^[A-Za-z0-9:_-]{1,64}$"

#: Headers a request may carry (name and value pairs), and the length of each name and value.
MAX_REQUEST_HEADERS = 32
MAX_HEADER_NAME_CHARS = 128
MAX_HEADER_VALUE_CHARS = 4096
#: The reason of a :class:`SendFailed` is a code of this shape (the ``ErrorCode`` pattern).
MAX_REASON_CHARS = 64
REASON_PATTERN = r"^[A-Za-z0-9._:-]{1,64}$"

AddressKind = Literal["phone_e164", "chat_user_id"]
RoomKind = Literal["direct", "room"]
InteractionKind = Literal["button", "reaction", "left"]
DeliveryState = Literal["queued", "sent", "delivered", "failed"]
MediaKind = Literal["image", "file"]
ActionKind = Literal["buttons", "reactions"]
LimitScope = Literal["number", "route"]

#: Printable ASCII with no space: what an opaque id, a ref or a message id may hold.
OpaqueId = Annotated[
    str, StringConstraints(min_length=1, max_length=MAX_ID_CHARS, pattern=r"^[\x21-\x7e]+$")
]
AdapterName = Annotated[str, StringConstraints(pattern=ADAPTER_NAME_PATTERN)]
Ref = Annotated[
    str, StringConstraints(min_length=1, max_length=MAX_REF_CHARS, pattern=r"^[\x21-\x7e]+$")
]
MediaType = Annotated[
    str, StringConstraints(max_length=100, pattern=r"^[a-z0-9][a-z0-9.+-]*/[a-z0-9][a-z0-9.+-]*$")
]
Host = Annotated[
    str, StringConstraints(max_length=253, pattern=r"^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$")
]
ErrorCode = Annotated[str, StringConstraints(pattern=REASON_PATTERN)]
ReservedWord = Annotated[str, StringConstraints(min_length=1, max_length=32, pattern=r"^\S+$")]

_PHONE = re.compile(PHONE_E164_PATTERN)
_CHAT = re.compile(CHAT_ID_PATTERN)
_REASON = re.compile(REASON_PATTERN)

_FROZEN = ConfigDict(extra="forbid", frozen=True)


def _room_matches_kind(room_kind: str, room_id: str | None) -> None:
    """``room_id`` is present exactly when ``room_kind`` is ``room``."""
    if (room_kind == "room") != (room_id is not None):
        raise ValueError("room_id is required when room_kind is room, and refused otherwise")


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("a time must be timezone aware")
    return value


class Address(BaseModel):
    """Where a person is reached: an opaque value and its kind. A chat id is not a phone number."""

    model_config = _FROZEN

    kind: AddressKind
    value: str = Field(min_length=1, max_length=MAX_ADDRESS_CHARS)
    #: The platform instance (a bot, a server) when one id space is not global.
    instance: str | None = Field(default=None, pattern=CHAT_ID_PATTERN)

    @model_validator(mode="after")
    def _value_fits_kind(self) -> Address:
        pattern = _PHONE if self.kind == "phone_e164" else _CHAT
        if pattern.fullmatch(self.value) is None:
            raise ValueError(f"value is not a valid {self.kind}")
        return self


class ChannelAction(BaseModel):
    """A labelled button with an opaque id the adapter hands back on a press."""

    model_config = _FROZEN

    id: OpaqueId
    label: str = Field(min_length=1, max_length=MAX_ACTION_LABEL_CHARS)

    @field_validator("label")
    @classmethod
    def _label_is_plain(cls, value: str) -> str:
        if any(unicodedata.category(c) == "Cc" for c in value):
            raise ValueError("a label holds no control character")
        return value


class OutboundMessage(BaseModel):
    """One message to send: to an address or into a room (exactly one), with optional buttons."""

    model_config = _FROZEN

    to: Address | None = None
    room_id: OpaqueId | None = None
    body: str = Field(min_length=1, max_length=MAX_BODY_CHARS)
    actions: tuple[ChannelAction, ...] = Field(default=(), max_length=MAX_ACTIONS)
    reply_to: OpaqueId | None = None
    thread: OpaqueId | None = None

    @field_validator("body")
    @classmethod
    def _body_is_plain(cls, value: str) -> str:
        if any(c != "\n" and unicodedata.category(c) == "Cc" for c in value):
            raise ValueError("a body holds no control character but newline")
        return value

    @model_validator(mode="after")
    def _one_destination(self) -> OutboundMessage:
        if (self.to is None) == (self.room_id is None):
            raise ValueError("exactly one of to and room_id is required")
        return self


class SendReceipt(BaseModel):
    """What an adapter answers for an accepted send."""

    model_config = _FROZEN

    adapter: AdapterName
    provider_message_id: OpaqueId
    #: Billable units (SMS segments; 1 for a chat message).
    units: int = Field(ge=1, le=100)
    at: datetime

    @field_validator("at")
    @classmethod
    def _at_is_aware(cls, value: datetime) -> datetime:
        return _aware(value)


class InboundAttachment(BaseModel):
    """A file or image that came with a message; fetched later, from a named host only."""

    model_config = _FROZEN

    kind: MediaKind
    ref: Ref
    size_bytes: int = Field(ge=0, le=2**30)
    media_type: MediaType


class InboundMessage(BaseModel):
    """A message a person sent."""

    model_config = _FROZEN

    adapter: AdapterName
    provider_message_id: OpaqueId
    sender: Address
    text: str = Field(max_length=MAX_INBOUND_CHARS)
    received_at: datetime
    room_kind: RoomKind = "direct"
    room_id: OpaqueId | None = None
    thread_id: OpaqueId | None = None
    sender_is_bot: bool = False
    attachments: tuple[InboundAttachment, ...] = Field(default=(), max_length=MAX_ATTACHMENTS)

    @field_validator("received_at")
    @classmethod
    def _received_is_aware(cls, value: datetime) -> datetime:
        return _aware(value)

    @model_validator(mode="after")
    def _room_fields_agree(self) -> InboundMessage:
        _room_matches_kind(self.room_kind, self.room_id)
        return self

    @property
    def address_kind(self) -> AddressKind:
        """The kind of the sender's address."""
        return self.sender.kind


class InboundInteraction(BaseModel):
    """A button press, a reaction, or a person leaving a room or server (kind ``left``).

    A ``left`` is reported only; core never reads it as an opt-out of a direct binding.
    """

    model_config = _FROZEN

    adapter: AdapterName
    provider_message_id: OpaqueId
    sender: Address
    action_id: OpaqueId | None = None
    message_ref: OpaqueId | None = None
    kind: InteractionKind
    received_at: datetime
    room_kind: RoomKind = "direct"
    room_id: OpaqueId | None = None
    sender_is_bot: bool = False

    @field_validator("received_at")
    @classmethod
    def _received_is_aware(cls, value: datetime) -> datetime:
        return _aware(value)

    @model_validator(mode="after")
    def _press_names_its_target(self) -> InboundInteraction:
        if self.kind != "left" and (self.action_id is None or self.message_ref is None):
            raise ValueError("a button or reaction needs action_id and message_ref")
        _room_matches_kind(self.room_kind, self.room_id)
        return self


class DeliveryStatus(BaseModel):
    """A platform's report on a message it was given."""

    model_config = _FROZEN

    adapter: AdapterName
    provider_message_id: OpaqueId
    state: DeliveryState
    at: datetime
    error_code: ErrorCode | None = None

    @field_validator("at")
    @classmethod
    def _at_is_aware(cls, value: datetime) -> datetime:
        return _aware(value)


class RateLimit(BaseModel):
    """How fast an adapter may send: per number (SMS) or per route (chat)."""

    model_config = _FROZEN

    per: LimitScope
    max_per_second: int = Field(ge=1, le=1000)


class ChannelCapabilities(BaseModel):
    """What an adapter can do; one record for text and chat alike (ADR-0035 d12)."""

    model_config = _FROZEN

    address_kind: AddressKind
    rooms: tuple[RoomKind, ...] = Field(min_length=1, max_length=2)
    threads: bool = False
    actions: tuple[ActionKind, ...] = Field(default=(), max_length=2)
    edit: bool = False
    max_body_chars: int = Field(ge=1, le=MAX_BODY_CHARS)
    segment_chars: int | None = Field(default=None, ge=1, le=MAX_BODY_CHARS)
    unicode_segment_chars: int | None = Field(default=None, ge=1, le=MAX_BODY_CHARS)
    rate_limit: RateLimit | None = None
    max_attachments: int = Field(default=0, ge=0, le=MAX_ATTACHMENTS)
    media_kinds: tuple[MediaKind, ...] = Field(default=(), max_length=2)
    max_attachment_bytes: int = Field(default=0, ge=0, le=2**30)
    fetch_hosts: tuple[Host, ...] = Field(default=(), max_length=MAX_FETCH_HOSTS)
    read_receipts: bool = False
    reports_bot_flag: bool = False
    reserved_optout_words: tuple[ReservedWord, ...] = Field(
        default=(), max_length=MAX_RESERVED_WORDS
    )

    @model_validator(mode="after")
    def _coherent(self) -> ChannelCapabilities:
        for size in (self.segment_chars, self.unicode_segment_chars):
            if size is not None and size > self.max_body_chars:
                raise ValueError("a segment cannot be longer than max_body_chars")
        if self.max_attachments > 0 and not self.media_kinds:
            raise ValueError("max_attachments above 0 needs at least one media kind")
        if len(set(self.rooms)) != len(self.rooms):
            raise ValueError("rooms holds no duplicate")
        return self


def _is_header(pair: object) -> bool:
    if not isinstance(pair, tuple):
        return False
    items = cast("tuple[object, ...]", pair)
    if len(items) != 2:
        return False
    name, value = items
    return (
        isinstance(name, str)
        and isinstance(value, str)
        and 1 <= len(name) <= MAX_HEADER_NAME_CHARS
        and len(value) <= MAX_HEADER_VALUE_CHARS
    )


def _is_headers(value: object) -> bool:
    return (
        isinstance(value, tuple)
        and len(cast("tuple[object, ...]", value)) <= MAX_REQUEST_HEADERS
        and all(_is_header(pair) for pair in cast("tuple[object, ...]", value))
    )


def _is_bytes(value: object) -> bool:
    return isinstance(value, bytes)


@dataclass(frozen=True)
class ChannelRequest:
    """One inbound HTTP-shaped request, as an adapter receives it; bounded, never a socket."""

    method: str
    path: str
    headers: tuple[tuple[str, str], ...]
    body: bytes

    def __post_init__(self) -> None:
        if not self.method or len(self.method) > 16:
            raise ValueError("method must be 1 to 16 characters")
        if not self.path or len(self.path) > MAX_REF_CHARS:
            raise ValueError(f"path must be 1 to {MAX_REF_CHARS} characters")
        if not _is_headers(self.headers):
            raise ValueError(
                f"headers are a tuple of at most {MAX_REQUEST_HEADERS} pairs of text, a name of "
                f"1 to {MAX_HEADER_NAME_CHARS} and a value of up to {MAX_HEADER_VALUE_CHARS} "
                "characters"
            )
        if not _is_bytes(self.body):
            raise ValueError("body must be bytes")
        if len(self.body) > MAX_REQUEST_BYTES:
            raise ValueError(f"body is over {MAX_REQUEST_BYTES} bytes")


class ChannelError(Exception):
    """Base of the closed error set of a send."""


def _is_reason(value: object) -> bool:
    return isinstance(value, str) and _REASON.fullmatch(value) is not None


class SendFailed(ChannelError):
    """The platform did not accept the message. ``reason`` is a short code, never provider text.

    A reason outside the ``ErrorCode`` shape (letters, digits and ``._:-``, 1 to 64) is refused
    with ``ValueError``, so free text from a provider cannot ride in an error.
    """

    def __init__(self, reason: str) -> None:
        if not _is_reason(reason):
            raise ValueError(f"reason must be a code of 1 to {MAX_REASON_CHARS} of A-Za-z0-9._:-")
        self.reason = reason
        super().__init__(f"send failed: {self.reason}")


def _is_seconds(value: object) -> bool:
    return (
        isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= MAX_RETRY_AFTER_S
    )


class RateLimited(ChannelError):
    """The platform said to slow down; try again after ``retry_after_s`` seconds."""

    def __init__(self, retry_after_s: int) -> None:
        if not _is_seconds(retry_after_s):
            raise ValueError(f"retry_after_s must be 1 to {MAX_RETRY_AFTER_S}")
        self.retry_after_s = retry_after_s
        super().__init__(f"rate limited: retry after {retry_after_s} s")


class Blocked(ChannelError):
    """The person blocked the bot or closed direct messages."""

    def __init__(self) -> None:
        super().__init__("the recipient blocked this channel")


@runtime_checkable
class ChannelAdapter(Protocol):
    """A plugin for one platform.

    ``send`` raises only :class:`ChannelError` subclasses. ``parse_inbound`` and ``parse_status``
    answer ``None`` for a request that is none of theirs; they never raise for a bad body and never
    open the network. ``edit`` exists exactly when ``capabilities.edit`` is true
    (:class:`EditableAdapter`).
    """

    name: str
    capabilities: ChannelCapabilities

    def send(self, message: OutboundMessage) -> SendReceipt:
        """Send ``message``; raises SendFailed, RateLimited or Blocked."""
        ...

    def parse_inbound(self, request: ChannelRequest) -> InboundMessage | InboundInteraction | None:
        """The message or press in ``request``, or ``None``."""
        ...

    def parse_status(self, request: ChannelRequest) -> DeliveryStatus | None:
        """The delivery report in ``request``, or ``None``."""
        ...


@runtime_checkable
class EditableAdapter(ChannelAdapter, Protocol):
    """An adapter whose ``capabilities.edit`` is true."""

    def edit(self, receipt: SendReceipt, message: OutboundMessage) -> SendReceipt:
        """Replace a message already sent."""
        ...


def supports_edit(adapter: ChannelAdapter) -> TypeGuard[EditableAdapter]:
    """True when ``adapter`` declares edit and has an ``edit`` method."""
    return adapter.capabilities.edit and callable(getattr(adapter, "edit", None))


def replay_id(adapter: str, provider_message_id: str) -> str:
    """The dedupe id of a provider message: ``<adapter>:<provider message id>``."""
    for part in (adapter, provider_message_id):
        if not part or len(part) > MAX_ID_CHARS:
            raise ValueError(f"each part of a replay id is 1 to {MAX_ID_CHARS} characters")
    return f"{adapter}:{provider_message_id}"
