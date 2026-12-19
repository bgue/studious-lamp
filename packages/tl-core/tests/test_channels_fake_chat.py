"""The fake chat adapter: send, edit, canonical requests, dialects and garbage (P2-FIELD-T04a)."""

from __future__ import annotations

import ast
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
import tl_testkit.channels.dialects as dialects
from pydantic import ValidationError
from tl_core.channels import (
    Address,
    Blocked,
    ChannelAction,
    ChannelAdapter,
    ChannelRequest,
    DeliveryStatus,
    InboundAttachment,
    InboundInteraction,
    InboundMessage,
    OutboundMessage,
    RateLimited,
    SendFailed,
    SendReceipt,
    reserved_set,
    supports_edit,
)
from tl_testkit.channels.fake_chat import CAPABILITIES, FakeChat, provider

ALICE = Address(kind="chat_user_id", value="alice-1")
BOB = Address(kind="chat_user_id", value="bob-2")
PHONE = Address(kind="phone_e164", value="+447700900001")
THREE = (
    ChannelAction(id="yes", label="Yes"),
    ChannelAction(id="no", label="No"),
    ChannelAction(id="later", label="Later"),
)


def raw(path: str, body: bytes) -> ChannelRequest:
    return ChannelRequest(method="POST", path=path, headers=(), body=body)


def canonical(body: dict[str, object]) -> ChannelRequest:
    return raw("/fake-chat/canonical", json.dumps(body, sort_keys=True).encode())


def test_adapter_shape_and_constants() -> None:
    fake = FakeChat()
    assert isinstance(fake, ChannelAdapter)
    assert supports_edit(fake)
    assert fake.capabilities == CAPABILITIES
    assert provider() is provider()
    assert provider().name == "fake-chat"
    assert reserved_set(CAPABILITIES.reserved_optout_words)


def test_send_direct_and_room_keep_the_message() -> None:
    fake = FakeChat()
    direct = fake.send(OutboundMessage(to=ALICE, body="hi"))
    room = fake.send(OutboundMessage(room_id="room-1", body="hello room"))
    assert direct.adapter == "fake-chat" and direct.units == 1
    assert room.provider_message_id != direct.provider_message_id
    assert [entry.message.room_id for entry in fake.outbox] == [None, "room-1"]


def test_send_keeps_three_actions_on_the_outbox_entry() -> None:
    fake = FakeChat()
    fake.send(OutboundMessage(to=ALICE, body="pick", actions=THREE))
    assert fake.outbox[0].message.actions == THREE


def test_body_limit_is_the_model_not_the_fake() -> None:
    OutboundMessage(to=ALICE, body="a" * 2000)
    with pytest.raises(ValidationError):
        OutboundMessage(to=ALICE, body="a" * 2001)


def test_phone_destination_is_the_wrong_kind() -> None:
    fake = FakeChat()
    with pytest.raises(SendFailed) as caught:
        fake.send(OutboundMessage(to=PHONE, body="hi"))
    assert caught.value.reason == "wrong_address_kind"
    assert fake.outbox == []


def test_scripted_failures_one_case_each() -> None:
    fake = FakeChat()
    fake.fail_next("carrier_down")
    with pytest.raises(SendFailed):
        fake.send(OutboundMessage(to=ALICE, body="a"))
    fake.rate_limit(5)
    with pytest.raises(RateLimited) as limited:
        fake.send(OutboundMessage(to=ALICE, body="a"))
    assert limited.value.retry_after_s == 5
    fake.block(ALICE)
    with pytest.raises(Blocked):
        fake.send(OutboundMessage(to=ALICE, body="a"))
    assert fake.outbox == []


def test_edit_appends_and_keeps_the_id() -> None:
    fake = FakeChat()
    sent = fake.send(OutboundMessage(to=ALICE, body="v1"))
    again = fake.edit(sent, OutboundMessage(to=ALICE, body="v2"))
    assert again.provider_message_id == sent.provider_message_id
    assert again.units == 1
    assert [edit.body for edit in fake.outbox[0].edits] == ["v2"]


