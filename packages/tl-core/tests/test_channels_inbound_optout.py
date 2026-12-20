"""The reserved words, in core, before any routing (P2-FIELD-S4; ADR-0037 d2; Sec-5, Sec-13)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from tl_core.channels.inbound import Received  # noqa: E402
from tl_core.channels.inbound.lines import START_CONFIRM, START_ENDED, text_of  # noqa: E402
from tl_core.channels.notify.templates import (  # noqa: E402
    HELP,
    OPTOUT_CONFIRM,
    UNKNOWN_KEY,
    render,
)
from tl_core.channels.reserved import OPT_OUT_WORDS  # noqa: E402
from tl_mod_channel.optout import apply_opt_in  # noqa: E402
from tl_testkit.channels.inbound_world import (  # noqa: E402, I001
    CHAT_A,
    Calls,
    Inbox,
    bound_chat,
    bound_sms,
    chat,
    clock,
    db,
    inbox,
    lab,
    punch_with_key,
    sms,
    state_of,
)

__all__ = ["chat", "clock", "db", "inbox", "lab", "sms"]

SPELLINGS = (
    "{w}",
    "{w}\n",
    "  {w.lower}  ",
    "{w} crane zone B",
    "{w}!!",
    "{w}-work now",
    "{w}. Thanks",
)


def spell(template: str, word: str) -> str:
    return template.replace("{w.lower}", word.lower()).replace("{w}", word)


def handlers() -> tuple[dict[str, Calls], Calls]:
    calls = Calls()
    return {"halt": calls, "confirm": calls, "decline": calls}, calls


@pytest.mark.parametrize("word", OPT_OUT_WORDS)
@pytest.mark.parametrize("template", SPELLINGS)
def test_each_reserved_word_is_only_an_opt_out_with_one_confirmation(
    inbox: Inbox, word: str, template: str
) -> None:
    binding = bound_sms(inbox)
    _, key = punch_with_key(inbox)
    seam, calls = handlers()
    assert inbox.sms(spell(template, word) + f" {key}", handlers=seam) is Received.OPTED_OUT
    assert inbox.lines() == [render(OPTOUT_CONFIRM)]
    assert state_of(inbox, binding) == ("active", "opted_out")
    assert calls.seen == [] and inbox.posts() == []
    assert inbox.count("ch_session") == 0
    (event,) = inbox.events("Binding.OptedOut")
    assert json.loads(event.payload)["reason"] == "word"
    # nothing after: the same word again, and anything else, says nothing
    assert inbox.sms(spell(template, word)) is Received.DROPPED
    assert inbox.sms(f"{key} still here") is Received.DROPPED
    assert inbox.lines() == [render(OPTOUT_CONFIRM)]
    assert len(inbox.events("Binding.OptedOut")) == 1


def test_the_full_width_spelling_and_the_accented_one_are_opt_outs(inbox: Inbox) -> None:
    bound_sms(inbox)
    other = bound_sms(inbox, "pnair", "+1 416 555 0102")
    assert inbox.sms("ＳＴＯＰ") is Received.OPTED_OUT
    assert inbox.sms("arrêt", sender="+14165550102") is Received.OPTED_OUT
    assert state_of(inbox, other) == ("active", "opted_out")
    assert len(inbox.lines()) == 2


def test_arret_and_the_chat_word_leave_opt_out(inbox: Inbox) -> None:
    sms_binding = bound_sms(inbox)
    chat_binding = bound_chat(inbox)
    assert inbox.sms("ARRET") is Received.OPTED_OUT
    assert inbox.chat("leave") is Received.OPTED_OUT
    assert state_of(inbox, sms_binding)[1] == state_of(inbox, chat_binding)[1] == "opted_out"
    assert inbox.lines() == [render(OPTOUT_CONFIRM)] * 2


def test_leave_is_not_a_word_on_sms(inbox: Inbox) -> None:
    binding = bound_sms(inbox)
    assert inbox.sms("LEAVE") is not Received.OPTED_OUT
    assert state_of(inbox, binding) == ("active", "opted_in")


def test_y_and_no_are_not_reserved_and_go_to_the_handlers(inbox: Inbox) -> None:
    bound_sms(inbox)
    seam, calls = handlers()
    assert inbox.sms("Y", handlers=seam) is Received.HANDLED
    assert inbox.sms("no", handlers=seam) is Received.HANDLED
    assert [p.kind for _, p in calls.seen] == ["confirm", "decline"]


def test_stop_on_an_ended_binding_changes_nothing(inbox: Inbox) -> None:
    binding = bound_sms(inbox)
    inbox.lab.command("rgarcia", "EndBinding", binding_id=binding)
    inbox.lab.sms.outbox.clear()  # the module told the old address once
    events = inbox.count("events")
    assert inbox.sms("STOP") is Received.DROPPED
    assert inbox.lines() == []
    assert inbox.count("events") == events  # the replay row is the only write
    assert state_of(inbox, binding) == ("ended", "opted_in")


def test_a_start_from_an_ended_binding_answers_one_fixed_line(inbox: Inbox) -> None:
    binding = bound_sms(inbox)
    inbox.lab.command("rgarcia", "EndBinding", binding_id=binding)
    inbox.lab.sms.outbox.clear()  # the module told the old address once
    assert inbox.sms("START") is Received.UNKNOWN_SENDER
    assert inbox.lines() == [text_of(START_ENDED)]
    assert state_of(inbox, binding)[0] == "ended"
    assert inbox.sms("anything else") is Received.UNKNOWN_SENDER
    assert inbox.lines()[-1] == render(UNKNOWN_KEY)


def test_start_re_opts_in_through_the_module_function(inbox: Inbox) -> None:
    binding = bound_sms(inbox)
    inbox.sms("STOP")
    seen: list[tuple[str, str, str, str | None]] = []

    def opt_in(uow, binding_id, by):  # type: ignore[no-untyped-def]
        seen.append((binding_id, by.actor, by.source, by.correlation_id))
        return apply_opt_in(uow, binding_id, by)

    assert inbox.sms("start", provider_message_id="s-1", handlers={"opt_in": opt_in}) is (
        Received.STARTED
    )
    assert seen == [(binding, "user:rgarcia", f"channel:{binding}", "channel:s-1")]
    assert state_of(inbox, binding) == ("active", "opted_in")
    assert [
        json.loads(e.payload).get("consent_version") is not None
        for e in inbox.events("Binding.OptedIn")
    ][-1]


def test_an_opt_out_is_made_by_the_person_from_this_channel(inbox: Inbox) -> None:
    binding = bound_sms(inbox)
    inbox.sms("STOP", provider_message_id="p-9")
    (event,) = inbox.events("Binding.OptedOut")
    assert (event.actor, event.source, event.correlation_id) == (
        "user:rgarcia",
        f"channel:{binding}",
        "channel:p-9",
    )


def test_an_opted_out_binding_runs_nothing_but_start(inbox: Inbox) -> None:
    binding = bound_sms(inbox)
    _, key = punch_with_key(inbox)
    inbox.sms("STOP")
    inbox.lab.sms.outbox.clear()
    seam, calls = handlers()
    for text in (f"{key} hello", "Y", "NO", "HELP"):
        assert inbox.sms(text, handlers=seam) is Received.DROPPED
    assert inbox.lines() == [] and calls.seen == [] and inbox.posts() == []
    assert inbox.sms("HALT crane zone B", handlers=seam) is Received.DROPPED
    assert inbox.lines() == [render(OPTOUT_CONFIRM)]  # the single opt-out line, nothing planned
    assert calls.seen == [] and inbox.count("ch_session") == 0
    assert inbox.sms("START") is Received.STARTED
    assert state_of(inbox, binding) == ("active", "opted_in")
    assert inbox.lines()[-1] == text_of(START_CONFIRM)
    assert inbox.sms("HELP") is Received.HELPED
    assert inbox.lines()[-1] == render(HELP)


def test_the_stop_confirmation_is_sent_whatever_the_day_cap_and_the_budget(inbox: Inbox) -> None:
    binding = bound_sms(inbox)
    inbox.lab.set("channel.notices.per_person_per_day", 1)
    assert inbox.sms("HELP") is Received.HELPED  # counted: the cap of the day is now used
    assert inbox.sms("HELP") is Received.HELPED
    assert len(inbox.lines()) == 1  # the second help is not sent (day cap)
    assert inbox.sms("STOP") is Received.OPTED_OUT
    assert inbox.lines()[-1] == render(OPTOUT_CONFIRM)
    assert state_of(inbox, binding)[1] == "opted_out"


def test_an_opted_out_halt_is_answered_whatever_the_day_cap(inbox: Inbox) -> None:
    bound_sms(inbox)
    inbox.lab.set("channel.notices.per_person_per_day", 1)
    assert inbox.sms("HELP") is Received.HELPED  # the cap of the day is used
    assert inbox.sms("STOP") is Received.OPTED_OUT
    inbox.lab.sms.outbox.clear()
    assert inbox.sms("HALT crane zone B") is Received.DROPPED
    assert inbox.lines() == [render(OPTOUT_CONFIRM)]  # the person who texted HALT hears one line


def test_a_notices_only_binding_posts_and_runs_nothing_but_can_stop(inbox: Inbox) -> None:
    binding = bound_sms(inbox)
    _, key = punch_with_key(inbox)
    inbox.lab.command("rgarcia", "SetNoticesOnly", binding_id=binding)
    seam, calls = handlers()
    assert inbox.sms(f"{key} hello", handlers=seam) is Received.DROPPED
    assert inbox.sms("HALT x", handlers=seam) is Received.DROPPED
    assert inbox.posts() == [] and calls.seen == [] and inbox.lines() == []
    assert inbox.sms("STOP") is Received.OPTED_OUT
    assert inbox.lines() == [render(OPTOUT_CONFIRM)]


def test_a_stop_from_an_unknown_number_is_the_fixed_unknown_line(inbox: Inbox) -> None:
    bound_sms(inbox)
    assert inbox.sms("STOP", sender="+14165550177") is Received.UNKNOWN_SENDER
    assert inbox.lines() == [render(UNKNOWN_KEY)]
    assert CHAT_A


def test_start_from_a_binding_that_is_opted_in_gets_no_reply_at_all(inbox: Inbox) -> None:
    binding = bound_sms(inbox)
    for n in range(10):  # no uncapped reply to a text anyone can send
        assert inbox.sms("START", provider_message_id=f"s-{n}") is Received.DROPPED
    assert inbox.lines() == [] and inbox.count("ch_meter") == 0
    assert state_of(inbox, binding) == ("active", "opted_in")


def test_start_confirms_once_when_it_changed_something(inbox: Inbox) -> None:
    bound_sms(inbox)
    inbox.sms("STOP")
    inbox.lab.sms.outbox.clear()
    assert inbox.sms("START") is Received.STARTED
    assert inbox.sms("START") is Received.DROPPED
    assert inbox.lines() == [text_of(START_CONFIRM)]
