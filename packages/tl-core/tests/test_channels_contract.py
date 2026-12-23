"""The frozen channel contract (P2-FIELD-S1): bounds, field lists, closed errors, import fences."""

from __future__ import annotations

import ast
import dataclasses
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError
from tl_core.channels import types
from tl_core.channels.types import (
    ADAPTER_NAME_PATTERN,
    CHANNEL_ENTRY_POINT,
    MAX_ACTION_LABEL_CHARS,
    MAX_ACTIONS,
    MAX_ADAPTERS,
    MAX_ADDRESS_CHARS,
    MAX_ATTACHMENTS,
    MAX_BODY_CHARS,
    MAX_FETCH_HOSTS,
    MAX_HEADER_NAME_CHARS,
    MAX_HEADER_VALUE_CHARS,
    MAX_ID_CHARS,
    MAX_INBOUND_CHARS,
    MAX_REASON_CHARS,
    MAX_REF_CHARS,
    MAX_REQUEST_BYTES,
    MAX_RESERVED_WORDS,
    MAX_RETRY_AFTER_S,
    Address,
    Blocked,
    ChannelAction,
    ChannelAdapter,
    ChannelCapabilities,
    ChannelError,
    ChannelRequest,
    DeliveryStatus,
    EditableAdapter,
    InboundAttachment,
    InboundInteraction,
    InboundMessage,
    OutboundMessage,
    RateLimit,
    RateLimited,
    SendFailed,
    SendReceipt,
    replay_id,
    supports_edit,
)

NOW = datetime(2026, 12, 19, 9, 0, tzinfo=UTC)
PHONE: dict[str, Any] = {"kind": "phone_e164", "value": "+14155550101"}
CHAT: dict[str, Any] = {"kind": "chat_user_id", "value": "u_123"}


