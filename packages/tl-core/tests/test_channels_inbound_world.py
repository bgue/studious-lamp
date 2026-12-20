"""The world of the inbound tests (P2-FIELD-S4): the notifier's lab, plus a way to text it.

Other ``test_channels_inbound_*`` files import the fixtures and helpers from here. The clock moves
only when a test says so; nothing reads the wall clock and nothing opens a network.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from test_channels_notify_world import (  # noqa: E402, I001
    CHAT_A,
    CHAT_B,
    SMS_A,
    SMS_B,
    Clock,
    Lab,
    chat,
    clock,
    db,
    key_of,
    lab,
    sms,
)
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.inbound import Received, ReceiveEnv, receive  # noqa: E402
from tl_core.channels.types import Address, ChannelRequest  # noqa: E402
from tl_core.uow import UnitOfWork  # noqa: E402
from tl_mod_channel.handlers.common import use_services  # noqa: E402
from tl_mod_channel.optout import apply_opt_in, apply_opt_out  # noqa: E402

__all__ = [
    "CHAT_A",
    "CHAT_B",
    "SMS_A",
    "SMS_B",
    "Clock",
    "Lab",
    "chat",
    "clock",
    "db",
    "lab",
    "sms",
]

PHONE_A = "+14165550101"
PHONE_B = "+14165550102"
STRANGER = "+14165550199"
FAKES = {"fake-sms": "sms", "fake-chat": "chat"}


class NoRunner:
    """A command runner that knows no command (the thread post has its own)."""

    def model_of(self, command_type: str) -> None:
        return None

    def access_of(self, command_type: str) -> None:
        return None

    def run(self, uow: UnitOfWork, command: Any) -> Any:
        raise KeyError(type(command).__name__)


@dataclass
class Calls:
    """What a recording handler saw."""

    seen: list[Any] = field(default_factory=lambda: [])

    def __call__(self, uow: UnitOfWork, ctx: Any, parsed: Any) -> Any:
        self.seen.append((ctx, parsed))
        from tl_core.channels.notify.reply import Sent

        return Sent("help", False)


@dataclass
class Inbox:
    """Text the lab as a person would: build the fake's request, call ``receive``."""

    lab: Lab
    log: list[Received] = field(default_factory=lambda: [])

    def env(self, **more: Any) -> ReceiveEnv:
        def open_(**kw: Any) -> Any:
            return open_uow(self.lab.db, **kw)

        parts: dict[str, Any] = {
            "open_uow": open_,
            "notice": self.lab.env(),
            "runner": NoRunner(),
            "opt_out": apply_opt_out,
            "opt_in": apply_opt_in,
            **more,
        }
        return ReceiveEnv(**parts)

    def request(self, adapter: str, sender: str, text: str, **kw: Any) -> ChannelRequest:
        fake = self.lab.sms if adapter == "fake-sms" else self.lab.chat
        kind = "phone_e164" if adapter == "fake-sms" else "chat_user_id"
        return fake.request_for_message(Address(kind=kind, value=sender), text, **kw)  # type: ignore[arg-type]

    def deliver(self, request: ChannelRequest, adapter: str = "fake-sms", **more: Any) -> Received:
        with use_services(clock=self.lab.clock):
            done = receive(self.env(**more), adapter, request)
        self.log.append(done)
        return done

    def sms(self, text: str, sender: str = PHONE_A, **kw: Any) -> Received:
        handlers = kw.pop("handlers", {})
        return self.deliver(self.request("fake-sms", sender, text, **kw), "fake-sms", **handlers)

    def chat(self, text: str, sender: str = CHAT_A, **kw: Any) -> Received:
        handlers = kw.pop("handlers", {})
        return self.deliver(self.request("fake-chat", sender, text, **kw), "fake-chat", **handlers)

    def press(
        self, action_id: str, ref: str = "m-1", sender: str = CHAT_A, **handlers: Any
    ) -> Received:
        fake = self.lab.chat
        req = fake.request_for_press(Address(kind="chat_user_id", value=sender), ref, action_id)
        return self.deliver(req, "fake-chat", **handlers)

    # --- reading back ------------------------------------------------------------------------

    def lines(self, adapter: Any = None) -> list[str]:
        """Every body the fakes were handed, oldest first (SMS then chat)."""
        out = [s.message.body for s in self.lab.sms.outbox]
        return out + [s.message.body for s in self.lab.chat.outbox]

    def posts(self) -> list[Any]:
        return self.lab.rows(
            "SELECT message_id, record_id, author, kind, body, via, binding_id "
            "FROM cur_thread_message ORDER BY seq, message_id"
        )

    def events(self, event_type: str) -> list[Any]:
        return self.lab.rows(
            "SELECT payload, actor, source, correlation_id FROM events WHERE event_type = :t "
            "ORDER BY seq",
            t=event_type,
        )

    def count(self, table: str) -> int:
        return int(self.lab.rows(f"SELECT COUNT(*) AS n FROM {table}")[0].n)

    def enable_threads(self, *types: str) -> None:
        self.lab.set("threads.enabled", True)
        self.lab.set("threads.enabled_types", list(types or ("quality.PunchItem",)))


@pytest.fixture
def inbox(lab: Lab) -> Inbox:
    return Inbox(lab)


def bound_sms(inbox: Inbox, who: str = "rgarcia", address: str = SMS_A) -> str:
    """A bound, opted-in person on the fake SMS: the binding id."""
    return inbox.lab.bind(who, inbox.lab.sms, address)


def bound_chat(inbox: Inbox, who: str = "pnair", address: str = CHAT_A) -> str:
    return inbox.lab.bind(who, inbox.lab.chat, address)


def state_of(inbox: Inbox, binding_id: str) -> tuple[str, str]:
    row = inbox.lab.rows(
        "SELECT state, consent FROM cur_channel_binding WHERE id = :i", i=binding_id
    )[0]
    return str(row.state), str(row.consent)


def punch_with_key(inbox: Inbox, assignee: str | None = None) -> tuple[str, str]:
    """A punch item (id, key); threads are switched on for the type."""
    inbox.enable_threads()
    record = inbox.lab.punch(assignee)
    return record, key_of(inbox.lab, record)


__all__ += [
    "Calls",
    "Inbox",
    "NoRunner",
    "bound_chat",
    "bound_sms",
    "inbox",
    "punch_with_key",
    "state_of",
]
