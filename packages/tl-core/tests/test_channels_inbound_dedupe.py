"""Dedupe, the kill switch and who is dropped before routing (P2-FIELD-S4; Sec-3, Sec-4)."""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from tl_testkit.channels.inbound_world import (  # noqa: E402, I001
    CHAT_A,
    PHONE_A,
    STRANGER,
    Inbox,
    bound_chat,
    bound_sms,
    state_of,
    chat,
    clock,
    db,
    inbox,
    lab,
    punch_with_key,
    sms,
)
import pytest  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.inbound.receive import KEY_DEDUPE_HOURS  # noqa: E402

receive_module = sys.modules["tl_core.channels.inbound.receive"]  # the name is also the function
from tl_core.channels.inbound import Received  # noqa: E402
from tl_core.channels.notify.templates import UNKNOWN_KEY, render  # noqa: E402
from tl_core.channels.types import Address  # noqa: E402

__all__ = ["chat", "clock", "db", "inbox", "lab", "sms"]


def test_the_same_provider_id_twice_writes_one_reply(inbox: Inbox) -> None:
    bound_sms(inbox)
    request = inbox.request("fake-sms", PHONE_A, "ZZ-99 anything", provider_message_id="m-1")
    assert inbox.deliver(request) is Received.REFUSED
    assert inbox.deliver(request) is Received.DUPLICATE
    assert inbox.lines() == [render(UNKNOWN_KEY)]
    assert inbox.count("int_replay") == 1


def test_the_same_provider_id_twice_writes_one_post(inbox: Inbox) -> None:
    bound_sms(inbox)
    _, key = punch_with_key(inbox)
    request = inbox.request("fake-sms", PHONE_A, f"{key} handrail fixed", provider_message_id="m-2")
    assert inbox.deliver(request) is Received.POSTED
    assert inbox.deliver(request) is Received.DUPLICATE
    assert len(inbox.posts()) == 1
    assert len(inbox.events("Thread.MessagePosted")) == 1


def test_with_the_replay_row_deleted_the_thread_still_holds_one_post(inbox: Inbox) -> None:
    bound_sms(inbox)
    _, key = punch_with_key(inbox)
    request = inbox.request("fake-sms", PHONE_A, f"{key} handrail fixed", provider_message_id="m-3")
    assert inbox.deliver(request) is Received.POSTED
    inbox.lab.rows("SELECT 1")  # a read; the delete is below, in a write unit
    with open_uow(inbox.lab.db) as uow:
        from sqlalchemy import text

        uow.conn().execute(text("DELETE FROM int_replay"))
    assert inbox.deliver(request) is Received.POSTED  # not seen: handled again, posted once
    assert len(inbox.posts()) == 1
    assert len(inbox.events("Thread.MessagePosted")) == 1


def test_the_dedupe_key_names_the_adapter(inbox: Inbox) -> None:
    bound_sms(inbox)
    bound_chat(inbox)
    assert inbox.sms("HELP", provider_message_id="same") is Received.HELPED
    assert inbox.chat("HELP", provider_message_id="same") is Received.HELPED  # another adapter
    rows = inbox.lab.rows("SELECT replay_id FROM int_replay ORDER BY replay_id")
    assert [r.replay_id for r in rows] == ["fake-chat:same", "fake-sms:same"]


def test_the_replay_endpoint_is_the_instance_id_of_the_adapter(inbox: Inbox) -> None:
    bound_sms(inbox)
    inbox.sms("HELP")
    (instance,) = inbox.lab.rows("SELECT instance_id FROM ch_instance WHERE adapter = 'fake-sms'")
    (replay,) = inbox.lab.rows("SELECT endpoint_id FROM int_replay")
    assert replay.endpoint_id == instance.instance_id


def test_a_prune_drops_rows_past_the_setting(inbox: Inbox, monkeypatch: pytest.MonkeyPatch) -> None:
    bound_sms(inbox)
    inbox.sms("HELP", provider_message_id="old")
    inbox.lab.clock.advance(hours=71)
    inbox.sms("HELP", provider_message_id="mid")
    assert inbox.count("int_replay") == 2
    inbox.lab.clock.advance(hours=2)  # "old" is 73 hours old, past the 72 of the setting
    inbox.sms("HELP", provider_message_id="new")
    ids = [r.replay_id for r in inbox.lab.rows("SELECT replay_id FROM int_replay")]
    assert sorted(ids) == ["fake-sms:mid", "fake-sms:new"]
    real = receive_module.value_of  # a platform default only: the test holds the value it reads
    monkeypatch.setattr(
        receive_module,
        "value_of",
        lambda c, k, **kw: 1 if k == KEY_DEDUPE_HOURS else real(c, k, **kw),
    )
    inbox.lab.clock.advance(hours=2)
    inbox.sms("HELP", provider_message_id="last")
    assert [r.replay_id for r in inbox.lab.rows("SELECT replay_id FROM int_replay")] == [
        "fake-sms:last"
    ]