def out(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {"to": PHONE, "body": "hello"}
    base.update(over)
    return base


def inbound(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "adapter": "fake-sms",
        "provider_message_id": "m1",
        "sender": PHONE,
        "text": "hi",
        "received_at": NOW,
    }
    base.update(over)
    return base


def interaction(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "adapter": "fake-chat",
        "provider_message_id": "e1",
        "sender": CHAT,
        "action_id": "a1",
        "message_ref": "m1",
        "kind": "button",
        "received_at": NOW,
    }
    base.update(over)
    return base


def caps(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "address_kind": "phone_e164",
        "rooms": ["direct"],
        "max_body_chars": 1600,
    }
    base.update(over)
    return base


def fields(model: type[BaseModel]) -> list[str]:
    return list(model.model_fields)


# --- the freeze test ---------------------------------------------------------------------------


def test_the_constants_are_the_frozen_numbers() -> None:
    assert CHANNEL_ENTRY_POINT == "throughline.channels"
    assert (MAX_ADAPTERS, MAX_BODY_CHARS, MAX_INBOUND_CHARS, MAX_ACTIONS) == (8, 2000, 4000, 3)
    assert (MAX_ACTION_LABEL_CHARS, MAX_ID_CHARS, MAX_ADDRESS_CHARS) == (20, 128, 64)
    assert (MAX_ATTACHMENTS, MAX_REF_CHARS, MAX_RESERVED_WORDS) == (4, 512, 16)
    assert (MAX_FETCH_HOSTS, MAX_REQUEST_BYTES, MAX_RETRY_AFTER_S) == (8, 65536, 3600)
    assert ADAPTER_NAME_PATTERN == r"^[a-z][a-z0-9-]{1,31}$"
    assert (MAX_HEADER_NAME_CHARS, MAX_HEADER_VALUE_CHARS, MAX_REASON_CHARS) == (128, 4096, 64)


def test_the_field_list_of_every_model_is_pinned() -> None:
    assert fields(Address) == ["kind", "value", "instance"]
    assert fields(ChannelAction) == ["id", "label"]
    assert fields(OutboundMessage) == ["to", "room_id", "body", "actions", "reply_to", "thread"]
    assert fields(SendReceipt) == ["adapter", "provider_message_id", "units", "at"]
    assert fields(InboundAttachment) == ["kind", "ref", "size_bytes", "media_type"]
    assert fields(InboundMessage) == [
        "adapter",
        "provider_message_id",
        "sender",
        "text",
        "received_at",
        "room_kind",
        "room_id",
        "thread_id",
        "sender_is_bot",
        "attachments",
    ]
    assert fields(InboundInteraction) == [
        "adapter",
        "provider_message_id",
        "sender",
        "action_id",
        "message_ref",
        "kind",
        "received_at",
        "room_kind",
        "room_id",
        "sender_is_bot",
    ]
    assert fields(DeliveryStatus) == ["adapter", "provider_message_id", "state", "at", "error_code"]
    assert fields(RateLimit) == ["per", "max_per_second"]
    assert fields(ChannelCapabilities) == [
        "address_kind",
        "rooms",
        "threads",
        "actions",
        "edit",
        "max_body_chars",
        "segment_chars",
        "unicode_segment_chars",
        "rate_limit",
        "max_attachments",
        "media_kinds",
        "max_attachment_bytes",
        "fetch_hosts",
        "read_receipts",
        "reports_bot_flag",
        "reserved_optout_words",
    ]
    assert [f.name for f in dataclasses.fields(ChannelRequest)] == [
        "method",
        "path",
        "headers",
        "body",
    ]


def test_no_model_has_a_provider_field() -> None:
    names = {n for m in (OutboundMessage, InboundMessage, InboundInteraction) for n in fields(m)}
    assert not {n for n in names if "provider" in n} - {"provider_message_id"}
    assert not {"name", "display_name", "username", "nick", "raw", "payload"} & names


def test_every_model_is_closed_and_immutable() -> None:
    models = [
        Address, ChannelAction, OutboundMessage, SendReceipt, InboundAttachment, InboundMessage,
        InboundInteraction, DeliveryStatus, RateLimit, ChannelCapabilities,
    ]  # fmt: skip
    for model in models:
        assert model.model_config.get("extra") == "forbid", model
        assert model.model_config.get("frozen") is True, model
    msg = OutboundMessage(**out())
    with pytest.raises(ValidationError):
        msg.body = "other"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("model", "args"),
    [
        (Address, PHONE),
        (ChannelAction, {"id": "a", "label": "Y"}),
        (OutboundMessage, out()),
        (
            SendReceipt,
            {"adapter": "fake-sms", "provider_message_id": "m", "units": 1, "at": NOW},
        ),
        (
            InboundAttachment,
            {"kind": "image", "ref": "r", "size_bytes": 1, "media_type": "image/png"},
        ),
        (InboundMessage, inbound()),
        (InboundInteraction, interaction()),
        (
            DeliveryStatus,
            {"adapter": "fake-sms", "provider_message_id": "m", "state": "sent", "at": NOW},
        ),
        (RateLimit, {"per": "number", "max_per_second": 1}),
        (ChannelCapabilities, caps()),
    ],
)
def test_an_extra_field_is_refused(model: type[BaseModel], args: dict[str, Any]) -> None:
    model(**args)
    with pytest.raises(ValidationError):
        model(**args, surprise=1)


# --- addresses ---------------------------------------------------------------------------------


def test_address_kinds_are_not_interchangeable() -> None:
    Address(**PHONE)
    Address(**CHAT)
    with pytest.raises(ValidationError):
        Address(kind="phone_e164", value="u_123")
    with pytest.raises(ValidationError):
        Address(kind="chat_user_id", value="+14155550101")
    with pytest.raises(ValidationError):
        Address(kind="email", value="a@b.example")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "value",
    [
        "+1415555", "14155550101", "+04155550101", "+1415555010123456",
        "+14155550101\n",  # a trailing newline slips past `match` and `$`
        "+14155550101 ",
        " +14155550101",
        "+\u0661\u0664\u0661\u0665\u0665\u0665\u0660\u0665\u0660\u0661",  # Arabic-Indic digits
        "+1415555010\u0661",  # one non-ASCII digit
        "+\uff11\uff14\uff11\uff15\uff15\uff15\uff10\uff11\uff10\uff11",  # full-width digits
    ],
)  # fmt: skip
def test_a_phone_outside_e164_is_refused(value: str) -> None:
    with pytest.raises(ValidationError):
        Address(kind="phone_e164", value=value)


