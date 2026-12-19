"""The Discord- and Revolt-shaped fixtures and their dialect parsers (P2-FIELD-T04b).

Every cell of the fixture table is pinned here; the payloads are unverified stand-ins (ADR-0039).
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Any

import pytest
from tl_core.channels import (
    Address,
    ChannelRequest,
    InboundInteraction,
    InboundMessage,
    OutboundMessage,
    RateLimited,
)
from tl_testkit.channels.dialects import (
    DIALECTS,
    FIXTURE_KINDS,
    fixture_path,
    load_fixture,
    parse_discord,
    parse_revolt,
    rate_limit_seconds,
)
from tl_testkit.channels.fake_chat import FakeChat

CLOCK = datetime(2026, 3, 4, 5, 6, 7, tzinfo=UTC)
TEXT = "PI-311 handrail fixed"
FIXTURES_DIR = fixture_path("discord", "message").parents[1]


def _revolt(suffix: str) -> str:
    return "01HQ" + "0" * 20 + suffix


IDS: dict[str, dict[str, str]] = {
    "discord": {
        "user": "330000000000000001",
        "chan": "220000000000000001",
        "msg": "110000000000000001",
        "acted": "110000000000000009",
        "guild": "550000000000000001",
        "emoji": "440000000000000001",
        "att": "660000000000000001",
    },
    "revolt": {
        "user": _revolt("20"),
        "chan": _revolt("10"),
        "msg": _revolt("01"),
        "acted": _revolt("09"),
        "server": _revolt("60"),
        "emoji": _revolt("50"),
        "att": _revolt("70"),
    },
}


def fake() -> FakeChat:
    return FakeChat(clock=lambda: CLOCK)


def request(dialect: str, payload: dict[str, Any]) -> ChannelRequest:
    return ChannelRequest(
        method="POST",
        path=f"/fake-chat/{dialect}",
        headers=(),
        body=json.dumps(payload).encode(),
    )


def parse(dialect: str, kind: str, change: dict[str, Any] | None = None) -> Any:
    payload = load_fixture(dialect, kind)
    if change is not None:
        payload.update(change)
    return fake().parse_inbound(request(dialect, payload))


def message_of(dialect: str, payload: dict[str, Any]) -> InboundMessage:
    result = fake().parse_inbound(request(dialect, payload))
    assert isinstance(result, InboundMessage)
    return result


def interaction_of(dialect: str, payload: dict[str, Any]) -> InboundInteraction:
    result = fake().parse_inbound(request(dialect, payload))
    assert isinstance(result, InboundInteraction)
    return result


def sender(value: str) -> Address:
    return Address(kind="chat_user_id", value=value)


# The message row, both dialects.


@pytest.mark.parametrize("dialect", ["discord", "revolt"])
def test_message_row(dialect: str) -> None:
    ids = IDS[dialect]
    msg = parse(dialect, "message")
    assert isinstance(msg, InboundMessage)
    assert msg.adapter == dialect
    assert msg.provider_message_id == ids["msg"]
    assert msg.sender == sender(ids["user"])
    assert msg.text == TEXT
    assert msg.received_at == CLOCK
    assert msg.room_kind == "direct" and msg.room_id is None
    assert msg.sender_is_bot is False
    assert msg.attachments == ()


def test_discord_message_with_a_guild_is_a_room() -> None:
    payload = load_fixture("discord", "message")
    payload["d"]["guild_id"] = IDS["discord"]["guild"]
    msg = message_of("discord", payload)
    assert msg.room_kind == "room"
    assert msg.room_id == IDS["discord"]["chan"]


def test_revolt_text_channel_is_a_room() -> None:
    msg = parse("revolt", "message", {"_channel_type": "TextChannel"})
    assert msg.room_kind == "room"
    assert msg.room_id == IDS["revolt"]["chan"]


def test_bot_flags_give_sender_is_bot() -> None:
    discord = load_fixture("discord", "message")
    discord["d"]["author"]["bot"] = True
    assert message_of("discord", discord).sender_is_bot is True
    revolt = load_fixture("revolt", "message")
    revolt["user"]["bot"] = {"_id": IDS["revolt"]["user"]}
    assert message_of("revolt", revolt).sender_is_bot is True


# The press and reaction rows.


def test_discord_press_is_a_button() -> None:
    press = parse("discord", "press")
    assert isinstance(press, InboundInteraction)
    assert press.kind == "button"
    assert press.action_id == "halt-confirm"
    assert press.message_ref == IDS["discord"]["acted"]
    assert press.provider_message_id == IDS["discord"]["msg"]
    assert press.sender == sender(IDS["discord"]["user"])
    assert press.received_at == CLOCK


def test_discord_interactions_carry_the_bot_flag() -> None:
    press = load_fixture("discord", "press")
    press["d"]["user"]["bot"] = True
    assert interaction_of("discord", press).sender_is_bot is True
    assert parse("discord", "press").sender_is_bot is False
    react = load_fixture("discord", "reaction")
    react["d"]["member"] = {"user": {"id": IDS["discord"]["user"], "bot": True}}
    assert interaction_of("discord", react).sender_is_bot is True
    assert parse("discord", "reaction").sender_is_bot is False
    leave = load_fixture("discord", "leave")
    leave["d"]["user"]["bot"] = True
    assert interaction_of("discord", leave).sender_is_bot is True
    assert parse("discord", "leave").sender_is_bot is False


def test_revolt_interactions_carry_the_bot_flag() -> None:
    for kind in ("press", "reaction", "leave"):
        payload = load_fixture("revolt", kind)
        payload["_bot"] = True
        assert interaction_of("revolt", payload).sender_is_bot is True
        assert parse("revolt", kind).sender_is_bot is False


def test_discord_reaction_is_a_reaction() -> None:
    react = parse("discord", "reaction")
    assert isinstance(react, InboundInteraction)
    assert react.kind == "reaction"
    assert react.action_id == IDS["discord"]["emoji"]
    assert react.message_ref == IDS["discord"]["acted"]
    expected_id = f"r-{IDS['discord']['acted']}-{IDS['discord']['user']}-{IDS['discord']['emoji']}"
    assert react.provider_message_id == expected_id


def test_revolt_press_is_a_restricted_reaction_button() -> None:
    press = parse("revolt", "press")
    assert isinstance(press, InboundInteraction)
    assert press.kind == "button"
    assert press.action_id == IDS["revolt"]["emoji"]
    assert press.message_ref == IDS["revolt"]["acted"]
    ids = IDS["revolt"]
    assert press.provider_message_id == f"r-{ids['acted']}-{ids['user']}-{ids['emoji']}"
    assert press.sender == sender(ids["user"])


def test_revolt_reaction_is_an_unrestricted_reaction() -> None:
    react = parse("revolt", "reaction")
    assert isinstance(react, InboundInteraction)
    assert react.kind == "reaction"
    assert react.action_id == IDS["revolt"]["emoji"]
    assert react.message_ref == IDS["revolt"]["acted"]
    ids = IDS["revolt"]
    assert react.provider_message_id == f"r-{ids['acted']}-{ids['user']}-{ids['emoji']}"


# The attachment rows.


def test_discord_attachment_is_an_image() -> None:
    msg = parse("discord", "attachment")
    assert isinstance(msg, InboundMessage)
    assert len(msg.attachments) == 1
    att = msg.attachments[0]
    assert att.kind == "image"
    assert att.ref == (
        f"https://files.fake-chat.invalid/attachments/{IDS['discord']['att']}/photo.jpg"
    )
    assert att.size_bytes == 482113
    assert att.media_type == "image/jpeg"


def test_revolt_attachment_is_an_image() -> None:
    msg = parse("revolt", "attachment")
    assert isinstance(msg, InboundMessage)
    assert len(msg.attachments) == 1
    att = msg.attachments[0]
    assert att.kind == "image"
    assert att.ref == f"https://files.fake-chat.invalid/attachments/{IDS['revolt']['att']}"
    assert att.size_bytes == 482113
    assert att.media_type == "image/jpeg"


def test_non_image_discord_attachment_is_a_file() -> None:
    payload = load_fixture("discord", "attachment")
    payload["d"]["attachments"][0]["content_type"] = "application/pdf"
    att = message_of("discord", payload).attachments[0]
    assert att.kind == "file"
    assert att.media_type == "application/pdf"


def test_revolt_file_metadata_is_a_file() -> None:
    payload = load_fixture("revolt", "attachment")
    payload["attachments"][0]["metadata"]["type"] = "File"
    payload["attachments"][0]["content_type"] = "application/pdf"
    att = message_of("revolt", payload).attachments[0]
    assert att.kind == "file"
    assert att.media_type == "application/pdf"


# The leave rows.


def test_discord_leave_is_a_left_room_event() -> None:
    leave = parse("discord", "leave")
    assert isinstance(leave, InboundInteraction)
    assert leave.kind == "left"
    assert leave.action_id is None and leave.message_ref is None
    assert leave.room_kind == "room"
    assert leave.room_id == IDS["discord"]["guild"]
    assert leave.provider_message_id == f"left-{IDS['discord']['guild']}-{IDS['discord']['user']}"


def test_revolt_leave_is_a_left_room_event() -> None:
    leave = parse("revolt", "leave")
    assert isinstance(leave, InboundInteraction)
    assert leave.kind == "left"
    assert leave.action_id is None and leave.message_ref is None
    assert leave.room_kind == "room"
    assert leave.room_id == IDS["revolt"]["server"]
    ids = IDS["revolt"]
    assert leave.provider_message_id == f"left-{ids['server']}-{ids['user']}"


# The rate-limit rows.


def test_rate_limit_rows_both_give_two_seconds() -> None:
    assert rate_limit_seconds("discord", load_fixture("discord", "rate_limit")) == 2
    assert rate_limit_seconds("revolt", load_fixture("revolt", "rate_limit")) == 2


@pytest.mark.parametrize("dialect", ["discord", "revolt"])
def test_rate_limit_clamps_and_rounds(dialect: str) -> None:
    seconds = 0.2 if dialect == "discord" else 200
    assert rate_limit_seconds(dialect, {"retry_after": seconds}) == 1
    assert rate_limit_seconds(dialect, {"retry_after": 9999999}) == 3600


@pytest.mark.parametrize("dialect", ["discord", "revolt"])
def test_rate_limit_reply_raises_rate_limited_in_the_fake(dialect: str) -> None:
    chat = fake()
    chat.rate_limit(rate_limit_seconds(dialect, load_fixture(dialect, "rate_limit")))
    with pytest.raises(RateLimited) as caught:
        chat.send(OutboundMessage(to=sender(IDS[dialect]["user"]), body="again"))
    assert caught.value.retry_after_s == 2


@pytest.mark.parametrize(
    ("dialect", "payload"),
    [("discord", {}), ("discord", {"retry_after": True}), ("revolt", {"retry_after": "1"})],
)
def test_rate_limit_refuses_a_reply_with_no_usable_number(
    dialect: str, payload: dict[str, Any]
) -> None:
    with pytest.raises(ValueError):
        rate_limit_seconds(dialect, payload)


@pytest.mark.parametrize("dialect", ["discord", "revolt"])
def test_rate_limit_refuses_a_huge_number_with_value_error(dialect: str) -> None:
    with pytest.raises(ValueError):
        rate_limit_seconds(dialect, {"retry_after": 10**400})


def test_rate_limit_refuses_an_unknown_dialect() -> None:
    with pytest.raises(ValueError):
        rate_limit_seconds("sms", {"retry_after": 1})


# Garbage: none of it raises, all of it gives None.


@pytest.mark.parametrize(
    "payload",
    [
        {"t": "TYPING_START", "d": {}},
        {},
        {"t": "MESSAGE_CREATE", "d": {"id": 1, "channel_id": "x", "author": {"id": "y"}}},
        {"t": 5, "d": "text"},
    ],
)
def test_discord_garbage_is_none(payload: dict[str, Any]) -> None:
    assert parse_discord(payload, CLOCK) is None


@pytest.mark.parametrize(
    "payload", [{"type": "Ready"}, {}, {"type": "MessageReact", "id": None}, {"type": 3}]
)
def test_revolt_garbage_is_none(payload: dict[str, Any]) -> None:
    assert parse_revolt(payload, CLOCK) is None


def test_discord_press_without_data_is_none() -> None:
    payload = load_fixture("discord", "press")
    del payload["d"]["data"]
    assert parse_discord(payload, CLOCK) is None


def test_revolt_message_without_author_is_none() -> None:
    payload = load_fixture("revolt", "message")
    del payload["author"]
    assert parse_revolt(payload, CLOCK) is None


def test_unknown_dialect_path_is_none() -> None:
    assert fake().parse_inbound(request("unknown", load_fixture("discord", "message"))) is None


# The registry and the hygiene of the files.


def test_registry_holds_exactly_the_two_dialects() -> None:
    assert set(DIALECTS) == {"discord", "revolt"}
    assert DIALECTS["discord"] is parse_discord
    assert DIALECTS["revolt"] is parse_revolt


def test_all_twelve_fixture_files_exist_and_say_they_are_unverified() -> None:
    assert len(list(FIXTURES_DIR.glob("*/*.json"))) == 2 * len(FIXTURE_KINDS)
    for dialect in ("discord", "revolt"):
        for kind in FIXTURE_KINDS:
            assert fixture_path(dialect, kind).is_file()
            payload = load_fixture(dialect, kind)
            assert isinstance(payload["_unverified"], str) and payload["_unverified"]


def _keys_and_strings(value: object) -> tuple[set[str], list[str]]:
    keys: set[str] = set()
    strings: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            keys.add(str(key).lower())
            child_keys, child_strings = _keys_and_strings(item)
            keys |= child_keys
            strings += child_strings
    elif isinstance(value, list):
        for item in value:
            child_keys, child_strings = _keys_and_strings(item)
            keys |= child_keys
            strings += child_strings
    elif isinstance(value, str):
        strings.append(value)
    return keys, strings


def test_no_secret_key_and_no_phone_number_in_any_fixture() -> None:
    banned_keys = {"token", "secret", "authorization"}
    phone = re.compile(r"\+\d{8,}")
    for dialect in ("discord", "revolt"):
        for kind in FIXTURE_KINDS:
            keys, strings = _keys_and_strings(load_fixture(dialect, kind))
            assert keys.isdisjoint(banned_keys)
            assert all(phone.search(text) is None for text in strings)
