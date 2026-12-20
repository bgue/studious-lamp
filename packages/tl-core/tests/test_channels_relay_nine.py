"""The nine required tests of relay option B (ADR-0038 B), on the fake SMS and the fake chat.

1 hidden, restricted or privileged record, or a recipient who cannot read it: nothing. 2 access lost
between the choice and the send: nothing. 3 an opted-out recipient, or one without the relay
opt-in: nothing. 4 at most two segments and the link, cut, never split. 5 a message by an agent, or
pasted (``via``, or a kind that is not ``message``): refused; an agent has no tool. 6 the text
carries nothing of the system's making but the key and the link. 7 a retracted message cannot be
chosen; a relay already sent stays recorded. 8 each relay metered and counted against the caps, the
hard stop applies and the safety exemption does not. 9 the event holds ids and the flag only; off in
a project that has not enabled it.
"""

from __future__ import annotations

import json
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.auth.errors import ForbiddenError  # noqa: E402
from tl_core.channels.limits import segments  # noqa: E402
from tl_core.channels.notify.send import NoticeEnv  # noqa: E402
from tl_core.channels.relay import (  # noqa: E402
    RelayRequest,
    candidates,
    relay,
    source_of,
)
from tl_core.services.errors import InvalidStateError, RecordNotFoundError  # noqa: E402
from tl_core.threads.visibility import install_read_filter, use_read_filter  # noqa: E402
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
    correspondence_item,
    db,
    events,
    fake,
    join,
    lab,
    person_agent,
    post,
    post_system,
    post_via,
    recipients_of,
    reclass,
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


REPO = Path(__file__).resolve().parents[3]


# --- 1 hidden, restricted or privileged, or a recipient who cannot read it -----------------------


@pytest.mark.parametrize("to_class", ["restricted", "privileged"])
def test_1_a_restricted_or_privileged_record_never_relays(
    lab: Lab, fake: Fake, to_class: str
) -> None:
    switch_on(lab)
    join(lab, "lchen", fake, 1)
    item = correspondence_item(lab)
    message = post(lab, "user:dora", item, "Please look at this")
    reclass(lab, item, to_class, grant=["user:dora"] if to_class == "privileged" else None)
    fake.outbox.clear()
    with pytest.raises(InvalidStateError) as refused:
        relay_command(lab, "user:dora", item, message)
    assert str(refused.value) == handler.MSG_NOT_RELAYABLE
    assert fake.outbox == [] and lab.notices() == [] and relayed(lab) == []


def test_1_a_record_the_sender_cannot_read_answers_as_a_missing_one(lab: Lab, fake: Fake) -> None:
    switch_on(lab)
    item = correspondence_item(lab)
    message = post(lab, "user:dora", item, "Please look at this")
    reclass(lab, item, "restricted")
    with pytest.raises(RecordNotFoundError) as hidden:
        relay_command(lab, SENDER, item, message)
    with pytest.raises(RecordNotFoundError) as missing:
        relay_command(lab, SENDER, "01HZX0000000000000000000RC", message)
    assert str(hidden.value).replace(item, "X") == str(missing.value).replace(
        "01HZX0000000000000000000RC", "X"
    )
    assert fake.outbox == []


def test_1_a_recipient_who_cannot_read_the_record_gets_nothing_and_is_not_counted(
    lab: Lab, fake: Fake
) -> None:
    record, message, _ = settle(lab, fake)
    join(lab, "pnair", fake, 2)
    with use_read_filter(lambda uow, rid, actor: actor != "user:pnair"):
        result = relay_command(lab, SENDER, record, message)
    assert recipients_of(fake) == [sent_to(fake, 1)]
    assert result.by_route and result.not_sent == {}  # pnair leaves no trace in the count


# --- 2 access lost between the choice and the send -----------------------------------------------


def test_2_a_reader_who_lost_access_after_the_choice_gets_nothing(lab: Lab, fake: Fake) -> None:
    record, message, _ = settle(lab, fake)

    def lose() -> None:  # an installed read filter now hides lchen
        install_read_filter(lambda uow, rid, actor: actor != "user:lchen")

    try:
        outcome = stale_relay(lab, record, message, lose)
    finally:
        install_read_filter(None)
    assert fake.outbox == [] and outcome.reached == 0 and outcome.not_sent == {}
    assert lab.notices() == []


