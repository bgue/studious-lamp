"""A number shared by two accounts is one phone: STOP and START act on every binding on it
(P2-FIELD-fx3 F1; Sec-5, Sec-9). Also the lost key warning (F7)."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.inbound import ACTION_STOP, Received  # noqa: E402
from tl_core.channels.inbound.lines import START_CONFIRM, text_of  # noqa: E402
from tl_core.channels.notify.templates import OPTOUT_CONFIRM, UNKNOWN_KEY, render  # noqa: E402
from tl_testkit.channels.inbound_world import (  # noqa: E402, I001
    CHAT_A,
    PHONE_A,
    SMS_A,
    Inbox,
    bound_chat,
    bound_sms,
    chat,
    clock,
    db,
    inbox,
    lab,
    sms,
    state_of,
)
from tl_testkit.channels.notify_world import notify  # noqa: E402

__all__ = ["chat", "clock", "db", "inbox", "lab", "sms"]


def shared(inbox: Inbox) -> tuple[str, str]:
    """rgarcia holds the phone (active); pnair proved it too (notices only, opted in)."""
    first = bound_sms(inbox, "rgarcia", SMS_A)
    second = inbox.lab.bind("pnair", inbox.lab.sms, SMS_A)
    assert state_of(inbox, second) == ("notices_only", "opted_in")
    return first, second


def optout_actors(inbox: Inbox) -> list[str]:
    return sorted(e.actor for e in inbox.events("Binding.OptedOut"))


def test_a_stop_from_a_shared_number_opts_out_both_with_one_confirmation(inbox: Inbox) -> None:
    first, second = shared(inbox)
    inbox.lab.sms.outbox.clear()
    assert inbox.sms("STOP") is Received.OPTED_OUT
    assert state_of(inbox, first) == ("active", "opted_out")
    assert state_of(inbox, second) == ("notices_only", "opted_out")
    assert inbox.lines() == [render(OPTOUT_CONFIRM)]  # sent once, not once per account
    assert optout_actors(inbox) == ["user:pnair", "user:rgarcia"]  # one event per binding
    assert {json.loads(e.payload)["reason"] for e in inbox.events("Binding.OptedOut")} == {"word"}
    # a second STOP from the same number: a quiet no-op, nothing left to silence
    events = inbox.count("events")
    assert inbox.sms("STOP") is Received.DROPPED
    assert inbox.lines() == [render(OPTOUT_CONFIRM)] and inbox.count("events") == events


def test_a_stop_reaches_a_binding_that_was_proved_after_the_first_stop(inbox: Inbox) -> None:
    first = bound_sms(inbox, "rgarcia", SMS_A)
    assert inbox.sms("STOP") is Received.OPTED_OUT
    second = inbox.lab.bind("pnair", inbox.lab.sms, SMS_A)  # proves later, opted in
    assert state_of(inbox, first)[1] == "opted_out" and state_of(inbox, second)[1] == "opted_in"
    inbox.lab.sms.outbox.clear()
    assert inbox.sms("STOP") is Received.OPTED_OUT  # not a silent drop: B was still opted in
    assert state_of(inbox, second)[1] == "opted_out"
    assert inbox.lines() == [render(OPTOUT_CONFIRM)]
    assert optout_actors(inbox) == ["user:pnair", "user:rgarcia"]
    assert inbox.sms("STOP") is Received.DROPPED


def test_start_from_a_shared_number_reverses_both(inbox: Inbox) -> None:
    first, second = shared(inbox)
    assert inbox.sms("STOP") is Received.OPTED_OUT
    inbox.lab.sms.outbox.clear()
    assert inbox.sms("START") is Received.STARTED
    assert state_of(inbox, first) == ("active", "opted_in")
    assert state_of(inbox, second) == ("notices_only", "opted_in")
    assert inbox.lines() == [text_of(START_CONFIRM)]
    assert len(inbox.events("Binding.OptedIn")) == 4  # two proofs, two STARTs
    assert inbox.sms("START") is Received.DROPPED
    assert inbox.lines() == [text_of(START_CONFIRM)]


def test_start_reaches_a_binding_still_opted_out_when_the_other_is_in(inbox: Inbox) -> None:
    first, second = shared(inbox)
    inbox.sms("STOP")
    from tl_mod_channel.optout import apply_opt_in

    seen: list[str] = []

    def opt_in(uow, binding_id, by):  # type: ignore[no-untyped-def]
        seen.append(binding_id)
        return apply_opt_in(uow, binding_id, by)

    assert inbox.sms("START", handlers={"opt_in": opt_in}) is Received.STARTED
    assert sorted(seen) == sorted([first, second])


@pytest.mark.parametrize("klass", ["blocking", "safety"])
def test_nobody_on_the_shared_number_is_texted_after_a_stop(inbox: Inbox, klass: str) -> None:
    shared(inbox)
    item = inbox.lab.punch(None)
    assert notify(inbox.lab, item, "user:pnair", klass).route == "sms"  # before: reachable
    inbox.sms("STOP")
    inbox.lab.sms.outbox.clear()
    for who in ("user:rgarcia", "user:pnair"):  # safety included: stop wins
        route = notify(inbox.lab, item, who, klass)
        assert (route.route, route.reason) == ("feed_only", "opted_out")
    assert inbox.lab.sms.outbox == []


def test_a_stop_from_a_stranger_is_still_the_unknown_line(inbox: Inbox) -> None:
    first, second = shared(inbox)
    inbox.lab.sms.outbox.clear()
    assert inbox.sms("STOP", sender="+14165550177") is Received.UNKNOWN_SENDER
    assert inbox.lines() == [render(UNKNOWN_KEY)]
    assert state_of(inbox, first)[1] == state_of(inbox, second)[1] == "opted_in"
    assert inbox.events("Binding.OptedOut") == []


def test_a_stop_from_two_active_bindings_on_one_number_still_silences_both(inbox: Inbox) -> None:
    first, second = shared(inbox)
    with open_uow(inbox.lab.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_channel_binding SET state = 'active' WHERE id = :i"), {"i": second}
        )
    assert inbox.sms("STOP") is Received.OPTED_OUT  # ambiguous as a person, not as a phone
    assert state_of(inbox, first)[1] == state_of(inbox, second)[1] == "opted_out"


def test_a_press_stop_on_a_shared_chat_address_opts_out_both(inbox: Inbox) -> None:
    first = bound_chat(inbox, "pnair", CHAT_A)
    second = inbox.lab.bind("rgarcia", inbox.lab.chat, CHAT_A)
    inbox.lab.chat.outbox.clear()
    assert inbox.press(ACTION_STOP) is Received.OPTED_OUT
    assert state_of(inbox, first)[1] == state_of(inbox, second)[1] == "opted_out"
    assert {json.loads(e.payload)["reason"] for e in inbox.events("Binding.OptedOut")} == {"press"}
    assert inbox.lines() == [render(OPTOUT_CONFIRM)]
    assert inbox.press(ACTION_STOP) is Received.DROPPED


def test_stop_wins_for_every_binding_while_the_kill_switch_is_on(inbox: Inbox) -> None:
    first, second = shared(inbox)
    inbox.lab.set("channel.kill_switch", True)
    inbox.lab.sms.outbox.clear()
    assert inbox.sms("STOP") is Received.OPTED_OUT
    assert state_of(inbox, first)[1] == state_of(inbox, second)[1] == "opted_out"
    assert inbox.lines() == []  # no send while the switch is on
    assert inbox.sms("START") is Received.KILLED


def test_a_lost_key_warns_once_per_text_and_keeps_the_unknown_line(
    inbox: Inbox, caplog: pytest.LogCaptureFixture
) -> None:
    binding = bound_sms(inbox)
    with open_uow(inbox.lab.db) as uow:
        uow.conn().execute(text("UPDATE cur_channel_binding SET hash_key_id = 7 WHERE 1 = 1"))
    inbox.lab.sms.outbox.clear()
    with caplog.at_level(logging.WARNING, logger="tl_core.channels.inbound.sender"):
        assert inbox.sms("HELP") is Received.UNKNOWN_SENDER
        assert inbox.sms("STOP") is Received.UNKNOWN_SENDER
    warned = [r for r in caplog.records if r.name == "tl_core.channels.inbound.sender"]
    assert len(warned) == 2  # one per text, though STOP looks the address up twice
    assert all("no live hash key" in r.getMessage() for r in warned)
    assert all(PHONE_A not in r.getMessage() for r in warned)
    assert state_of(inbox, binding)[1] == "opted_in"  # the safe behaviour: nothing is guessed


def test_no_binding_at_all_is_no_warning(inbox: Inbox, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="tl_core.channels.inbound.sender"):
        assert inbox.sms("STOP") is Received.UNKNOWN_SENDER
    assert caplog.records == []


def block(inbox: Inbox, binding_id: str, account: str) -> None:
    """A provider block: an opt-out with the reason ``blocked`` (the notice path writes this)."""
    from tl_core.channels.inbound.handlers import By
    from tl_mod_channel.handlers.common import use_services
    from tl_mod_channel.optout import apply_opt_out

    with use_services(clock=inbox.lab.clock), open_uow(inbox.lab.db) as uow:
        assert apply_opt_out(uow, binding_id, "blocked", By(account, "test", "test")).changed


def reasons(inbox: Inbox) -> list[str]:
    return [json.loads(e.payload)["reason"] for e in inbox.events("Binding.OptedOut")]


def test_start_does_not_undo_a_web_or_a_blocked_opt_out(inbox: Inbox) -> None:
    first, second = shared(inbox)
    inbox.lab.command("rgarcia", "OptOut")  # a signed-in choice (reason web)
    block(inbox, second, "user:pnair")  # the provider says the phone is blocked
    assert sorted(reasons(inbox)) == ["blocked", "web"]
    inbox.lab.sms.outbox.clear()
    optins = len(inbox.events("Binding.OptedIn"))
    assert inbox.sms("START") is Received.DROPPED  # nothing a STOP did: nothing to undo
    assert state_of(inbox, first)[1] == state_of(inbox, second)[1] == "opted_out"
    assert inbox.lines() == [] and len(inbox.events("Binding.OptedIn")) == optins


def test_start_reverses_the_word_opt_out_and_leaves_the_web_one(inbox: Inbox) -> None:
    first, second = shared(inbox)
    inbox.lab.command("rgarcia", "OptOut")  # web
    assert inbox.sms("STOP") is Received.OPTED_OUT  # only pnair's binding changes (reason word)
    assert sorted(reasons(inbox)) == ["web", "word"]
    inbox.lab.sms.outbox.clear()
    assert inbox.sms("START") is Received.STARTED
    assert state_of(inbox, first)[1] == "opted_out"  # someone else's START never undoes it
    assert state_of(inbox, second)[1] == "opted_in"
    assert inbox.lines() == [text_of(START_CONFIRM)]


def test_start_reverses_a_press_opt_out(inbox: Inbox) -> None:
    first = bound_chat(inbox, "pnair", CHAT_A)
    second = inbox.lab.bind("rgarcia", inbox.lab.chat, CHAT_A)
    assert inbox.press(ACTION_STOP) is Received.OPTED_OUT
    assert reasons(inbox) == ["press", "press"]
    assert inbox.chat("START") is Received.STARTED
    assert state_of(inbox, first)[1] == state_of(inbox, second)[1] == "opted_in"


def test_an_ended_binding_on_the_address_is_untouched_by_stop_and_start(inbox: Inbox) -> None:
    old = bound_sms(inbox, "rgarcia", SMS_A)
    assert inbox.sms("STOP") is Received.OPTED_OUT  # old: opted out by word, then ended
    inbox.lab.command("rgarcia", "EndBinding", binding_id=old)
    live = inbox.lab.bind("pnair", inbox.lab.sms, SMS_A)  # the number now belongs to another
    assert state_of(inbox, old) == ("ended", "opted_out")
    before = [e.actor for e in inbox.events("Binding.OptedOut")]
    inbox.lab.sms.outbox.clear()
    assert inbox.sms("STOP") is Received.OPTED_OUT
    assert inbox.sms("START") is Received.STARTED
    assert state_of(inbox, old) == ("ended", "opted_out")  # no event, no state or consent change
    assert state_of(inbox, live) == ("active", "opted_in")
    assert [e.actor for e in inbox.events("Binding.OptedOut")][len(before) :] == ["user:pnair"]
    assert inbox.lines() == [render(OPTOUT_CONFIRM), text_of(START_CONFIRM)]
