"""The conformance suite: both fakes pass every rule; each rule rejects a broken adapter (T02b)."""

from __future__ import annotations

import itertools
import re
from collections.abc import Callable
from typing import cast

import pytest
from tl_core.channels import (
    Address,
    ChannelRequest,
    InboundInteraction,
    InboundMessage,
    OutboundMessage,
    SendReceipt,
)
from tl_core.channels.registry import ChannelLoadError, load_channels
from tl_testkit.channels.conformance import (
    RULES,
    ChannelConformanceViolation,
    check_adapter_conformance,
    check_rule,
)
from tl_testkit.channels.fake_chat import FakeChat
from tl_testkit.channels.fake_sms import FakeSms
from tl_testkit.channels.harness import ScriptedAdapter

_FRESH_IDS = itertools.count(1)


class BadNameSms(FakeSms):
    name = "Bad_Name"


class WrongKindSms(FakeSms):
    def parse_inbound(self, request: ChannelRequest) -> InboundMessage | InboundInteraction | None:
        parsed = super().parse_inbound(request)
        if isinstance(parsed, InboundMessage):
            return parsed.model_copy(
                update={"sender": Address(kind="chat_user_id", value="u_1001")}
            )
        return parsed


class SwappedSenderSms(FakeSms):
    def parse_inbound(self, request: ChannelRequest) -> InboundMessage | InboundInteraction | None:
        parsed = super().parse_inbound(request)
        if isinstance(parsed, InboundMessage):
            return parsed.model_copy(
                update={"sender": Address(kind="phone_e164", value="+14165550102")}
            )
        return parsed


class NoLengthCheckSms(FakeSms):
    def send(self, message: OutboundMessage) -> SendReceipt:
        self.check_send(message)
        return self.record(message, 1)


class DropsRoomChat(FakeChat):
    def parse_inbound(self, request: ChannelRequest) -> InboundMessage | InboundInteraction | None:
        parsed = super().parse_inbound(request)
        if isinstance(parsed, InboundMessage) and parsed.room_id is not None:
            return parsed.model_copy(update={"room_id": None})
        return parsed


class FreshIdSms(FakeSms):
    def parse_inbound(self, request: ChannelRequest) -> InboundMessage | InboundInteraction | None:
        parsed = super().parse_inbound(request)
        if isinstance(parsed, InboundMessage):
            return parsed.model_copy(update={"provider_message_id": f"fresh-{next(_FRESH_IDS)}"})
        return parsed


class AlwaysHumanChat(FakeChat):
    def parse_inbound(self, request: ChannelRequest) -> InboundMessage | InboundInteraction | None:
        parsed = super().parse_inbound(request)
        if isinstance(parsed, InboundMessage):
            return parsed.model_copy(update={"sender_is_bot": False})
        return parsed


class RaisesOnEmptySms(FakeSms):
    def parse_inbound(self, request: ChannelRequest) -> InboundMessage | InboundInteraction | None:
        if request.body == b"":
            raise ValueError("empty body")
        return super().parse_inbound(request)


class BlockIgnoredSms(FakeSms):
    def check_send(self, message: OutboundMessage) -> None:
        if message.to is not None and message.to in self._blocked:
            return
        super().check_send(message)


class EditNewIdChat(FakeChat):
    def edit(self, receipt: SendReceipt, message: OutboundMessage) -> SendReceipt:
        result = super().edit(receipt, message)
        return result.model_copy(
            update={"provider_message_id": "moved-" + receipt.provider_message_id}
        )


class PressIsReactionChat(FakeChat):
    def parse_inbound(self, request: ChannelRequest) -> InboundMessage | InboundInteraction | None:
        parsed = super().parse_inbound(request)
        if isinstance(parsed, InboundInteraction) and parsed.kind == "button":
            return parsed.model_copy(update={"kind": "reaction"})
        return parsed


class DropsFirstWordSms(FakeSms):
    def parse_inbound(self, request: ChannelRequest) -> InboundMessage | InboundInteraction | None:
        parsed = super().parse_inbound(request)
        if isinstance(parsed, InboundMessage):
            return parsed.model_copy(update={"text": parsed.text.partition(" ")[2]})
        return parsed


@pytest.mark.parametrize("factory", [FakeSms, FakeChat], ids=["fake-sms", "fake-chat"])
def test_both_fakes_pass_every_rule(factory: Callable[[], ScriptedAdapter]) -> None:
    assert check_adapter_conformance(factory) == RULES


def test_rules_are_pinned() -> None:
    assert RULES == (
        "protocol",
        "address_kind",
        "bounds",
        "rooms_threads",
        "redelivery",
        "bot_flag",
        "parse_none",
        "send_errors",
        "edit",
        "actions",
        "optout",
    )


def test_unknown_rule_word_is_a_value_error() -> None:
    with pytest.raises(ValueError):
        check_rule(lambda: FakeSms(), "nope")


def test_violation_is_an_assertion_error() -> None:
    assert issubclass(ChannelConformanceViolation, AssertionError)


def test_registry_loads_both_fakes_with_the_dev_flag() -> None:
    loaded = load_channels(allow_fakes=True)
    assert "fake-sms" in loaded
    assert "fake-chat" in loaded


@pytest.mark.parametrize("name", ["fake-sms", "fake-chat"])
def test_loaded_fakes_pass_after_reset(name: str) -> None:
    adapter = cast("ScriptedAdapter", load_channels(allow_fakes=True)[name])

    def factory() -> ScriptedAdapter:
        adapter.reset()
        return adapter

    assert check_adapter_conformance(factory) == RULES


def test_registry_refuses_fakes_without_the_dev_flag() -> None:
    with pytest.raises(ChannelLoadError, match="fake-"):
        load_channels(allow_fakes=False)


# Each broken variant, its rule, and a fragment of the check it must fail. The fragment is unique
# to that check, so a violation from an unrelated call does not pass the test.
BROKEN: list[tuple[str, type[ScriptedAdapter], str]] = [
    ("protocol", BadNameSms, "name does not match"),
    ("address_kind", WrongKindSms, "the sender kind differs"),
    ("address_kind", SwappedSenderSms, "the sender is not the sample address"),
    ("bounds", NoLengthCheckSms, "over max_body_chars was accepted"),
    ("rooms_threads", DropsRoomChat, "did not keep its room id"),
    ("redelivery", FreshIdSms, "parsed twice gave two ids"),
    ("bot_flag", AlwaysHumanChat, "did not parse as a bot"),
    ("parse_none", RaisesOnEmptySms, "parse_inbound on 0 bytes at"),
    ("send_errors", BlockIgnoredSms, "a blocked address was accepted"),
    ("edit", EditNewIdChat, "changed the provider message id"),
    ("actions", PressIsReactionChat, "a button press did not parse"),
    ("optout", DropsFirstWordSms, "changed the text of a message"),
]


@pytest.mark.parametrize(
    ("rule", "broken", "fragment"),
    BROKEN,
    ids=[f"{rule}-{cls.__name__}" for rule, cls, _ in BROKEN],
)
def test_each_rule_rejects_its_broken_adapter(
    rule: str, broken: type[ScriptedAdapter], fragment: str
) -> None:
    with pytest.raises(ChannelConformanceViolation, match=re.escape(fragment)) as caught:
        check_rule(lambda: broken(), rule)
    assert str(caught.value).startswith("channel adapter ")
    assert f": {rule}: " in str(caught.value)