def test_phone_digit_bounds_are_8_to_15() -> None:
    Address(kind="phone_e164", value="+1" + "2" * 7)
    Address(kind="phone_e164", value="+1" + "2" * 14)
    with pytest.raises(ValidationError):
        Address(kind="phone_e164", value="+1" + "2" * 6)
    with pytest.raises(ValidationError):
        Address(kind="phone_e164", value="+1" + "2" * 15)


def test_a_chat_id_is_bounded_and_in_its_charset() -> None:
    Address(kind="chat_user_id", value="a" * MAX_ADDRESS_CHARS)
    for bad in (
        "a" * (MAX_ADDRESS_CHARS + 1), "has space", "a.b", "",
        "u_1\n", "u_1 ", " u_1", "\nu_1", "u_\u0661", "u_\uff11", "u_\u00e9",
    ):  # fmt: skip
        with pytest.raises(ValidationError):
            Address(kind="chat_user_id", value=bad)


def test_an_instance_uses_the_chat_charset() -> None:
    assert Address(**CHAT, instance="srv:1_a-b").instance == "srv:1_a-b"
    for bad in ("", "a b", "a" * 65, "é", "u_1\n", "u_1 ", "u_\u0661", "u_\uff11"):
        with pytest.raises(ValidationError):
            Address(**CHAT, instance=bad)


# --- outbound ----------------------------------------------------------------------------------


def test_an_outbound_message_needs_exactly_one_destination() -> None:
    OutboundMessage(**out())
    OutboundMessage(to=None, room_id="r1", body="x")
    with pytest.raises(ValidationError):
        OutboundMessage(body="x")
    with pytest.raises(ValidationError):
        OutboundMessage(to=Address(**PHONE), room_id="r1", body="x")


def test_body_bounds_and_control_characters() -> None:
    OutboundMessage(**out(body="b" * MAX_BODY_CHARS))
    OutboundMessage(**out(body="line one\nline two"))
    for bad in ("", "b" * (MAX_BODY_CHARS + 1), "a\tb", "a\rb", "a\x00b", "a\x1bb"):
        with pytest.raises(ValidationError):
            OutboundMessage(**out(body=bad))


def test_actions_are_at_most_three_with_bounded_labels() -> None:
    three = [{"id": f"a{i}", "label": "l" * MAX_ACTION_LABEL_CHARS} for i in range(MAX_ACTIONS)]
    assert len(OutboundMessage(**out(actions=three)).actions) == MAX_ACTIONS
    with pytest.raises(ValidationError):
        OutboundMessage(**out(actions=[*three, {"id": "a9", "label": "x"}]))
    for bad in (
        {"id": "a", "label": "l" * (MAX_ACTION_LABEL_CHARS + 1)},
        {"id": "a", "label": ""},
        {"id": "a", "label": "a\nb"},
        {"id": "", "label": "x"},
        {"id": "a b", "label": "x"},
        {"id": "a" * (MAX_ID_CHARS + 1), "label": "x"},
    ):
        with pytest.raises(ValidationError):
            ChannelAction(**bad)
    ChannelAction(id="a" * MAX_ID_CHARS, label="x")


def test_reply_and_thread_are_bounded_opaque_ids() -> None:
    msg = OutboundMessage(**out(reply_to="m" * MAX_ID_CHARS, thread="t1"))
    assert msg.thread == "t1"
    for field in ("reply_to", "thread", "room_id"):
        with pytest.raises(ValidationError):
            OutboundMessage(**out(**{field: "x" * (MAX_ID_CHARS + 1)}))


# --- inbound -----------------------------------------------------------------------------------


def test_an_inbound_message_reports_its_address_kind() -> None:
    assert InboundMessage(**inbound()).address_kind == "phone_e164"
    assert InboundMessage(**inbound(sender=CHAT)).address_kind == "chat_user_id"
    m = InboundMessage(**inbound())
    assert (m.room_kind, m.room_id, m.thread_id, m.sender_is_bot, m.attachments) == (
        "direct", None, None, False, (),
    )  # fmt: skip


