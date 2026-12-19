"""The fake SMS adapter (P2-FIELD-T03): send units, scripts, inbound and status parsing, garbage."""

from __future__ import annotations

import ast
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
import tl_testkit.channels.fake_sms as fake_sms
from tl_core.channels import (
    Address,
    Blocked,
    ChannelAction,
    ChannelAdapter,
    ChannelCapabilities,
    ChannelRequest,
    DeliveryStatus,
    InboundAttachment,
    InboundInteraction,
    InboundMessage,
    OutboundMessage,
    RateLimited,
    SendFailed,
    supports_edit,
)
from tl_testkit.channels.fake_sms import CAPABILITIES, FakeSms, provider

ALICE = Address(kind="phone_e164", value="+447700900001")
CHAT = Address(kind="chat_user_id", value="user42")
FIXED = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)
FAKE_SMS_PATH = Path(fake_sms.__file__)


def fixed_clock() -> datetime:
    return FIXED


@pytest.fixture
def sms() -> FakeSms:
    adapter = FakeSms(clock=fixed_clock)
    return adapter


def test_fake_sms_is_a_channel_adapter_with_the_constant_capabilities(sms: FakeSms) -> None:
    assert isinstance(sms, ChannelAdapter)
    assert sms.capabilities == CAPABILITIES
    assert isinstance(sms.capabilities, ChannelCapabilities)
    assert supports_edit(sms) is False
    assert hasattr(sms, "edit") is False


def test_provider_is_one_process_wide_instance() -> None:
    assert provider() is provider()
    assert provider().name == "fake-sms"


def test_segments_for_an_ascii_body_are_160_a_unit(sms: FakeSms) -> None:
    one = sms.send(OutboundMessage(to=ALICE, body="a" * 160))
    two = sms.send(OutboundMessage(to=ALICE, body="a" * 161))
    assert one.units == 1
    assert two.units == 2


def test_one_non_ascii_character_counts_segments_of_70(sms: FakeSms) -> None:
    one = sms.send(OutboundMessage(to=ALICE, body="é" + "a" * 69))
    two = sms.send(OutboundMessage(to=ALICE, body="é" + "a" * 70))
    assert one.units == 1
    assert two.units == 2


def test_receipt_and_outbox_hold_the_accepted_send(sms: FakeSms) -> None:
    message = OutboundMessage(to=ALICE, body="hello")
    receipt = sms.send(message)
    assert receipt.adapter == "fake-sms"
    assert receipt.provider_message_id
    assert receipt.at == FIXED
    assert receipt.at.tzinfo is not None
    assert len(sms.outbox) == 1
    assert sms.outbox[0].message == message
    assert sms.outbox[0].receipt == receipt


@pytest.mark.parametrize(
    ("message", "code"),
    [
        (OutboundMessage(to=ALICE, body="a" * 1601), "body_too_long"),
        (OutboundMessage(room_id="room-1", body="hi"), "direct_only"),
        (
            OutboundMessage(to=ALICE, body="hi", actions=(ChannelAction(id="yes", label="Yes"),)),
            "actions_unsupported",
        ),
        (OutboundMessage(to=CHAT, body="hi"), "wrong_address_kind"),
    ],
    ids=["too-long", "room", "action", "chat-kind"],
)
def test_refused_sends_name_their_code_and_add_nothing(
    sms: FakeSms, message: OutboundMessage, code: str
) -> None:
    with pytest.raises(SendFailed) as caught:
        sms.send(message)
    assert caught.value.reason == code
    assert sms.outbox == []


def test_fail_next_raises_once_through_send(sms: FakeSms) -> None:
    sms.fail_next("carrier_down")
    with pytest.raises(SendFailed) as caught:
        sms.send(OutboundMessage(to=ALICE, body="hi"))
    assert caught.value.reason == "carrier_down"
    assert sms.send(OutboundMessage(to=ALICE, body="hi")).units == 1


def test_rate_limit_raises_with_the_retry_time(sms: FakeSms) -> None:
    sms.rate_limit(5)
    with pytest.raises(RateLimited) as caught:
        sms.send(OutboundMessage(to=ALICE, body="hi"))
    assert caught.value.retry_after_s == 5
    assert sms.outbox == []


def test_block_refuses_until_unblocked(sms: FakeSms) -> None:
    sms.block(ALICE)
    with pytest.raises(Blocked):
        sms.send(OutboundMessage(to=ALICE, body="hi"))
    sms.unblock(ALICE)
    assert sms.send(OutboundMessage(to=ALICE, body="hi")).units == 1


def test_inbound_message_parses_the_text_and_sender(sms: FakeSms) -> None:
    request = sms.request_for_message(ALICE, "PI-311 handrail fixed")
    parsed = sms.parse_inbound(request)
    assert isinstance(parsed, InboundMessage)
    assert parsed.text == "PI-311 handrail fixed"
    assert parsed.sender == ALICE
    assert parsed.address_kind == "phone_e164"
    assert parsed.adapter == "fake-sms"
    assert parsed.room_kind == "direct"
    assert parsed.sender_is_bot is False
    assert parsed.received_at == FIXED