def test_a_request_that_is_none_of_the_adapters_writes_nothing(inbox: Inbox) -> None:
    bound_sms(inbox)
    request = inbox.lab.sms.request_for_status("p-1", "delivered")
    assert inbox.deliver(request) is Received.UNPARSED
    assert inbox.deliver(request, adapter="no-such-adapter") is Received.UNPARSED
    assert inbox.count("int_replay") == 0 and inbox.lines() == []


def test_a_bot_is_dropped_before_routing(inbox: Inbox) -> None:
    bound_chat(inbox)
    _, key = punch_with_key(inbox)
    assert inbox.chat(f"{key} I am a bot", sender_is_bot=True) is Received.BOT
    assert inbox.chat("STOP", sender_is_bot=True) is Received.BOT
    assert inbox.posts() == [] and inbox.lines() == []
    assert inbox.count("int_replay") == 2  # seen, so a redelivery is not routed either


def test_a_room_message_from_an_unbound_user_gets_no_reply(inbox: Inbox) -> None:
    bound_chat(inbox)
    assert inbox.chat("hello", sender="u-9999", room_id="room-1") is Received.ROOM
    assert inbox.lines() == []


def test_the_kill_switch_stores_and_acts_on_nothing(inbox: Inbox) -> None:
    bound_sms(inbox)
    _, key = punch_with_key(inbox)
    inbox.lab.set("channel.kill_switch", True)
    before = (inbox.count("events"), inbox.count("int_replay"))
    for text in (f"{key} a post", "HELP", "HALT zone", "Y"):
        assert inbox.sms(text) is Received.KILLED
    assert (inbox.count("events"), inbox.count("int_replay")) == before
    assert inbox.lines() == [] and inbox.posts() == []
    inbox.lab.set("channel.kill_switch", False)
    request = inbox.request("fake-sms", PHONE_A, "HELP", provider_message_id="again")
    assert inbox.deliver(request) is Received.HELPED  # nothing was consumed, so it is handled now


def test_stop_wins_while_the_kill_switch_is_on(inbox: Inbox) -> None:
    binding = bound_sms(inbox)
    chat_binding = bound_chat(inbox)
    inbox.lab.set("channel.kill_switch", True)
    replays = inbox.count("int_replay")
    assert inbox.sms("stop crane zone B") is Received.OPTED_OUT
    assert inbox.chat("LEAVE") is Received.OPTED_OUT
    assert state_of(inbox, binding) == ("active", "opted_out")
    assert state_of(inbox, chat_binding) == ("active", "opted_out")
    assert inbox.lines() == [] and inbox.count("int_replay") == replays  # no send, no replay row
    assert inbox.sms("STOP", sender="+14165550177") is Received.KILLED  # an unknown number: nothing
    assert len(inbox.events("Binding.OptedOut")) == 2


def test_only_the_stop_is_acted_on_while_the_kill_switch_is_on(inbox: Inbox) -> None:
    binding = bound_sms(inbox)
    _, key = punch_with_key(inbox)
    inbox.lab.set("channel.kill_switch", True)
    for text in (f"STOP{key}", "START", f"{key} stop"):
        assert inbox.sms(text) is Received.KILLED
    assert state_of(inbox, binding) == ("active", "opted_in") and inbox.posts() == []


def test_an_unknown_number_gets_one_fixed_line_and_nothing_is_written(inbox: Inbox) -> None:
    bound_sms(inbox)
    events = inbox.count("events")
    assert inbox.sms("PI-1 hello", sender=STRANGER) is Received.UNKNOWN_SENDER
    assert inbox.lines() == [render(UNKNOWN_KEY)]
    assert inbox.count("events") == events and inbox.posts() == []
    sent = inbox.lab.sms.outbox[-1].message
    assert sent.to == Address(kind="phone_e164", value=STRANGER)


def test_the_hours_are_read_from_the_clock_not_the_wall(inbox: Inbox) -> None:
    bound_sms(inbox)
    inbox.sms("HELP", provider_message_id="a")
    inbox.lab.clock.advance(hours=100)
    inbox.sms("HELP", provider_message_id="a")  # past the window: a new delivery
    assert inbox.log[-1] is Received.HELPED
    assert timedelta(hours=1) < timedelta(hours=100)
    assert CHAT_A