def test_inbound_text_is_refused_past_its_bound_not_cut() -> None:
    InboundMessage(**inbound(text="t" * MAX_INBOUND_CHARS))
    InboundMessage(**inbound(text=""))
    with pytest.raises(ValidationError):
        InboundMessage(**inbound(text="t" * (MAX_INBOUND_CHARS + 1)))


def test_inbound_attachments_are_bounded() -> None:
    one = {"kind": "image", "ref": "r" * MAX_REF_CHARS, "size_bytes": 10, "media_type": "image/png"}
    assert len(InboundMessage(**inbound(attachments=[one] * MAX_ATTACHMENTS)).attachments) == 4
    with pytest.raises(ValidationError):
        InboundMessage(**inbound(attachments=[one] * (MAX_ATTACHMENTS + 1)))
    for bad in (
        {**one, "ref": "r" * (MAX_REF_CHARS + 1)},
        {**one, "ref": ""},
        {**one, "size_bytes": -1},
        {**one, "kind": "video"},
        {**one, "media_type": "nonsense"},
    ):
        with pytest.raises(ValidationError):
            InboundAttachment(**bad)


def test_ids_and_adapter_names_are_bounded() -> None:
    InboundMessage(
        **inbound(
            provider_message_id="m" * MAX_ID_CHARS, room_kind="room", room_id="r" * MAX_ID_CHARS
        )
    )
    for bad in (
        {"provider_message_id": "m" * (MAX_ID_CHARS + 1)},
        {"provider_message_id": ""},
        {"room_kind": "room", "room_id": "r" * (MAX_ID_CHARS + 1)},
        {"thread_id": "t" * (MAX_ID_CHARS + 1)},
        {"adapter": "x"},
        {"adapter": "Fake-sms"},
        {"adapter": "a" * 33},
        {"room_kind": "channel"},
    ):
        with pytest.raises(ValidationError):
            InboundMessage(**inbound(**bad))
    InboundMessage(**inbound(adapter="a" * 32))


def test_naive_datetimes_are_refused_everywhere() -> None:
    naive = datetime(2026, 12, 19, 9, 0)
    with pytest.raises(ValidationError):
        InboundMessage(**inbound(received_at=naive))
    with pytest.raises(ValidationError):
        InboundInteraction(**interaction(received_at=naive))
    with pytest.raises(ValidationError):
        SendReceipt(adapter="fake-sms", provider_message_id="m", units=1, at=naive)
    with pytest.raises(ValidationError):
        DeliveryStatus(adapter="fake-sms", provider_message_id="m", state="sent", at=naive)


def test_an_interaction_needs_its_ids_unless_the_user_left() -> None:
    assert InboundInteraction(**interaction()).kind == "button"
    InboundInteraction(**interaction(kind="reaction"))
    left = InboundInteraction(**interaction(kind="left", action_id=None, message_ref=None))
    assert left.action_id is None and left.message_ref is None
    InboundInteraction(
        **interaction(kind="left", action_id=None, message_ref=None, room_kind="room", room_id="r")
    )
    for kind in ("button", "reaction"):
        for gone in (
            {"action_id": None},
            {"message_ref": None},
            {"action_id": None, "message_ref": None},
        ):
            with pytest.raises(ValidationError):
                InboundInteraction(**interaction(kind=kind, **gone))
    with pytest.raises(ValidationError):
        InboundInteraction(**interaction(kind="muted"))


def test_room_id_is_present_exactly_when_the_room_kind_is_room() -> None:
    InboundMessage(**inbound())
    InboundMessage(**inbound(room_kind="room", room_id="r1"))
    InboundInteraction(**interaction())
    InboundInteraction(**interaction(room_kind="room", room_id="r1"))
    for over in (
        {"room_kind": "room"},
        {"room_kind": "direct", "room_id": "r1"},
        {"room_id": "r1"},
    ):
        with pytest.raises(ValidationError):
            InboundMessage(**inbound(**over))
        for kind in ("button", "reaction"):
            with pytest.raises(ValidationError):
                InboundInteraction(**interaction(kind=kind, **over))
        with pytest.raises(ValidationError):
            InboundInteraction(**interaction(kind="left", action_id=None, message_ref=None, **over))


# --- status, receipt, limits, capabilities -----------------------------------------------------