def test_redelivery_repeats_the_provider_id(sms: FakeSms) -> None:
    first = sms.parse_inbound(sms.request_for_message(ALICE, "hi", provider_message_id="SM-9"))
    again = sms.parse_inbound(sms.request_for_message(ALICE, "hi", provider_message_id="SM-9"))
    assert isinstance(first, InboundMessage)
    assert isinstance(again, InboundMessage)
    assert first.provider_message_id == "SM-9"
    assert again.provider_message_id == "SM-9"


def test_generated_inbound_ids_count_from_one_and_reset(sms: FakeSms) -> None:
    first = sms.parse_inbound(sms.request_for_message(ALICE, "a"))
    second = sms.parse_inbound(sms.request_for_message(ALICE, "b"))
    assert isinstance(first, InboundMessage)
    assert isinstance(second, InboundMessage)
    assert first.provider_message_id == "in-000001"
    assert second.provider_message_id == "in-000002"
    sms.reset()
    third = sms.parse_inbound(sms.request_for_message(ALICE, "c"))
    assert isinstance(third, InboundMessage)
    assert third.provider_message_id == "in-000001"


def test_a_photo_keeps_kind_size_and_media_type(sms: FakeSms) -> None:
    photo = InboundAttachment(kind="image", ref="img-1", size_bytes=2048, media_type="image/jpeg")
    request = sms.request_for_message(ALICE, "see photo", attachments=(photo,))
    parsed = sms.parse_inbound(request)
    assert isinstance(parsed, InboundMessage)
    assert len(parsed.attachments) == 1
    got = parsed.attachments[0]
    assert got.kind == "image"
    assert got.size_bytes == 2048
    assert got.media_type == "image/jpeg"
    assert got.ref == "img-1"


def test_request_helpers_refuse_what_sms_cannot_express(sms: FakeSms) -> None:
    with pytest.raises(ValueError):
        sms.request_for_message(ALICE, "hi", room_id="room-1")
    with pytest.raises(ValueError):
        sms.request_for_message(ALICE, "hi", thread_id="t-1")
    with pytest.raises(ValueError):
        sms.request_for_message(ALICE, "hi", sender_is_bot=True)
    with pytest.raises(ValueError):
        sms.request_for_message(CHAT, "hi")


def test_stop_is_an_ordinary_message(sms: FakeSms) -> None:
    parsed = sms.parse_inbound(sms.request_for_message(ALICE, "STOP"))
    assert isinstance(parsed, InboundMessage)
    assert parsed.text == "STOP"


def test_a_delivered_status_parses_to_its_state(sms: FakeSms) -> None:
    request = sms.request_for_status("SM-7", "delivered")
    status = sms.parse_status(request)
    assert isinstance(status, DeliveryStatus)
    assert status.state == "delivered"
    assert status.provider_message_id == "SM-7"
    assert status.adapter == "fake-sms"
    assert sms.parse_inbound(request) is None


def test_message_request_is_not_a_status(sms: FakeSms) -> None:
    assert sms.parse_status(sms.request_for_message(ALICE, "hi")) is None


def test_inbound_request_never_parses_as_an_interaction(sms: FakeSms) -> None:
    parsed = sms.parse_inbound(sms.request_for_message(ALICE, "hi"))
    assert not isinstance(parsed, InboundInteraction)


def _request(path: str, body: bytes) -> ChannelRequest:
    return ChannelRequest(method="POST", path=path, headers=(), body=body)


def _bad_phone_message() -> bytes:
    body = {"at": FIXED.isoformat(), "from": "07700 900001", "id": "x", "media": [], "text": "hi"}
    return json.dumps(body).encode()


@pytest.mark.parametrize(
    "request_",
    [
        _request("/fake-sms/inbound", b""),
        _request("/fake-sms/inbound", b"[]"),
        _request("/fake-sms/inbound", b"\xff"),
        _request("/other/path", b'{"text": "hi"}'),
        _request("/fake-sms/inbound", b" " * 65536),
        _request("/fake-sms/inbound", _bad_phone_message()),
        _request("/fake-sms/inbound", b"[" * 30000 + b"]" * 30000),
    ],
    ids=["empty", "list", "not-utf8", "wrong-path", "65536-bytes", "bad-phone", "deep-nesting"],
)
def test_garbage_parses_to_none_without_raising(sms: FakeSms, request_: ChannelRequest) -> None:
    assert sms.parse_inbound(request_) is None
    assert sms.parse_status(request_) is None


def test_a_non_image_attachment_is_kind_file(sms: FakeSms) -> None:
    doc = InboundAttachment(kind="file", ref="doc-1", size_bytes=99, media_type="application/pdf")
    parsed = sms.parse_inbound(sms.request_for_message(ALICE, "see doc", attachments=(doc,)))
    assert isinstance(parsed, InboundMessage)
    assert parsed.attachments[0].kind == "file"
    assert parsed.attachments[0].media_type == "application/pdf"


def test_fake_sms_imports_no_network_or_clock_or_random_module() -> None:
    tree = ast.parse(FAKE_SMS_PATH.read_text(encoding="utf-8"))
    forbidden = {"socket", "http", "urllib", "time", "random"}
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.add(node.module.split(".")[0])
    assert imported.isdisjoint(forbidden)
