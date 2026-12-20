"""The testkit inbox door (P2-FIELD-T12a): thin calls to merged code, no ledger, no network."""

from __future__ import annotations

import ast
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from tl_api.commands import TableCommandRunner
from tl_core.channels.inbound import Received
from tl_core.channels.notify.send import NoticeEnv
from tl_core.channels.stopwork import handle_confirm, handle_decline, handle_halt
from tl_core.channels.types import Address
from tl_mod_channel.optout import apply_opt_in, apply_opt_out
from tl_testkit.channels import inbox
from tl_testkit.channels.fake_chat import FakeChat
from tl_testkit.channels.fake_sms import FakeSms

PHONE = "+14165550101"
CHAT = "chat-user-7"
INBOX_SRC = Path(inbox.__file__)


def _noop_uow(*, readonly: bool = False) -> Any:
    raise AssertionError("no unit of work is opened by these tests")


def _notice() -> NoticeEnv:
    return NoticeEnv(adapters={}, clock=lambda: datetime(2026, 12, 20, tzinfo=UTC))


def test_receive_env_with_stopwork_sets_three_handlers() -> None:
    env = inbox.receive_env(_noop_uow, _notice())
    assert env.halt is handle_halt
    assert env.confirm is handle_confirm
    assert env.decline is handle_decline
    assert isinstance(env.runner, TableCommandRunner)
    assert env.opt_out is apply_opt_out
    assert env.opt_in is apply_opt_in


def test_receive_env_without_stopwork_sets_none() -> None:
    env = inbox.receive_env(_noop_uow, _notice(), stopwork=False)
    assert env.halt is None
    assert env.confirm is None
    assert env.decline is None
    assert env.opt_out is apply_opt_out
    assert env.opt_in is apply_opt_in


def test_message_request_sms_parses_back_to_the_text_and_sender() -> None:
    fake = FakeSms()
    req = inbox.message_request(fake, PHONE, "STOP")
    parsed = fake.parse_inbound(req)
    assert parsed is not None
    assert parsed.text == "STOP"  # type: ignore[union-attr]
    assert parsed.sender.value == PHONE  # type: ignore[union-attr]
    assert parsed.sender.kind == "phone_e164"  # type: ignore[union-attr]


def test_message_request_chat_uses_chat_user_id_kind() -> None:
    fake = FakeChat()
    req = inbox.message_request(fake, CHAT, "HALT area 3")
    parsed = fake.parse_inbound(req)
    assert parsed is not None
    assert parsed.sender == Address(kind="chat_user_id", value=CHAT)  # type: ignore[union-attr]
    assert parsed.text == "HALT area 3"  # type: ignore[union-attr]


def test_message_request_repeats_a_given_provider_message_id() -> None:
    fake = FakeSms()
    first = fake.parse_inbound(inbox.message_request(fake, PHONE, "hi", provider_message_id="p-9"))
    again = fake.parse_inbound(inbox.message_request(fake, PHONE, "hi", provider_message_id="p-9"))
    assert first is not None and again is not None
    assert first.provider_message_id == "p-9"  # type: ignore[union-attr]
    assert again.provider_message_id == "p-9"  # type: ignore[union-attr]


def test_press_request_parses_to_the_action_and_message_ref() -> None:
    fake = FakeChat()
    req = inbox.press_request(fake, CHAT, "m-4", "confirm")
    parsed = fake.parse_inbound(req)
    assert parsed is not None
    assert parsed.action_id == "confirm"  # type: ignore[union-attr]
    assert parsed.message_ref == "m-4"  # type: ignore[union-attr]
    assert parsed.sender == Address(kind="chat_user_id", value=CHAT)  # type: ignore[union-attr]


def test_deliver_passes_arguments_through_and_returns_the_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[tuple[Any, ...]] = []

    def fake_receive(env: Any, adapter: str, request: Any) -> Received:
        seen.append((env, adapter, request))
        return Received.KILLED

    monkeypatch.setattr(inbox, "receive", fake_receive)
    env = inbox.receive_env(_noop_uow, _notice(), stopwork=False)
    req = inbox.message_request(FakeSms(), PHONE, "STOP")
    answer = inbox.deliver(env, "fake-sms", req)
    assert answer is Received.KILLED
    assert seen == [(env, "fake-sms", req)]
    assert seen[0][0] is env
    assert seen[0][2] is req


def test_inbox_imports_only_sanctioned_modules() -> None:
    tree = ast.parse(INBOX_SRC.read_text(encoding="utf-8"))
    banned = ("dev", "tl_web", "tl_api.routes", "tl_cli", "tl_mcp")
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.append(node.module)
    assert names, "the scan found no imports"
    for name in names:
        for bad in banned:
            assert not (name == bad or name.startswith(bad + ".")), name
    assert "tl_api.commands" in names