def test_a_delivery_status_has_four_states_and_a_bounded_code() -> None:
    for state in ("queued", "sent", "delivered", "failed"):
        DeliveryStatus(adapter="fake-sms", provider_message_id="m", state=state, at=NOW)
    DeliveryStatus(
        adapter="fake-sms", provider_message_id="m", state="failed", at=NOW, error_code="30003"
    )
    for bad in (
        {"state": "read"},
        {"error_code": ""},
        {"error_code": "x" * 65},
        {"error_code": "a b"},
    ):
        args: dict[str, Any] = {
            "adapter": "fake-sms", "provider_message_id": "m", "state": "failed", "at": NOW,
        }  # fmt: skip
        args.update(bad)
        with pytest.raises(ValidationError):
            DeliveryStatus(**args)


def test_a_receipt_has_between_one_and_a_hundred_units() -> None:
    for units in (1, 100):
        SendReceipt(adapter="fake-sms", provider_message_id="m", units=units, at=NOW)
    for units in (0, 101):
        with pytest.raises(ValidationError):
            SendReceipt(adapter="fake-sms", provider_message_id="m", units=units, at=NOW)


def test_capabilities_are_coherent() -> None:
    ChannelCapabilities(**caps(max_body_chars=160, segment_chars=160, unicode_segment_chars=70))
    ChannelCapabilities(**caps(max_attachments=1, media_kinds=["file"]))
    ChannelCapabilities(**caps(rooms=["room", "direct"]))
    ChannelCapabilities(**caps(media_kinds=["image"]))


def test_capabilities_bounds() -> None:
    c = ChannelCapabilities(**caps())
    assert (c.threads, c.edit, c.actions, c.reserved_optout_words) == (False, False, (), ())
    ChannelCapabilities(
        **caps(
            address_kind="chat_user_id", rooms=["direct", "room"], threads=True,
            actions=["buttons", "reactions"], edit=True, max_body_chars=MAX_BODY_CHARS,
            rate_limit={"per": "route", "max_per_second": 5}, max_attachments=MAX_ATTACHMENTS,
            media_kinds=["image", "file"], max_attachment_bytes=1000,
            fetch_hosts=["files.fake-chat.invalid"] * MAX_FETCH_HOSTS,
            reserved_optout_words=["LEAVE"] * MAX_RESERVED_WORDS, reports_bot_flag=True,
            read_receipts=True, segment_chars=160, unicode_segment_chars=70,
        )
    )  # fmt: skip
    for bad in (
        {"max_body_chars": 0},
        {"max_body_chars": MAX_BODY_CHARS + 1},
        {"rooms": []},
        {"rooms": ["street"]},
        {"actions": ["buttons", "reactions", "buttons"]},
        {"max_attachments": MAX_ATTACHMENTS + 1},
        {"max_attachments": -1},
        {"fetch_hosts": ["h.example"] * (MAX_FETCH_HOSTS + 1)},
        {"fetch_hosts": ["https://h.example/x"]},
        {"fetch_hosts": ["H.example"]},
        {"reserved_optout_words": ["W"] * (MAX_RESERVED_WORDS + 1)},
        {"reserved_optout_words": ["TWO WORDS"]},
        {"reserved_optout_words": [""]},
        {"segment_chars": 0},
        {"max_body_chars": 160, "segment_chars": 161},
        {"max_body_chars": 70, "unicode_segment_chars": 71},
        {"max_attachments": 1},
        {"max_attachments": 1, "media_kinds": []},
        {"rooms": ["direct", "direct"]},
        {"rooms": ["room", "room"]},
        {"rate_limit": {"per": "bot", "max_per_second": 1}},
        {"rate_limit": {"per": "route", "max_per_second": 0}},
        {"address_kind": "email"},
    ):
        with pytest.raises(ValidationError):
            ChannelCapabilities(**caps(**bad))


# --- request -----------------------------------------------------------------------------------