def test_edit_refuses_an_unknown_id_and_a_scripted_failure() -> None:
    fake = FakeChat()
    ghost = SendReceipt(
        adapter="fake-chat",
        provider_message_id="ghost-1",
        units=1,
        at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    with pytest.raises(SendFailed) as unknown:
        fake.edit(ghost, OutboundMessage(to=ALICE, body="x"))
    assert unknown.value.reason == "unknown_message"
    sent = fake.send(OutboundMessage(to=ALICE, body="v1"))
    fake.fail_next("edit_refused")
    with pytest.raises(SendFailed):
        fake.edit(sent, OutboundMessage(to=ALICE, body="v2"))
    assert fake.outbox[0].edits == []


def test_direct_message_parses_without_a_room() -> None:
    fake = FakeChat()
    parsed = fake.parse_inbound(fake.request_for_message(ALICE, "hi", provider_message_id="m-1"))
    assert isinstance(parsed, InboundMessage)
    assert parsed.room_kind == "direct"
    assert parsed.room_id is None
    assert parsed.sender == ALICE
    assert parsed.sender_is_bot is False


def test_room_thread_bot_and_attachments_are_kept() -> None:
    fake = FakeChat()
    photo = InboundAttachment(kind="image", ref="img-1", size_bytes=10, media_type="image/png")
    doc = InboundAttachment(kind="file", ref="doc-1", size_bytes=20, media_type="application/pdf")
    parsed = fake.parse_inbound(
        fake.request_for_message(
            BOB,
            "in the room",
            provider_message_id="m-2",
            room_id="room-9",
            thread_id="t-1",
            sender_is_bot=True,
            attachments=(photo, doc),
        )
    )
    assert isinstance(parsed, InboundMessage)
    assert parsed.room_kind == "room"
    assert parsed.room_id == "room-9"
    assert parsed.thread_id == "t-1"
    assert parsed.sender_is_bot is True
    assert parsed.attachments == (photo, doc)


def test_bot_flag_from_a_raw_request_is_parsed() -> None:
    parsed = FakeChat().parse_inbound(
        canonical(
            {
                "kind": "message",
                "id": "m-3",
                "sender": "bot-7",
                "bot": True,
                "at": "2026-01-01T00:00:00+00:00",
                "text": "beep",
            }
        )
    )
    assert isinstance(parsed, InboundMessage)
    assert parsed.sender_is_bot is True


def test_press_names_its_message_and_action() -> None:
    fake = FakeChat()
    sent = fake.send(OutboundMessage(to=ALICE, body="pick", actions=THREE))
    parsed = fake.parse_inbound(
        fake.request_for_press(ALICE, sent.provider_message_id, "yes", provider_message_id="p-1")
    )
    assert isinstance(parsed, InboundInteraction)
    assert parsed.kind == "button"
    assert parsed.action_id == "yes"
    assert parsed.message_ref == sent.provider_message_id


def test_reaction_action_id_is_the_emoji() -> None:
    fake = FakeChat()
    sent = fake.send(OutboundMessage(to=ALICE, body="pick", actions=THREE))
    parsed = fake.parse_inbound(
        fake.request_for_reaction(ALICE, sent.provider_message_id, "thumbs")
    )
    assert isinstance(parsed, InboundInteraction)
    assert parsed.kind == "reaction"
    assert parsed.action_id == "thumbs"


def test_leave_reports_only() -> None:
    fake = FakeChat()
    parsed = fake.parse_inbound(fake.request_for_leave(ALICE, "room-9", provider_message_id="l-1"))
    assert isinstance(parsed, InboundInteraction)
    assert parsed.kind == "left"
    assert parsed.action_id is None
    assert parsed.message_ref is None
    assert parsed.room_kind == "room"
    assert parsed.room_id == "room-9"


def test_redelivery_repeats_the_id_and_missing_ids_differ() -> None:
    fake = FakeChat()
    first = fake.request_for_message(ALICE, "hi", provider_message_id="m-4")
    a = fake.parse_inbound(first)
    b = fake.parse_inbound(first)
    assert isinstance(a, InboundMessage) and isinstance(b, InboundMessage)
    assert a.provider_message_id == b.provider_message_id == "m-4"
    one = fake.parse_inbound(fake.request_for_message(ALICE, "x"))
    two = fake.parse_inbound(fake.request_for_message(ALICE, "y"))
    assert isinstance(one, InboundMessage) and isinstance(two, InboundMessage)
    assert one.provider_message_id != two.provider_message_id


def test_dialect_parser_gets_body_and_time(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[dict[str, object], datetime]] = []

    def parser(body: dict[str, object], when: datetime) -> InboundMessage:
        seen.append((body, when))
        return InboundMessage(
            adapter="fake-chat",
            provider_message_id="d-1",
            sender=ALICE,
            text="from dialect",
            received_at=when,
        )

    monkeypatch.setattr(dialects, "DIALECTS", {"x": parser})
    fake = FakeChat()
    result = fake.parse_inbound(raw("/fake-chat/x", b'{"a": 1}'))
    assert isinstance(result, InboundMessage) and result.text == "from dialect"
    assert seen[0][0] == {"a": 1}
    assert seen[0][1].tzinfo is not None
    assert fake.parse_inbound(raw("/fake-chat/unknown", b'{"a": 1}')) is None


def test_status_parses_and_crosses_no_wires() -> None:
    fake = FakeChat()
    status = fake.parse_status(fake.request_for_status("in-9", "delivered"))
    assert isinstance(status, DeliveryStatus)
    assert status.state == "delivered"
    assert fake.parse_inbound(fake.request_for_status("in-9", "sent")) is None
    message = fake.request_for_message(ALICE, "hi", provider_message_id="m-5")
    assert fake.parse_status(message) is None


@pytest.mark.parametrize(
    "request_",
    [
        raw("/fake-chat/canonical", b""),
        raw("/fake-chat/canonical", b"[]"),
        raw("/fake-chat/canonical", b"\xff"),
        raw("/fake-sms/inbound", b'{"text": "x"}'),
        raw("/fake-chat/canonical", b" " * 65536),
        raw("/fake-chat/canonical", b"[" * 30000 + b"]" * 30000),
        canonical(
            {
                "kind": "message",
                "id": "m-6",
                "sender": "+447700900001",
                "bot": False,
                "at": "2026-01-01T00:00:00+00:00",
                "text": "bad sender",
            }
        ),
    ],
)
def test_garbage_gives_none(request_: ChannelRequest) -> None:
    fake = FakeChat()
    assert fake.parse_inbound(request_) is None
    assert fake.parse_status(request_) is None


def test_oversized_body_is_refused_by_the_request_model() -> None:
    with pytest.raises(ValueError):
        raw("/fake-chat/canonical", b" " * 65537)


def test_fake_imports_no_network_or_clock_or_random() -> None:
    root = Path(__file__).resolve().parents[2] / "tl-testkit" / "src" / "tl_testkit" / "channels"
    banned = {"socket", "http", "urllib", "time", "random"}
    for name in ("fake_chat.py", "dialects.py"):
        tree = ast.parse((root / name).read_text(encoding="utf-8"))
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        assert not imported & banned, name


def test_bot_press_reaction_and_leave_parse_as_bots() -> None:
    fake = FakeChat()
    sent = fake.send(OutboundMessage(to=ALICE, body="pick", actions=THREE))
    ref = sent.provider_message_id
    bot_press = fake.parse_inbound(fake.request_for_press(BOB, ref, "yes", bot=True))
    bot_reaction = fake.parse_inbound(fake.request_for_reaction(BOB, ref, "thumbs", bot=True))
    bot_leave = fake.parse_inbound(fake.request_for_leave(BOB, "room-9", bot=True))
    assert isinstance(bot_press, InboundInteraction) and bot_press.sender_is_bot is True
    assert isinstance(bot_reaction, InboundInteraction) and bot_reaction.sender_is_bot is True
    assert isinstance(bot_leave, InboundInteraction) and bot_leave.sender_is_bot is True


def test_human_press_reaction_and_leave_parse_as_humans() -> None:
    fake = FakeChat()
    sent = fake.send(OutboundMessage(to=ALICE, body="pick", actions=THREE))
    ref = sent.provider_message_id
    press = fake.parse_inbound(fake.request_for_press(ALICE, ref, "yes"))
    reaction = fake.parse_inbound(fake.request_for_reaction(ALICE, ref, "thumbs"))
    leave = fake.parse_inbound(fake.request_for_leave(ALICE, "room-9"))
    assert isinstance(press, InboundInteraction) and press.sender_is_bot is False
    assert isinstance(reaction, InboundInteraction) and reaction.sender_is_bot is False
    assert isinstance(leave, InboundInteraction) and leave.sender_is_bot is False
