"""The platform-shaped dialects of the fake chat adapter (P2-FIELD-T04a; P2-FIELD-T04b fills them).

A request to ``/fake-chat/<name>`` is parsed by ``DIALECTS[name]`` with its JSON body and the
adapter's clock. The Discord- and Revolt-shaped payloads under ``fixtures/`` are written from
public knowledge and are unverified (ADR-0039); a captured payload replaces each one when a real
adapter is built. Each parser answers ``None`` for an unknown event or a payload it cannot map,
and never raises (the same errors ``FakeChat`` catches around a hook).
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from tl_core.channels import Address, InboundAttachment, InboundInteraction, InboundMessage

Parser = Callable[[dict[str, Any], datetime], InboundMessage | InboundInteraction | None]
Parsed = InboundMessage | InboundInteraction | None

FIXTURE_KINDS = ("message", "press", "reaction", "attachment", "leave", "rate_limit")
_FIXTURES = Path(__file__).resolve().parent / "fixtures"
_MIN_RETRY_S = 1
_MAX_RETRY_S = 3600


def fixture_path(dialect: str, kind: str) -> Path:
    """The file of one fixture: ``fixtures/<dialect>/<kind>.json``."""
    return _FIXTURES / dialect / f"{kind}.json"


def load_fixture(dialect: str, kind: str) -> dict[str, Any]:
    """The payload dict of one fixture, as a platform would send it."""
    data: object = json.loads(fixture_path(dialect, kind).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("a fixture is a JSON object")
    return data


def _flag(value: object) -> bool:
    if not isinstance(value, bool):
        raise TypeError("a flag is true or false")
    return value


def _address(user: str) -> Address:
    return Address(kind="chat_user_id", value=user)


def _react(
    adapter: str, *, user: str, acted: str, emoji: str, kind: str, bot: bool, at: datetime
) -> InboundInteraction:
    """A reaction (or a restricted reaction, a button) on ``acted``; the emoji is the action."""
    return InboundInteraction(
        adapter=adapter,
        provider_message_id=f"r-{acted}-{user}-{emoji}",
        sender=_address(user),
        action_id=emoji,
        message_ref=acted,
        kind=kind,  # type: ignore[arg-type]
        received_at=at,
        sender_is_bot=bot,
    )


def _leave(adapter: str, *, room: str, user: str, bot: bool, at: datetime) -> InboundInteraction:
    return InboundInteraction(
        adapter=adapter,
        provider_message_id=f"left-{room}-{user}",
        sender=_address(user),
        kind="left",
        received_at=at,
        room_kind="room",
        room_id=room,
        sender_is_bot=bot,
    )


def _discord_attachment(item: dict[str, Any]) -> InboundAttachment:
    media: str = item["content_type"]
    return InboundAttachment(
        kind="image" if media.startswith("image/") else "file",
        ref=item["url"],
        size_bytes=item["size"],
        media_type=media,
    )


def _discord(payload: dict[str, Any], at: datetime) -> Parsed:
    event = payload["t"]
    data: dict[str, Any] = payload["d"]
    if event == "MESSAGE_CREATE":
        author: dict[str, Any] = data["author"]
        guild = data.get("guild_id")
        return InboundMessage(
            adapter="discord",
            provider_message_id=data["id"],
            sender=_address(author["id"]),
            text=data["content"],
            received_at=at,
            room_kind="direct" if guild is None else "room",
            room_id=None if guild is None else data["channel_id"],
            sender_is_bot=_flag(author.get("bot", False)),
            attachments=tuple(_discord_attachment(item) for item in data.get("attachments", [])),
        )
    if event == "INTERACTION_CREATE":
        return InboundInteraction(
            adapter="discord",
            provider_message_id=data["id"],
            sender=_address(data["user"]["id"]),
            action_id=data["data"]["custom_id"],
            message_ref=data["message"]["id"],
            kind="button",
            received_at=at,
            sender_is_bot=_flag(data["user"].get("bot", False)),
        )
    if event == "MESSAGE_REACTION_ADD":
        member_user: dict[str, Any] = data.get("member", {}).get("user", {})
        return _react(
            "discord",
            user=data["user_id"],
            acted=data["message_id"],
            emoji=data["emoji"]["id"],
            kind="reaction",
            bot=_flag(member_user.get("bot", False)),
            at=at,
        )
    if event == "GUILD_MEMBER_REMOVE":
        return _leave(
            "discord",
            room=data["guild_id"],
            user=data["user"]["id"],
            bot=_flag(data["user"].get("bot", False)),
            at=at,
        )
    return None


def _revolt_attachment(item: dict[str, Any]) -> InboundAttachment:
    return InboundAttachment(
        kind="image" if item["metadata"]["type"] == "Image" else "file",
        ref=f"https://files.fake-chat.invalid/attachments/{item['_id']}",
        size_bytes=item["size"],
        media_type=item["content_type"],
    )


def _revolt(payload: dict[str, Any], at: datetime) -> Parsed:
    event = payload["type"]
    if event == "Message":
        user: dict[str, Any] = payload["user"]
        room = payload.get("_channel_type") == "TextChannel"
        return InboundMessage(
            adapter="revolt",
            provider_message_id=payload["_id"],
            sender=_address(payload["author"]),
            text=payload["content"],
            received_at=at,
            room_kind="room" if room else "direct",
            room_id=payload["channel"] if room else None,
            sender_is_bot=isinstance(user.get("bot"), dict),
            attachments=tuple(_revolt_attachment(item) for item in payload.get("attachments", [])),
        )
    if event == "MessageReact":
        restricted = _flag(payload["_restricted"])
        return _react(
            "revolt",
            user=payload["user_id"],
            acted=payload["id"],
            emoji=payload["emoji_id"],
            kind="button" if restricted else "reaction",
            bot=_flag(payload.get("_bot", False)),
            at=at,
        )
    if event == "ServerMemberLeave":
        return _leave(
            "revolt",
            room=payload["id"],
            user=payload["user"],
            bot=_flag(payload.get("_bot", False)),
            at=at,
        )
    return None


def parse_discord(payload: dict[str, Any], received_at: datetime) -> Parsed:
    """A Discord gateway event (message, interaction, reaction, member removal), or ``None``."""
    try:
        return _discord(payload, received_at)
    except (ValueError, RecursionError, KeyError, TypeError, AttributeError):
        return None


def parse_revolt(payload: dict[str, Any], received_at: datetime) -> Parsed:
    """A Revolt event (message, reaction, server member leave), or ``None``."""
    try:
        return _revolt(payload, received_at)
    except (ValueError, RecursionError, KeyError, TypeError, AttributeError):
        return None


def rate_limit_seconds(dialect: str, payload: dict[str, Any]) -> int:
    """The wait in whole seconds (rounded up, 1 to 3600) of a platform's rate-limit reply.

    Discord gives ``retry_after`` in seconds; Revolt gives it in milliseconds. A reply with no
    usable number, or an unknown dialect, is refused with ``ValueError``.
    """
    if dialect not in ("discord", "revolt"):
        raise ValueError("unknown dialect")
    raw: object = payload.get("retry_after")
    if isinstance(raw, bool) or not isinstance(raw, int | float):
        raise ValueError("retry_after is a number")
    try:
        value = float(raw)  # a huge int overflows here
    except OverflowError as exc:
        raise ValueError("retry_after is too large") from exc
    if not math.isfinite(value):
        raise ValueError("retry_after is a finite number")
    seconds = value / 1000 if dialect == "revolt" else value
    return min(max(math.ceil(seconds), _MIN_RETRY_S), _MAX_RETRY_S)


#: Dialect name to parser; ``FakeChat`` reads it for ``/fake-chat/<name>``.
DIALECTS: dict[str, Parser] = {"discord": parse_discord, "revolt": parse_revolt}