def test_2_a_record_that_leaves_the_internal_class_after_the_choice_relays_to_nobody(
    lab: Lab, fake: Fake
) -> None:
    switch_on(lab)
    join(lab, "lchen", fake, 1)
    item = correspondence_item(lab)
    message = post(lab, "user:dora", item, "Please look at this")
    fake.outbox.clear()
    env = NoticeEnv(adapters={"fake-sms": lab.sms, "fake-chat": lab.chat}, clock=lab.clock)
    with open_uow(lab.db) as uow:
        source = source_of(uow, actor="user:dora", scope=SCOPE, record_id=item, message_id=message)
        chosen = candidates(uow, source, "user:dora", env.adapters)
    assert len(chosen) == 1
    reclass(lab, item, "restricted")
    request = RelayRequest(item, "K-1", "record", SCOPE, message, "user:dora", "K-1: hello")
    with open_uow(lab.db) as uow:
        outcome = relay(uow, env, request, chosen)
    assert fake.outbox == [] and outcome.reached == 0 and lab.notices() == []


def test_2_a_relay_opt_out_after_the_choice_gets_nothing(lab: Lab, fake: Fake) -> None:
    record, message, _ = settle(lab, fake)
    outcome = stale_relay(lab, record, message, lambda: lab.command("lchen", "OptOutRelay"))
    assert fake.outbox == [] and outcome.reached == 0 and lab.notices() == []


# --- 3 an opted-out recipient, or one without the relay opt-in -----------------------------------


def test_3_only_the_reader_who_opted_in_to_relay_gets_a_text(lab: Lab, fake: Fake) -> None:
    record, message, _ = settle(lab, fake)
    join(lab, "pnair", fake, 2, relay=False)  # notices yes, relay never asked
    join(lab, "mokafor", fake, 3)
    lab.command("mokafor", "OptOut")  # STOP wins over the relay flag, which stays set
    lab.bind(
        "uma", fake, address_of(fake, 4)
    )  # bound and opted in to notices, never asked about relay
    fake.outbox.clear()
    result = relay_command(lab, SENDER, record, message)
    assert recipients_of(fake) == [sent_to(fake, 1)]
    assert result.not_sent == {}


def test_3_an_opted_out_recipient_is_not_counted_even_for_a_moment(lab: Lab, fake: Fake) -> None:
    """Judged out before the meter: a count that was taken and given back would trip the alert."""
    record, message, _ = settle(lab, fake)
    lab.command("lchen", "OptOut")
    lab.set("channel.volume.monthly_cap_units", 1)  # any count at all reaches 80 percent
    result = relay_command(lab, SENDER, record, message)
    assert result.by_route == {} and result.not_sent == {} and fake.outbox == []
    assert lab.rows("SELECT * FROM ch_meter") == [] and not any("Alert" in f for f in lab.feed())


# --- 4 at most two segments plus the link, cut, never split --------------------------------------


@pytest.mark.parametrize("body", ["x" * 900, "y" * 400, ("word " * 200).strip()])
def test_4_a_long_body_is_cut_to_two_segments_with_the_link_and_sent_once(
    lab: Lab, fake: Fake, body: str
) -> None:
    switch_on(lab)
    join(lab, "lchen", fake, 1)
    record = lab.punch(None)
    message = post(lab, SENDER, record, body)
    fake.outbox.clear()
    relay_command(lab, SENDER, record, message)
    (line,) = bodies(fake)  # one message: never split into two
    key = lab.rows("SELECT key FROM cur_core_record WHERE id = :i", i=record)[0].key
    link = f"{LINK}/web/p/P123/records/{key}"
    assert line.startswith(f"{key}: ") and line.endswith(f" {link}")
    assert segments(line, "sms") <= 2
    cut = line[len(f"{key}: ") : -len(f" {link}")]
    # 7 bit text: three dots, and segments of 160 (the line is longer than 140 characters)
    assert cut.endswith("...") and body.startswith(cut.removesuffix("...").rstrip())
    assert len(line) > 140 and "…" not in line
    units = lab.rows("SELECT units, kind FROM ch_notice")[0]
    assert units.units == (segments(line, "sms") if fake.name == "fake-sms" else 1)


def test_4_a_body_that_fits_goes_whole_and_a_larger_limit_is_read_from_the_setting(
    lab: Lab, fake: Fake
) -> None:
    record, message, _ = settle(lab, fake)
    relay_command(lab, SENDER, record, message)
    assert "…" not in bodies(fake)[0] and "..." not in bodies(fake)[0]
    assert "pump room" in bodies(fake)[0]
    long = post(lab, SENDER, record, "z" * 700)
    lab.clock.advance(hours=2)
    lab.set("channel.relay.max_segments", 1, layer="project:P123")
    fake.outbox.clear()
    relay_command(lab, SENDER, record, long)
    assert segments(bodies(fake)[0], "sms") == 1


# --- 5 an agent's message, a pasted message, a message that is not a message ---------------------


