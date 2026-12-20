"""Relay option B beyond the nine tests (P2-FIELD-S5): refusals, the opt-ins, STOP, the cut, counts.

The relay path is run through the command (``relay_command``: the access word, then the handler)
and, where the wait of a retry matters, through ``tl_core.channels.relay`` and the lab's own wait.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.auth import accounts  # noqa: E402
from tl_core.auth.errors import ForbiddenError  # noqa: E402
from tl_core.auth.queries import find_account  # noqa: E402
from tl_core.channels.limits import segments  # noqa: E402
from tl_core.channels.relay import (  # noqa: E402
    RelayRequest,
    TextTooLong,
    candidates,
    relay,
    relay_text,
    source_of,
)
from tl_core.services.errors import InvalidStateError  # noqa: E402
from tl_core.threads.visibility import install_read_filter  # noqa: E402
from tl_mod_channel.handlers import relay as handler  # noqa: E402
from tl_testkit.channels.notify_world import Lab, notify  # noqa: E402
from tl_testkit.channels.relay_world import (  # noqa: E402
    LINK,
    SCOPE,
    SENDER,
    Fake,
    address_of,
    bodies,
    chat,
    clock,
    db,
    events,
    fake,
    join,
    lab,
    person_account,
    person_agent,
    post,
    recipients_of,
    relay_command,
    relayed,
    retract,
    sent_to,
    settle,
    sms,
    stale_relay,
    switch_on,
)

__all__ = ["chat", "clock", "db", "fake", "lab", "sms"]


# --- who may relay what: one fixed refusal ---------------------------------------------------


def test_a_colleague_s_message_is_refused_with_the_same_text_as_the_rest(
    lab: Lab, fake: Fake
) -> None:
    record, message, _ = settle(lab, fake)
    with pytest.raises(InvalidStateError) as colleague:
        relay_command(lab, "user:pnair", record, message)  # not the author
    assert str(colleague.value) == handler.MSG_NOT_RELAYABLE
    assert fake.outbox == [] and lab.notices() == []


@pytest.mark.parametrize("command", ["RelayThreadMessage", "OptInRelay", "OptOutRelay"])
@pytest.mark.parametrize("kind", ["agent", "sim"])
def test_an_agent_or_a_sim_cannot_run_any_of_the_three_commands(
    lab: Lab, fake: Fake, command: str, kind: str
) -> None:
    record, message, _ = settle(lab, fake)
    actor = person_agent(lab) if kind == "agent" else person_account(lab, "simu", "sim")
    with pytest.raises(ForbiddenError):
        relay_command(lab, actor, record, message, command, access=False)
    assert fake.outbox == [] and lab.notices() == []
    assert not [e for e in events(lab) if e.actor == actor]


def test_a_relay_opt_in_needs_an_active_binding_that_opted_in_to_notices(
    lab: Lab, fake: Fake
) -> None:
    binding = lab.bind("pnair", fake, address_of(fake, 2))
    lab.command("pnair", "OptOut")
    with pytest.raises(InvalidStateError):
        lab.command("pnair", "OptInRelay", binding_id=binding)  # STOP still wins
    assert lab.command("pnair", "OptInRelay").events == []  # unnamed: nothing to take, no error
    lab.command("pnair", "OptIn")
    assert len(lab.command("pnair", "OptInRelay").events) == 1
    assert lab.command("pnair", "OptInRelay").events == []  # idempotent
    assert len(lab.command("pnair", "OptOutRelay").events) == 1
    assert lab.command("pnair", "OptOutRelay").events == []


# --- STOP between the choice and the send ----------------------------------------------------


def test_stop_between_the_choice_and_the_send_leaves_the_recipient_with_nothing(
    lab: Lab, fake: Fake
) -> None:
    record, message, binding = settle(lab, fake)
    outcome = stale_relay(lab, record, message, lambda: lab.command("lchen", "OptOut"))
    assert fake.outbox == [] and lab.notices() == []
    assert outcome.reached == 0 and outcome.not_sent == {}  # no word of it to the sender


def test_start_after_stop_does_not_give_the_relay_back_a_new_opt_in_does(
    lab: Lab, fake: Fake
) -> None:
    record, message, binding = settle(lab, fake)
    lab.command("lchen", "OptOut")  # STOP
    lab.command("lchen", "OptIn")  # START: notices again, relay not
    result = relay_command(lab, SENDER, record, message)
    assert result.by_route == {} and fake.outbox == [] and lab.notices() == []
    (row,) = lab.rows("SELECT relay_opt_in FROM cur_channel_binding WHERE id = :i", i=binding)
    assert row.relay_opt_in  # the projector's flag is not cleared; the order of the events rules
    assert len(lab.command("lchen", "OptInRelay").events) == 1  # an explicit new opt-in is written
    assert relay_command(lab, SENDER, record, message).by_route
    assert len(fake.outbox) == 1


# --- the cut ---------------------------------------------------------------------------------


def fits(line: str, n: int = 2) -> bool:
    return segments(line, "sms") <= n


def test_a_body_of_exactly_the_limit_goes_whole_and_one_over_is_cut() -> None:
    head, link = "K-1: ", "https://x.test/r/K-1"
    room = 160 - len(head) - len(f" {link}")  # basic alphabet, one segment of 160
    whole = relay_text("K-1", "a" * room, link, max_segments=1)
    assert whole == f"{head}{'a' * room} {link}" and "..." not in whole and fits(whole, 1)
    over = relay_text("K-1", "a" * (room + 1), link, max_segments=1)
    assert over.endswith(f"... {link}") and fits(over, 1) and "…" not in over  # 7 bit: dots
    assert over.startswith(f"{head}a")  # a cut is a prefix of the body


def test_a_cut_line_keeps_160_character_segments_when_it_is_7_bit_text() -> None:
    line = relay_text("K-1", "a" * 900, "https://x.test/r/K-1", max_segments=2)
    assert 300 < len(line) <= 320 and segments(line, "sms") == 2 and "…" not in line


def test_a_non_gsm_letter_beyond_the_cut_does_not_change_the_mark() -> None:
    line = relay_text("K-1", "a" * 500 + "Ж", "https://x.test/r/K-1", max_segments=2)
    assert line.endswith("... https://x.test/r/K-1") and "Ж" not in line and "…" not in line


def test_a_body_of_multibyte_letters_is_counted_in_segments_of_seventy() -> None:
    body = "é" * 40 + "Ж" * 200  # Ж is outside the 7 bit alphabet: segments of 70
    line = relay_text("K-1", body, "https://x.test/r/K-1", max_segments=2)
    assert (
        segments(line, "sms") == 2 and len(line) <= 140 and line.endswith("… https://x.test/r/K-1")
    )
    cut = line.split(": ", 1)[1].rsplit("… ", 1)[0]
    assert body.startswith(cut) and cut != body  # at a character: never inside one
    assert not fits(f"K-1: {body[: len(cut) + 1]}… https://x.test/r/K-1")  # the longest that fits


def test_the_line_is_one_line_without_a_link_when_there_is_no_base_url() -> None:
    assert relay_text("K-1", "two\n\nlines \t here", "", max_segments=2) == "K-1: two lines here"
    with pytest.raises(TextTooLong):
        relay_text("K-1", "x", "https://x.test/" + "p" * 300, max_segments=1)


# --- the text that is counted is the text that is sent; a fault after a send is remembered -----

HIDDEN = "\u202e\u200b\ufeff\x85\x9b\u200d\u2060\u00ad\u2028"


def test_control_direction_and_zero_width_characters_never_reach_the_outbox(
    lab: Lab, fake: Fake
) -> None:
    switch_on(lab)
    join(lab, "lchen", fake, 1)
    record = lab.punch(None)
    body = f"caf\u00e9 \u202eevil\u200b-ok\ufeff{HIDDEN} \U0001f600 \u4e2d\u6587 end"
    message = post(lab, SENDER, record, body)
    fake.outbox.clear()
    relay_command(lab, SENDER, record, message)
    (sent,) = bodies(fake)
    assert not any(ch in sent for ch in HIDDEN) and fits(sent)
    assert "caf\u00e9" in sent and "\U0001f600" in sent and "\u4e2d\u6587 end" in sent  # kept
    assert "evil-ok" in sent  # dropped, not replaced by a space


def test_the_count_is_of_what_is_sent_not_of_what_was_typed() -> None:
    link = "https://x.test/r/K-1"
    typed = "a" * 250 + "\u200b" * 400  # zero-width characters would cost segments if counted
    line = relay_text("K-1", typed, link, max_segments=2)
    assert "\u200b" not in line and line == relay_text("K-1", "a" * 250, link, max_segments=2)
    assert line == f"K-1: {'a' * 250} {link}"  # whole: 250 letters fit in two segments


def test_a_fault_after_the_text_went_out_is_remembered_so_that_it_is_not_sent_twice(
    lab: Lab, fake: Fake, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tl_core.channels.relay import send as relay_send

    record, message, _ = settle(lab, fake)
    real = relay_send._append_sent

    def boom(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("after the send")

    monkeypatch.setattr(relay_send, "_append_sent", boom)
    first = relay_command(lab, SENDER, record, message)
    assert first.not_sent == {"error": 1} and len(fake.outbox) == 1  # the text went out
    assert [(n.state, n.units) for n in lab.notices()] == [("failed", 0)]
    monkeypatch.setattr(relay_send, "_append_sent", real)
    second = relay_command(lab, SENDER, record, message)
    assert second.by_route == {} and len(fake.outbox) == 1  # nothing more is sent


# --- one relay once; the kill switch; the meters ---------------------------------------------


def test_the_same_message_twice_is_one_text_per_person_and_a_new_reader_still_gets_it(
    lab: Lab, fake: Fake
) -> None:
    record, message, _ = settle(lab, fake)
    relay_command(lab, SENDER, record, message)
    again = relay_command(lab, SENDER, record, message)
    assert again.by_route == {} and again.not_sent == {"done": 1}
    assert len(fake.outbox) == 1 and len(lab.notices()) == 1 and len(relayed(lab)) == 1
    join(lab, "pnair", fake, 2)  # opts in later: the message was not theirs yet
    relay_command(lab, SENDER, record, message)
    assert recipients_of(fake) == [sent_to(fake, 2)]  # the first reader is not texted again


@pytest.mark.parametrize("layer", ["company", "project:P123"])
def test_the_kill_switch_stops_a_relay(lab: Lab, fake: Fake, layer: str) -> None:
    record, message, _ = settle(lab, fake)
    lab.set("channel.kill_switch", True, layer=layer)
    result = relay_command(lab, SENDER, record, message)
    assert result.not_sent == {"kill_switch": 1} and fake.outbox == []
    assert lab.notices() == [] and relayed(lab) == []
    lab.set("channel.kill_switch", False, layer=layer)
    assert relay_command(lab, SENDER, record, message).by_route  # stopped, not used up


def test_the_meter_adds_the_units_of_every_relay(lab: Lab, fake: Fake) -> None:
    switch_on(lab)
    join(lab, "lchen", fake, 1)
    join(lab, "pnair", fake, 2)
    record = lab.punch(None)
    message = post(lab, SENDER, record, "w" * 500)
    fake.outbox.clear()
    relay_command(lab, SENDER, record, message)
    per = segments(bodies(fake)[0], "sms") if fake.name == "fake-sms" else 1
    kind = "sms" if fake.name == "fake-sms" else "chat_direct"
    rows = lab.rows("SELECT kind, units, usd_micro FROM ch_meter")
    assert [(r.kind, int(r.units), int(r.usd_micro)) for r in rows] == [(kind, 2 * per, 0)]
    assert sum(int(n.units) for n in lab.notices()) == 2 * per


def test_a_price_is_charged_per_unit_and_a_failed_send_gives_the_count_back(
    lab: Lab, fake: Fake
) -> None:
    record, message, _ = settle(lab, fake)
    lab.set("channel.spend.price_per_unit", {fake.name: 0.25})
    fake.fail_next("provider_down", 3)
    env = lab.env()
    with open_uow(lab.db) as uow:
        source = source_of(uow, actor=SENDER, scope=SCOPE, record_id=record, message_id=message)
        chosen = candidates(uow, source, SENDER, env.adapters)
        key = source.record.key or ""
        request = RelayRequest(record, key, "punch item", SCOPE, message, SENDER, f"{key}: hi")
        outcome = relay(uow, env, request, chosen)
    assert outcome.not_sent == {"send_failed": 1} and fake.outbox == []
    assert [(r.units, r.usd_micro) for r in lab.rows("SELECT units, usd_micro FROM ch_meter")] == [
        (0, 0)
    ]
    assert [n.state for n in lab.notices()] == ["failed"] and relayed(lab) == []
    assert "send failed" in lab.feed()[-1]


def test_a_block_opts_the_binding_out_and_a_stopped_relay_is_not_remembered(
    lab: Lab, fake: Fake
) -> None:
    record, message, binding = settle(lab, fake)
    from tl_core.channels.types import Address

    address = Address(
        kind="phone_e164" if fake.name == "fake-sms" else "chat_user_id",
        value=sent_to(fake, 1),
    )
    fake.block(address)
    result = relay_command(lab, SENDER, record, message)
    assert result.not_sent == {"send_failed": 1}
    (row,) = lab.rows(
        "SELECT consent, opt_out_reason FROM cur_channel_binding WHERE id = :i", i=binding
    )
    assert (row.consent, row.opt_out_reason) == ("opted_out", "blocked")


# --- who gets it: one route, not the sender, active accounts only ----------------------------


def test_a_person_with_both_kinds_gets_one_text_by_the_preferred_kind(lab: Lab) -> None:
    switch_on(lab)
    lab.bind("lchen", lab.sms, address_of(lab.sms, 1))
    lab.bind("lchen", lab.chat, address_of(lab.chat, 1))
    lab.command("lchen", "OptInRelay")
    record = lab.punch(None)
    message = post(lab, SENDER, record, "hello")
    lab.sms.outbox.clear()
    lab.chat.outbox.clear()
    result = relay_command(lab, SENDER, record, message)
    assert result.by_route == {"chat": 1} and lab.sms.outbox == [] and len(lab.chat.outbox) == 1


def test_the_sender_is_never_a_recipient_and_a_disabled_account_gets_nothing(
    lab: Lab, fake: Fake
) -> None:
    record, message, _ = settle(lab, fake)
    join(lab, "rgarcia", fake, 5)  # the sender opted in on their own phone
    join(lab, "pnair", fake, 2)
    with open_uow(lab.db) as uow:
        found = find_account(uow.conn(), username="pnair")
        assert found is not None
        accounts.disable(uow, account_id=found.account_id, by="user:ada", reason="left")
    fake.outbox.clear()
    relay_command(lab, SENDER, record, message)
    assert recipients_of(fake) == [sent_to(fake, 1)]


def test_a_relay_to_a_person_in_quiet_hours_is_not_sent_and_the_feed_line_says_so(
    lab: Lab, fake: Fake
) -> None:
    from tl_testkit.channels.notify_world import at

    record, message, _ = settle(lab, fake)
    lab.clock.set(at(23))
    relay_command(lab, SENDER, record, message)
    assert fake.outbox == [] and lab.feed()[-1].endswith("not sent: 1 quiet hours.")


# --- what the sender learns and what the ledger holds ----------------------------------------


def test_the_sender_s_count_is_the_same_with_one_hidden_reader_and_without(
    lab: Lab, fake: Fake
) -> None:
    record, message, _ = settle(lab, fake)
    join(lab, "pnair", fake, 2)  # opted in; hidden from the record for the first relay only
    install_read_filter(lambda uow, rid, actor: actor != "user:pnair")
    try:
        with_hidden = relay_command(lab, SENDER, record, message)
    finally:
        install_read_filter(None)
    first_line = lab.feed()[-1]
    lab.command("pnair", "OptOutRelay")
    lab.clock.advance(hours=2)
    second = post(lab, SENDER, record, "next")
    without = relay_command(lab, SENDER, record, second)
    assert (with_hidden.by_route, with_hidden.not_sent) == (without.by_route, without.not_sent)
    assert with_hidden.events == without.events == []
    assert first_line == lab.feed()[-1]  # the feed line is the same too


PHONE = re.compile(r"\+?1?[ -]?416[ -]?555[ -]?01\d\d")


def test_no_event_and_no_notice_row_holds_an_address_or_a_user_id(lab: Lab, fake: Fake) -> None:
    record, message, _ = settle(lab, fake)
    join(lab, "pnair", fake, 2)
    relay_command(lab, SENDER, record, message)
    channel_events = [
        e for e in events(lab) if e.event_type.split(".")[0] in ("Channel", "Binding")
    ]
    dump = json.dumps([[str(c) for c in e] for e in channel_events])
    dump += json.dumps([[str(c) for c in n] for n in lab.notices()])
    dump += "".join(lab.feed())
    for n in (1, 2):
        assert address_of(fake, n) not in dump and sent_to(fake, n) not in dump
    assert not PHONE.search(dump) and "u-100" not in dump
    assert "pump room" not in dump.replace(LINK, "")  # the body is in the thread, not in these


def test_a_retracted_thread_message_can_still_not_be_chosen_by_command_only(
    lab: Lab, fake: Fake
) -> None:
    record, message, _ = settle(lab, fake)
    retract(lab, SENDER, record, message)
    with pytest.raises(InvalidStateError):
        relay_command(lab, SENDER, record, message)


def test_the_safety_class_is_not_a_class_of_a_relay(lab: Lab, fake: Fake) -> None:
    record, message, _ = settle(lab, fake)
    relay_command(lab, SENDER, record, message)
    assert {
        json.loads(e.payload).get("notice_class")
        for e in events(lab, "Channel.MessageSent")
        if json.loads(e.payload).get("relay")
    } == {"fyi"}
    assert all(n._mapping["class"] != "safety" for n in lab.notices())
    # and a safety notice is judged by its own rules: it is not blocked by the relay's window
    assert notify(lab, record, "user:lchen", klass="safety").reached


def test_candidates_are_read_with_the_sender_s_view_only_and_listed_without_addresses(
    lab: Lab, fake: Fake
) -> None:
    record, message, binding = settle(lab, fake)
    env = lab.env()
    with open_uow(lab.db) as uow:
        source = source_of(uow, actor=SENDER, scope=SCOPE, record_id=record, message_id=message)
        chosen: list[Any] = candidates(uow, source, SENDER, env.adapters)
    assert [(c.account, c.binding_id) for c in chosen] == [("user:lchen", binding)]
