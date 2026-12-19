"""The scripted base of the fake channel adapters (P2-FIELD-T02a): ids, clock, scripts, blocks."""

from __future__ import annotations

import ast
from datetime import UTC, datetime
from pathlib import Path

import pytest
import tl_testkit.channels.harness as harness
import tl_testkit.channels.scripted as scripted
from tl_core.channels import (
    Address,
    Blocked,
    ChannelCapabilities,
    ChannelRequest,
    DeliveryStatus,
    InboundInteraction,
    InboundMessage,
    OutboundMessage,
    RateLimited,
    SendFailed,
    SendReceipt,
)
from tl_testkit.channels.scripted import ScriptedBase

ALICE = Address(kind="phone_e164", value="+447700900001")
BOB = Address(kind="phone_e164", value="+447700900002")


def msg(to: Address = ALICE, body: str = "hello") -> OutboundMessage:
    return OutboundMessage(to=to, body=body)


class Dummy(ScriptedBase):
    name = "dummy"
    capabilities = ChannelCapabilities(
        address_kind="phone_e164", rooms=("direct",), max_body_chars=160
    )

    def send(self, message: OutboundMessage) -> SendReceipt:
        self.check_send(message)
        return self.record(message, 1)

    def parse_inbound(self, request: ChannelRequest) -> InboundMessage | InboundInteraction | None:
        return None

    def parse_status(self, request: ChannelRequest) -> DeliveryStatus | None:
        return None


def test_ids_count_from_one_and_restart_after_reset() -> None:
    dummy = Dummy(adapter_name="dummy")
    assert dummy.send(msg()).provider_message_id == "dummy-000001"
    assert dummy.send(msg()).provider_message_id == "dummy-000002"
    dummy.reset()
    assert dummy.send(msg()).provider_message_id == "dummy-000001"


def test_default_clock_is_aware_one_second_apart_and_restarts() -> None:
    dummy = Dummy(adapter_name="dummy")
    first = dummy.send(msg()).at
    second = dummy.send(msg()).at
    assert first == datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)
    assert first.tzinfo is not None
    assert (second - first).total_seconds() == 1
    dummy.reset()
    assert dummy.send(msg()).at == datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)


def test_injected_clock_is_used_as_given() -> None:
    fixed = datetime(2030, 6, 1, 12, 0, tzinfo=UTC)
    dummy = Dummy(adapter_name="dummy", clock=lambda: fixed)
    assert dummy.send(msg()).at == fixed
    assert dummy.send(msg()).at == fixed


def test_fail_next_fails_two_sends_then_passes() -> None:
    dummy = Dummy(adapter_name="dummy")
    dummy.fail_next("x", 2)
    with pytest.raises(SendFailed) as first:
        dummy.send(msg())
    assert first.value.reason == "x"
    with pytest.raises(SendFailed):
        dummy.send(msg())
    dummy.send(msg())
    assert len(dummy.outbox) == 1


def test_failed_send_leaves_no_outbox_entry() -> None:
    dummy = Dummy(adapter_name="dummy")
    dummy.fail_next("x")
    with pytest.raises(SendFailed):
        dummy.send(msg())
    assert dummy.outbox == []


@pytest.mark.parametrize("reason", ["has space", "", "x" * 65])
def test_fail_next_refuses_a_bad_reason(reason: str) -> None:
    dummy = Dummy(adapter_name="dummy")
    with pytest.raises(ValueError):
        dummy.fail_next(reason)


def test_fail_next_refuses_count_below_one() -> None:
    dummy = Dummy(adapter_name="dummy")
    with pytest.raises(ValueError):
        dummy.fail_next("x", 0)


def test_rate_limit_raises_once_with_the_value() -> None:
    dummy = Dummy(adapter_name="dummy")
    dummy.rate_limit(5, 1)
    with pytest.raises(RateLimited) as limited:
        dummy.send(msg())
    assert limited.value.retry_after_s == 5
    dummy.send(msg())
    assert len(dummy.outbox) == 1


@pytest.mark.parametrize("value", [0, 3601])
def test_rate_limit_refuses_an_out_of_range_value(value: int) -> None:
    dummy = Dummy(adapter_name="dummy")
    with pytest.raises(ValueError):
        dummy.rate_limit(value)


def test_block_applies_only_to_its_address_until_unblocked() -> None:
    dummy = Dummy(adapter_name="dummy")
    dummy.block(ALICE)
    with pytest.raises(Blocked):
        dummy.send(msg(ALICE))
    with pytest.raises(Blocked):
        dummy.send(msg(ALICE))
    dummy.send(msg(BOB))
    dummy.unblock(ALICE)
    dummy.send(msg(ALICE))
    assert len(dummy.outbox) == 2


def test_block_outranks_a_pending_rate_limit_and_failure() -> None:
    dummy = Dummy(adapter_name="dummy")
    dummy.block(ALICE)
    dummy.rate_limit(5)
    dummy.fail_next("x")
    with pytest.raises(Blocked):
        dummy.send(msg(ALICE))
    dummy.unblock(ALICE)
    with pytest.raises(RateLimited):
        dummy.send(msg(ALICE))
    with pytest.raises(SendFailed):
        dummy.send(msg(ALICE))


def test_rate_limit_is_raised_before_failure() -> None:
    dummy = Dummy(adapter_name="dummy")
    dummy.fail_next("x")
    dummy.rate_limit(7)
    with pytest.raises(RateLimited):
        dummy.send(msg())
    with pytest.raises(SendFailed):
        dummy.send(msg())


def test_reset_clears_outbox_scripts_and_blocks() -> None:
    dummy = Dummy(adapter_name="dummy")
    dummy.send(msg(BOB))
    dummy.fail_next("x")
    dummy.rate_limit(5)
    dummy.block(ALICE)
    dummy.reset()
    assert dummy.outbox == []
    dummy.send(msg(ALICE))
    assert len(dummy.outbox) == 1


def _module_ast(path: str | None) -> ast.Module:
    assert path is not None
    return ast.parse(Path(path).read_text(encoding="utf-8"))


def test_harness_declares_exactly_the_pinned_names() -> None:
    tree = _module_ast(harness.__file__)
    declared = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
    assert declared == {"OutboxEntry", "ScriptedAdapter", "ScriptedChat"}


def test_scripted_imports_no_network_or_clock_module() -> None:
    tree = _module_ast(scripted.__file__)
    banned = {"socket", "http", "urllib", "time", "random"}
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert imported.isdisjoint(banned)