def test_5_an_agent_authored_pasted_or_system_message_is_refused_with_one_text(
    lab: Lab, fake: Fake
) -> None:
    record, _, _ = settle(lab, fake)
    scout = person_agent(lab)
    refused: list[str] = []
    for message in (
        post(lab, scout, record, "an agent wrote this"),
        post_via(lab, SENDER, record, "pasted from a text", "sms"),
        post_via(lab, SENDER, record, "pasted from chat", "chat"),
        post_system(lab, SENDER, record, "a system line"),
    ):
        with pytest.raises(InvalidStateError) as why:
            relay_command(lab, SENDER, record, message)
        refused.append(str(why.value))
    assert set(refused) == {handler.MSG_NOT_RELAYABLE}
    assert fake.outbox == [] and lab.notices() == [] and relayed(lab) == []


def test_5_an_agent_cannot_choose_to_relay_even_a_person_s_message(lab: Lab, fake: Fake) -> None:
    record, message, _ = settle(lab, fake)
    scout = person_agent(lab)
    with pytest.raises(ForbiddenError):
        relay_command(lab, scout, record, message, access=False)
    assert fake.outbox == []


def test_5_an_agent_has_no_tool_and_every_relay_command_is_excluded_from_proposals() -> None:
    from tl_core.modules import module_proposables

    names = {"RelayThreadMessage", "OptInRelay", "OptOutRelay"}
    assert not {p.model.__name__ for p in module_proposables().values()} & names
    rows = tomllib.loads((REPO / "tests/tools/proposable_exclusions.toml").read_text())["commands"]
    assert all(rows[name].strip() for name in names)
    tools = REPO / "packages/tl-mcp/src"
    assert not any("relay" in p.read_text().lower() for p in tools.rglob("*.py")), "no MCP tool"


# --- 6 nothing of the system's making in the text ------------------------------------------------


def test_6_the_text_is_the_key_the_body_and_the_link_and_nothing_else(lab: Lab, fake: Fake) -> None:
    record, message, _ = settle(lab, fake)
    relay_command(lab, SENDER, record, message)
    (sent,) = fake.outbox
    key = lab.rows("SELECT key FROM cur_core_record WHERE id = :i", i=record)[0].key
    assert sent.message.body == (
        f"{key}: The guard is back at the pump room {LINK}/web/p/P123/records/{key}"
    )
    assert sent.message.actions == () and sent.message.reply_to is None
    assert sent.message.thread is None and sent.message.room_id is None
    assert sent.message.to is not None and sent.message.to.value == sent_to(fake, 1)
    # the line holds neither the sender's name nor any address or user id
    for word in ("rgarcia", "Garcia", "lchen", "+1", "u-10", "mokafor"):
        assert word not in sent.message.body


# --- 7 a retracted message; a relay already sent stays recorded ----------------------------------


def test_7_a_retracted_message_cannot_be_chosen_and_a_sent_relay_stays_recorded(
    lab: Lab, fake: Fake
) -> None:
    record, message, _ = settle(lab, fake)
    relay_command(lab, SENDER, record, message)
    assert len(fake.outbox) == 1 and len(relayed(lab)) == 1
    retract(lab, SENDER, record, message)
    (row,) = lab.notices()
    assert row.state == "sent" and len(relayed(lab)) == 1  # a text cannot be recalled
    other = post(lab, SENDER, record, "second thought")
    retract(lab, SENDER, record, other)
    lab.clock.advance(hours=2)
    with pytest.raises(InvalidStateError) as refused:
        relay_command(lab, SENDER, record, other)
    assert str(refused.value) == handler.MSG_NOT_RELAYABLE
    assert len(fake.outbox) == 1 and len(lab.notices()) == 1


# --- 8 metered, counted, the hard stop; no safety exemption --------------------------------------


def meter(lab: Lab) -> list[tuple[str, int]]:
    return [(r.kind, int(r.units)) for r in lab.rows("SELECT kind, units FROM ch_meter")]


def test_8_each_relay_is_metered_and_counted_toward_the_day_cap_and_the_window(
    lab: Lab, fake: Fake
) -> None:
    record, message, _ = settle(lab, fake)
    relay_command(lab, SENDER, record, message)
    kind = "sms" if fake.name == "fake-sms" else "chat_direct"
    assert meter(lab) == [(kind, 1)]
    (row,) = lab.notices()
    assert (row.template_id, row._mapping["class"], row.state) == ("relay.text", "blocking", "sent")
    second = post(lab, SENDER, record, "another")
    again = relay_command(lab, SENDER, record, second)  # inside the 60 minute record window
    assert again.not_sent == {"record_window": 1} and len(fake.outbox) == 1
    lab.clock.advance(minutes=61)
    relay_command(lab, SENDER, record, second)
    assert meter(lab) == [(kind, 2)]
    third = post(lab, SENDER, record, "and again")
    lab.set("channel.notices.per_person_per_day", 2)
    lab.clock.advance(minutes=61)
    assert relay_command(lab, SENDER, record, third).not_sent == {"day_cap": 1}
    assert len(fake.outbox) == 2