def test_a_request_is_bounded() -> None:
    ChannelRequest("POST", "/x", tuple(("h", "v") for _ in range(32)), b"b" * MAX_REQUEST_BYTES)
    cases: list[tuple[str, str, Any, Any]] = [
        ("POST", "/x", tuple(("h", "v") for _ in range(33)), b""),
        ("POST", "/x", (), b"b" * (MAX_REQUEST_BYTES + 1)),
        ("", "/x", (), b""),
        ("M" * 17, "/x", (), b""),
        ("POST", "", (), b""),
        ("POST", "p" * (MAX_REF_CHARS + 1), (), b""),
        ("POST", "/x", (("n" * (MAX_HEADER_NAME_CHARS + 1), "v"),), b""),
        ("POST", "/x", (("", "v"),), b""),
        ("POST", "/x", (("h", "v" * (MAX_HEADER_VALUE_CHARS + 1)),), b""),
        ("POST", "/x", (("h", 1),), b""),
        ("POST", "/x", ((b"h", "v"),), b""),
        ("POST", "/x", (("h",),), b""),
        ("POST", "/x", (("h", "v", "w"),), b""),
        ("POST", "/x", ["h"], b""),
        ("POST", "/x", (), "text"),
        ("POST", "/x", (), None),
        ("POST", "/x", (), bytearray(b"x")),
    ]
    for method, path, headers, body in cases:
        with pytest.raises(ValueError):
            ChannelRequest(method, path, headers, body)
    ChannelRequest(
        "POST", "/x", (("n" * MAX_HEADER_NAME_CHARS, "v" * MAX_HEADER_VALUE_CHARS), ("h", "")), b""
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        ChannelRequest("POST", "/x", (), b"").body = b"x"  # type: ignore[misc]


# --- errors ------------------------------------------------------------------------------------


def test_the_error_set_is_closed_and_rooted() -> None:
    assert issubclass(SendFailed, ChannelError) and issubclass(RateLimited, ChannelError)
    assert issubclass(Blocked, ChannelError)
    subclasses = {c.__name__ for c in ChannelError.__subclasses__()}
    assert subclasses == {"SendFailed", "RateLimited", "Blocked"}
    assert SendFailed("carrier_down").reason == "carrier_down"
    assert SendFailed("a" * MAX_REASON_CHARS).reason == "a" * MAX_REASON_CHARS
    assert isinstance(Blocked(), ChannelError)


@pytest.mark.parametrize(
    "reason",
    [
        "", "a" * (MAX_REASON_CHARS + 1), "carrier down", "Invalid number: +14155550101 is ok?",
        "line\nbreak", "code\n", "caf\u00e9", "\u0661", "<html>", "a/b",
    ],
)  # fmt: skip
def test_a_send_failed_reason_is_a_code_never_free_text(reason: str) -> None:
    with pytest.raises(ValueError):
        SendFailed(reason)
    with pytest.raises(ValueError):
        SendFailed(None)  # type: ignore[arg-type]


def test_a_send_failed_reason_takes_the_error_code_shape() -> None:
    for ok in ("carrier_down", "E.30007", "err:21211", "a-b"):
        assert SendFailed(ok).reason == ok
        DeliveryStatus(
            adapter="fake-sms", provider_message_id="m", state="failed", at=NOW, error_code=ok
        )


def test_rate_limited_carries_retry_after_between_one_and_the_bound() -> None:
    assert RateLimited(1).retry_after_s == 1
    assert RateLimited(MAX_RETRY_AFTER_S).retry_after_s == MAX_RETRY_AFTER_S
    for bad in (0, -1, MAX_RETRY_AFTER_S + 1, True, 1.5):
        with pytest.raises(ValueError):
            RateLimited(bad)  # type: ignore[arg-type]


# --- protocol and replay id --------------------------------------------------------------------


class Plain:
    name = "plain-sms"
    capabilities = ChannelCapabilities(**caps())

    def send(self, message: OutboundMessage) -> SendReceipt:
        raise NotImplementedError

    def parse_inbound(self, request: ChannelRequest) -> InboundMessage | InboundInteraction | None:
        return None

    def parse_status(self, request: ChannelRequest) -> DeliveryStatus | None:
        return None


class Editing(Plain):
    capabilities = ChannelCapabilities(**caps(edit=True))

    def edit(self, receipt: SendReceipt, message: OutboundMessage) -> SendReceipt:
        return receipt


def test_the_protocols_and_supports_edit() -> None:
    assert isinstance(Plain(), ChannelAdapter) and not isinstance(object(), ChannelAdapter)
    assert isinstance(Editing(), EditableAdapter) and not isinstance(Plain(), EditableAdapter)
    assert supports_edit(Editing()) and not supports_edit(Plain())


def test_replay_id_has_the_adapter_colon_id_shape() -> None:
    assert replay_id("fake-sms", "SM123") == "fake-sms:SM123"
    assert replay_id("a", "b:c") == "a:b:c"
    assert replay_id("a" * MAX_ID_CHARS, "b" * MAX_ID_CHARS).count(":") == 1
    for adapter, pid in (
        ("", "x"),
        ("x", ""),
        ("a" * (MAX_ID_CHARS + 1), "x"),
        ("x", "p" * (MAX_ID_CHARS + 1)),
    ):
        with pytest.raises(ValueError):
            replay_id(adapter, pid)


# --- import fences -----------------------------------------------------------------------------

REPO = Path(__file__).resolve().parents[3]
CHANNELS = Path(str(types.__file__)).parent
FENCED = (
    "tl_api", "tl_web", "tl_cli", "tl_mcp", "tl_mod_", "tl_adapters", "sqlalchemy", "socket",
    "http", "urllib", "httpx", "requests",
)  # fmt: skip


def imported(path: Path) -> list[str]:
    names: list[str] = []
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names.append(node.module or "")
    return names


def test_the_channels_package_imports_no_web_cli_mcp_module_database_or_network_code() -> None:
    files = sorted(CHANNELS.glob("*.py"))
    assert {f.name for f in files} >= {"__init__.py", "types.py", "registry.py", "reserved.py"}
    for path in files:
        for name in imported(path):
            top = name.split(".")[0]
            if top == "sqlalchemy" and path.name in SQLALCHEMY_ALLOWED:
                continue
            assert not any(top == f or (f.endswith("_") and top.startswith(f)) for f in FENCED), (
                path.name,
                name,
            )


#: The one file of the top-level package allowed to import ``sqlalchemy``, and only it: S6a's
#: ``act.py`` re-reads ``cur_channel_binding`` (a module table core cannot import) in the unit of
#: work it is given. S6a's gate did not run this file. No other name is loosened.
SQLALCHEMY_ALLOWED = frozenset({"act.py"})


def test_only_act_py_of_the_top_level_channels_files_imports_sqlalchemy() -> None:
    importers = {
        path.name
        for path in CHANNELS.glob("*.py")
        if any(n.split(".")[0] == "sqlalchemy" for n in imported(path))
    }
    assert importers <= SQLALCHEMY_ALLOWED


def test_only_test_helpers_import_the_testkit_and_no_other_source_imports_them() -> None:
    """The testkit is not shipped. ``tl new-kit-module`` writes a module's ``KitCase`` to its
    ``testing.py``, so that one file name may import it (and assign's walk world); in return no
    other package source may import such a helper, by any spelling."""
    walk_world = REPO / "packages/tl-modules/assign/src/tl_mod_assign/walk_world.py"
    modules = list((REPO / "packages" / "tl-modules").glob("*/src"))
    roots = [p for p in (REPO / "packages").glob("*/src") if p.parent.name != "tl-testkit"]
    assert roots and modules
    allowed = {path for root in modules for path in root.glob("tl_mod_*/testing.py")} | {walk_world}
    sources = {path: root for root in [*roots, *modules] for path in root.rglob("*.py")}
    helpers = {p for p in sources if any(n.split(".")[0] == "tl_testkit" for n in imported(p))}
    assert walk_world in helpers
    assert helpers <= allowed, sorted(str(p) for p in helpers - allowed)
    dotted = {".".join(p.relative_to(sources[p]).with_suffix("").parts) for p in helpers}
    for path in sources.keys() - helpers:
        assert not dotted & imported_modules(path), path


def imported_modules(path: Path) -> set[str]:
    """Every module name ``path`` may import: ``from a import b`` counts as ``a`` and ``a.b``."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:  # a relative import, counted from the file's own package
                src = next(p for p in path.parents if p.name == "src")
                parts = path.relative_to(src).parts[: -node.level]
                base = ".".join([*parts, *([base] if base else [])])
            names |= {base, *(f"{base}.{a.name}" for a in node.names)}
    return names