def test_8_the_hard_stops_apply_and_the_safety_exemption_does_not(lab: Lab, fake: Fake) -> None:
    record, message, _ = settle(lab, fake)
    lab.set("channel.volume.monthly_cap_units", 0)
    result = relay_command(lab, SENDER, record, message)
    assert result.not_sent == {"budget": 1} and fake.outbox == [] and meter(lab) == []
    # a safety notice still goes at the same cap: the exemption is the notifier's, not the relay's
    assert notify(lab, record, "user:lchen", klass="safety").reached
    assert len(fake.outbox) == 1
    lab.set("channel.volume.monthly_cap_units", 1000)
    lab.set("channel.spend.price_per_unit", {fake.name: 1.0})
    lab.set("channel.spend.monthly_cap_usd", 0)
    lab.clock.advance(hours=2)
    assert relay_command(lab, SENDER, record, message).not_sent == {"budget": 1}


def test_8_a_relay_in_quiet_hours_is_not_sent_nor_held(lab: Lab, fake: Fake) -> None:
    from tl_testkit.channels.notify_world import at

    record, message, _ = settle(lab, fake)
    lab.clock.set(at(22))  # 22:00 in Toronto
    result = relay_command(lab, SENDER, record, message)
    assert result.not_sent == {"quiet_hours": 1} and fake.outbox == []
    assert lab.notices() == []  # nothing held: the person asks again when they choose
    assert "quiet hours" in lab.feed()[-1]
    lab.clock.set(at(22, day=4).replace(hour=15))  # the next day, 10:00
    assert relay_command(lab, SENDER, record, message).by_route


# --- 9 the event holds ids and the flag only; off where the project has not enabled it -----------


ULID = re.compile(r"(?<![0-9A-Za-z])[0-9A-HJKMNP-TV-Z]{26}(?![0-9A-Za-z])")


def test_9_the_event_holds_ids_and_the_relay_flag_never_the_body(lab: Lab, fake: Fake) -> None:
    import jsonschema

    record, message, binding = settle(lab, fake)
    relay_command(lab, SENDER, record, message)
    (payload,) = relayed(lab)
    schema = json.loads(
        (
            REPO / "packages/tl-schema/src/tl_schema/generated/catalog/schemas/"
            "Channel.MessageSent.v1.json"
        ).read_text()
    )
    jsonschema.validate(
        payload, schema["properties"]["data"]["properties"]["detail"]
    )  # `fyi` is a class it takes
    assert payload["relay"] is True and payload["notice_class"] == "fyi"
    assert payload["template_id"] == "relay.text" and payload["binding_id"] == binding
    assert set(payload) == {
        "message_id", "binding_id", "adapter", "direction", "template_id", "notice_class",
        "channel_kind", "relay", "body_mac", "status", "feed_policy",
    }  # fmt: skip
    raw = events(lab, "Channel.MessageSent")[-1]
    assert "pump room" not in raw.payload and record not in raw.payload
    assert message not in raw.payload and not ULID.findall(raw.payload.replace(binding, ""))[1:]
    assert raw.actor == SENDER and raw.source == f"channel:{binding}"


def test_9_relay_is_off_until_a_project_turns_it_on_and_off_means_nothing_is_written(
    lab: Lab, fake: Fake
) -> None:
    switch_on(lab, relay=False)
    join(lab, "lchen", fake, 1)
    record = lab.punch(None)
    message = post(lab, SENDER, record, "hello")
    fake.outbox.clear()
    before = (len(events(lab)), lab.notices(), len(lab.feed()))
    with pytest.raises(InvalidStateError) as off:
        relay_command(lab, SENDER, record, message)
    assert str(off.value) == handler.MSG_OFF
    assert (len(events(lab)), lab.notices(), len(lab.feed())) == before and fake.outbox == []
    # on for P123 only: a record of another project stays off
    lab.set("channel.relay.enabled", True, layer="project:P123")
    other = lab.world.record("awp.IWP", "IWP-9", scope="project:P999")
    said = post(lab, SENDER, other, "elsewhere", scope="project:P999")
    with pytest.raises(InvalidStateError) as elsewhere:
        relay_command(lab, SENDER, other, said, scope="project:P999")
    assert str(elsewhere.value) == handler.MSG_OFF and fake.outbox == []
    assert relay_command(lab, SENDER, record, message).by_route
