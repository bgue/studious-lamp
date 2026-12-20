"""``HALT``: the plan, the parties told first, the echo (P2-FIELD-S6b; README D13; Sec-6)."""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from tl_core.channels.grammar import Parsed  # noqa: E402
from tl_core.channels.inbound import Received  # noqa: E402
from tl_core.channels.notify.caps import as_time  # noqa: E402
from tl_core.channels.notify.templates import (  # noqa: E402
    HALT_NONE,
    HALT_NOTHING,
    HALT_TOLD,
    HALT_TOOMANY,
    HALT_WHICH,
    OPTOUT_CONFIRM,
    render,
)
from tl_core.channels.stopwork.halt import typed_target  # noqa: E402
from tl_core.channels.types import SendFailed  # noqa: E402
from tl_testkit.channels.stopwork_world import (  # noqa: E402, I001
    ACTION_CONFIRM,
    ACTION_DECLINE,
    AREA,
    PHONE_A,
    PHONE_B,
    PHONE_C,
    Field,
    chat,
    clock,
    db,
    field,
    sms,
)

__all__ = ["chat", "clock", "db", "field", "sms"]
ECHO = "Reply Y to suspend"


def test_the_parties_are_told_before_the_sender_gets_the_echo(field: Field) -> None:
    first, second = field.permit(), field.permit()
    log = field.trace()
    assert field.text(f"HALT {AREA}") is Received.HANDLED
    echo = [i for i, (_, body) in enumerate(log) if ECHO in body]
    safety = [i for i, (_, body) in enumerate(log) if "SAFETY" in body]
    assert echo == [len(log) - 1]  # the echo is the last send of the unit
    assert len(safety) == 6 and max(safety) < echo[0]  # two permits, three parties
    text = log[echo[0]][1]
    assert field.key(first) in text and field.key(second) in text
    assert AREA not in text and "crane" not in text.lower()  # the sender's own text is not echoed


def test_the_sender_is_never_a_recipient_and_the_parties_are_issuer_and_holders(
    field: Field,
) -> None:
    field.permit()
    field.text(f"HALT {AREA}")
    notices = [
        e for e in field.lab.sms.outbox + field.lab.chat.outbox if "SAFETY" in e.message.body
    ]
    to = sorted(str(e.message.to.value) for e in notices if e.message.to is not None)
    assert to == sorted(["+14165550102", "+14165550103", "u-1001"])  # pam, dora, sue
    assert PHONE_A not in to
    assert len(field.sent()) == 4  # the three notices and the echo


def test_a_permit_key_resolves_like_an_area(field: Field) -> None:
    mine, other = field.permit(), field.permit()
    field.text(f"HALT {field.key(mine)}")
    plan = field.plan("uma")
    assert plan is not None and plan.permits == (mine,) and other not in plan.permits


def test_halt_alone_asks_the_one_question_and_stores_nothing(field: Field) -> None:
    field.permit()
    assert field.text("HALT") is Received.HANDLED
    assert field.bodies(field.lab.sms) == [render(HALT_WHICH)]
    assert field.plan_row(field.binding("uma")) is None and field.safety() == []


def test_no_match_says_no_permits_and_nothing_else_happens(field: Field) -> None:
    field.permit()
    field.text("HALT north yard")
    assert field.bodies(field.lab.sms) == [render(HALT_NONE)] and field.lab.chat.outbox == []
    assert field.plan_row(field.binding("uma")) is None
    assert field.lab.feed() == []  # no fan-out, no feed line


def test_a_suspended_or_unissued_permit_is_not_named(field: Field) -> None:
    done = field.permit()
    field.lab.world.call("sue", "SuspendPermit", permit=done, reason="test")
    pending = field.lab.world.approved(area=AREA)  # approved, never issued
    assert field.state(pending) == "Approved" and field.state(done) == "Suspended"
    field.text(f"HALT {AREA}")
    assert field.bodies(field.lab.sms) == [render(HALT_NONE)]


def test_a_lapsed_permit_is_named_like_an_active_one(field: Field) -> None:
    permit = field.permit()
    from datetime import timedelta

    field.lab.world.at += timedelta(days=30)  # past valid_until: shown as Lapsed, stored Active
    field.text(f"HALT {AREA}")
    plan = field.plan("uma")
    assert plan is not None and plan.permits == (permit,)


def test_too_many_permits_is_no_plan(field: Field, monkeypatch: Any) -> None:
    from tl_core.channels.stopwork import plan as plan_module

    monkeypatch.setattr(plan_module, "MAX_PERMITS", 1)
    field.permit()
    field.permit()
    field.clear()
    field.text(f"HALT {AREA}")
    assert field.bodies(field.lab.sms) == [render(HALT_TOOMANY)] and field.safety() == []
    assert field.plan_row(field.binding("uma")) is None


def test_an_opted_out_party_is_feed_only_and_the_admin_alert_fires(field: Field) -> None:
    field.permit()
    field.lab.command("pam", "OptOut")
    field.clear()
    field.text(f"HALT {AREA}")
    notices = [e for e in field.lab.sms.outbox if "SAFETY" in e.message.body]
    assert [str(e.message.to.value) for e in notices if e.message.to] == ["+14165550103"]  # dora
    feed = field.lab.feed()
    assert any("user:pam by the feed only (opted out)" in line for line in feed)
    assert any(x.startswith("Alert for admins: ") and "permit authority" in x for x in feed)


def test_a_second_halt_replaces_the_plan_and_tells_the_parties_once(field: Field) -> None:
    field.permit()
    field.text(f"HALT {AREA}")
    assert len(field.safety()) == 3
    first = field.plan_row(field.binding("uma"))
    field.clear()
    field.text(f"HALT {AREA}")
    again = field.plan_row(field.binding("uma"))
    assert field.safety() == []  # nobody is told twice
    assert [b for b in field.sent() if ECHO in b] and again.nonce != first.nonce
    assert field.count("ch_session") == 1


def test_a_changed_set_tells_only_the_parties_of_the_new_permit(field: Field) -> None:
    one = field.permit()
    field.text(f"HALT {field.key(one)}")
    two = field.permit(area="yard 2")
    field.clear()
    field.text(f"HALT {AREA}")  # still the first permit only: nothing new
    assert field.safety() == []
    field.text(f"HALT {field.key(two)}")
    told = field.safety()
    assert len(told) == 3 and all(field.key(two) in b and field.key(one) not in b for b in told)


def test_halt_no_halt_tells_the_parties_of_a_permit_once(field: Field) -> None:
    field.permit()
    field.text(f"HALT {AREA}")
    assert len(field.safety()) == 3
    field.text("NO")
    field.clear()
    field.text(f"HALT {AREA}")  # a new plan, a new echo: the parties are not woken again
    assert field.safety() == []
    assert field.sent()[0] == render(HALT_TOLD)  # the sender is told the site was told
    assert len([b for b in field.sent() if ECHO in b]) == 1 and field.plan("uma") is not None


def test_a_repeat_after_the_window_tells_the_parties_again(field: Field) -> None:
    field.permit()
    field.text(f"HALT {AREA}")
    field.lab.clock.advance(hours=71, minutes=59)
    field.clear()
    field.text(f"HALT {AREA}")
    assert field.safety() == []  # still inside channel.inbound_dedupe_hours (72)
    field.lab.clock.advance(minutes=2)
    field.clear()
    field.text(f"HALT {AREA}")
    assert len(field.safety()) == 3  # the window has passed: safety first


def test_a_second_sender_naming_the_same_permit_does_not_wake_the_parties_again(
    field: Field,
) -> None:
    permit = field.permit()
    field.text(f"HALT {AREA}")
    assert len(field.safety()) == 3
    field.clear()
    field.ctext(f"HALT {field.key(permit)}")  # rob, by chat, naming the permit by its key
    assert field.safety() == []
    told, echo = field.lab.chat.outbox  # rob still gets the fixed line, then the echo (the last)
    assert told.message.body == render(HALT_TOLD) and ECHO in echo.message.body
    assert [a.id for a in echo.message.actions] == [ACTION_CONFIRM, ACTION_DECLINE]
    plan = field.plan("rob")
    assert plan is not None and plan.permits == (permit,)
    field.press(ACTION_CONFIRM, field.echo_ref())  # and the press still suspends as rob
    assert field.state(permit) == "Suspended"


def test_a_new_permit_is_told_though_another_one_was_told_a_moment_ago(field: Field) -> None:
    one = field.permit()
    field.text(f"HALT {field.key(one)}")
    two = field.permit(area="yard 2")
    field.clear()
    field.text("HALT yard 2")
    told = field.safety()
    assert len(told) == 3 and all(field.key(two) in b for b in told)
    assert render(HALT_TOLD) not in field.sent()  # something new was told: no such line


def test_a_repeat_names_the_site_as_told_only_when_every_permit_was(field: Field) -> None:
    one = field.permit()
    field.text(f"HALT {field.key(one)}")
    two = field.permit()  # same area: HALT <area> now names both
    field.clear()
    field.text(f"HALT {AREA}")
    assert len(field.safety()) == 3 and all(field.key(two) in b for b in field.safety())
    assert render(HALT_TOLD) not in field.sent()
    field.clear()
    field.text(f"HALT {AREA}")
    line, echo = field.sent()  # the fixed line, then the echo naming both permits
    assert line == render(HALT_TOLD) and field.key(one) in echo and field.key(two) in echo


def test_a_party_who_was_feed_only_is_judged_again(field: Field) -> None:
    field.permit()
    field.lab.command("pam", "OptOut")
    field.text(f"HALT {AREA}")
    field.lab.command("pam", "OptIn")
    field.clear()
    field.text(f"HALT {AREA}")
    to = [
        str(e.message.to.value)
        for e in field.lab.sms.outbox
        if "SAFETY" in e.message.body and e.message.to
    ]
    assert to == ["+14165550102"]  # pam was never reached, so pam is told now; dora and sue not


def _texted(field: Field) -> list[str]:
    """The numbers and chat ids that were sent a safety notice since the last ``clear``."""
    notices = field.lab.sms.outbox + field.lab.chat.outbox
    return sorted(
        str(e.message.to.value) for e in notices if "SAFETY" in e.message.body and e.message.to
    )


def test_a_permit_suspended_and_reinstated_tells_the_parties_again(field: Field) -> None:
    permit = field.permit()
    field.text(f"HALT {AREA}")
    assert len(field.safety()) == 3
    field.text("Y")  # the sender suspends it
    assert field.state(permit) == "Suspended"
    field.lab.clock.advance(hours=2)
    field.lab.world.call("sue", "ResumePermit", permit=permit)  # reinstated; the hazard returns
    field.changed(permit)
    field.clear()
    field.text(f"HALT {AREA}")  # inside the 72 h window, but the permit is not the one told of
    assert len(field.safety()) == 3
    assert render(HALT_TOLD) not in field.sent() and [b for b in field.sent() if ECHO in b]


def test_an_edit_of_the_permit_wakes_the_parties_once_more_and_no_edit_does_not(
    field: Field,
) -> None:
    permit = field.permit()
    field.text(f"HALT {AREA}")
    field.text("NO")
    field.clear()
    field.text(f"HALT {AREA}")  # no change of the permit record: still told
    assert field.safety() == [] and render(HALT_TOLD) in field.sent()
    field.lab.clock.advance(minutes=5)
    field.changed(permit)  # an edit unrelated to the hazard: the safe direction is to tell again
    field.lab.clock.advance(minutes=1)
    field.clear()
    field.text(f"HALT {AREA}")
    assert len(field.safety()) == 3 and render(HALT_TOLD) not in field.sent()
    field.clear()
    field.text(f"HALT {AREA}")  # and that notice is the newer one: once more told
    assert field.safety() == [] and render(HALT_TOLD) in field.sent()


def test_a_failed_first_send_is_judged_again(field: Field) -> None:
    field.permit()
    real = field.lab.sms.send

    def send(message: Any) -> Any:
        if "SAFETY" in message.body and message.to is not None and message.to.value == PHONE_B:
            raise SendFailed("down")
        return real(message)

    field.lab.sms.send = send  # type: ignore[method-assign]
    field.text(f"HALT {AREA}")
    assert _texted(field) == sorted([PHONE_C, "u-1001"])  # pam's send failed
    field.lab.sms.send = real  # type: ignore[method-assign]
    field.clear()
    field.text(f"HALT {AREA}")
    assert _texted(field) == [PHONE_B]  # pam now; dora and sue were told and are not


def test_a_party_unbound_before_the_first_notice_is_never_counted_as_told(
    field: Field,
) -> None:
    field.permit()
    field.lab.command("pam", "EndBinding", binding_id=field.binding("pam"))
    field.text(f"HALT {AREA}")
    assert _texted(field) == [PHONE_C, "u-1001"]  # pam has no route; dora and sue are told
    field.clear()
    field.text(f"HALT {AREA}")
    assert _texted(field) == []  # pam still has none; the others are not woken again
    assert render(HALT_TOLD) not in field.sent()  # and pam was never told: not "already told"
    alerts = [x for x in field.lab.feed() if x.startswith("Alert for admins: ")]
    assert len(alerts) == 2 and all(
        "user:pam by the feed only (no bound address)" in x for x in alerts
    )


def test_a_party_unbound_after_the_first_notice_is_not_texted_again(field: Field) -> None:
    field.permit()
    field.text(f"HALT {AREA}")
    field.lab.command("pam", "EndBinding", binding_id=field.binding("pam"))
    field.clear()
    field.text(f"HALT {AREA}")
    assert _texted(field) == []  # pam has no route now and was told once: nobody is texted
    assert field.sent()[0] == render(HALT_TOLD)


def test_an_account_that_issued_a_permit_is_its_own_party(field: Field) -> None:
    field.permit()
    field.text(f"HALT {AREA}")
    assert len(field.safety()) == 3  # pam, dora and sue
    world = field.lab.world
    world.person("quinn", ("user", "document_controller"), grant="superuser")
    field.lab.bind("quinn", field.lab.sms, "+1 416 555 0104")
    other = world.approved(area="yard 2")
    world.issue(other, who="quinn")  # a second authority, with a permit of their own
    field.stamp(other, field.lab.clock.now - timedelta(days=1))
    field.clear()
    field.ctext(f"HALT {field.key(other)}")
    assert _texted(field) == sorted([PHONE_B, PHONE_C, "u-1001", "+14165550104"])
    field.clear()
    field.ctext(f"HALT {AREA}")  # the first permit: quinn has not been told of it, the rest were
    assert _texted(field) == ["+14165550104"]


def test_a_binding_is_limited_to_a_few_halts_an_hour(field: Field) -> None:
    from tl_core.channels.notify.templates import HALT_LIMIT
    from tl_core.channels.stopwork.halt import MAX_PER_HOUR

    field.permit()
    for _ in range(MAX_PER_HOUR):
        field.text(f"HALT {AREA}")
    field.clear()
    before = field.plan_row(field.binding("uma"))
    assert field.text(f"HALT {AREA}") is Received.HANDLED
    assert field.bodies(field.lab.sms) == [render(HALT_LIMIT)] and field.lab.chat.outbox == []
    assert field.plan_row(field.binding("uma")).nonce == before.nonce  # no new plan
    field.clear()
    field.ctext(f"HALT {AREA}")  # another binding has its own count
    assert len([b for b in field.sent() if ECHO in b]) == 1
    field.lab.clock.advance(hours=1, minutes=1)
    field.clear()
    field.text(f"HALT {AREA}")
    assert [b for b in field.sent() if ECHO in b]  # the hour has passed


def test_the_limit_never_refuses_a_first_notice_about_a_new_permit(field: Field) -> None:
    from tl_core.channels.notify.templates import HALT_LIMIT
    from tl_core.channels.stopwork.halt import MAX_PER_HOUR

    permits = [field.permit(area=f"yard {i}") for i in range(MAX_PER_HOUR + 1)]
    for permit in permits:  # six distinct permits in one hour: every one tells its parties
        field.clear()
        field.text(f"HALT {field.key(permit)}")
        told = field.safety()
        assert len(told) == 3 and all(field.key(permit) in b for b in told)
        assert [b for b in field.sent() if ECHO in b] and render(HALT_LIMIT) not in field.sent()
    field.clear()  # six echoes in the hour: a repeat of a permit already told is refused
    before = field.plan_row(field.binding("uma"))
    field.text(f"HALT {field.key(permits[0])}")
    assert field.bodies(field.lab.sms) == [render(HALT_LIMIT)]
    assert field.plan_row(field.binding("uma")).nonce == before.nonce
    assert field.safety() == [] and field.lab.chat.outbox == []
    late = field.permit(area="yard 9")  # but a new permit is told at once
    field.clear()
    field.text(f"HALT {field.key(late)}")
    assert len(field.safety()) == 3 and [b for b in field.sent() if ECHO in b]
    field.clear()  # a line naming the told permit and the new one tells about the new one
    more = field.permit(area="yard 9")
    field.text("HALT yard 9")
    assert len(field.safety()) == 3 and all(field.key(more) in b for b in field.safety())


def test_a_y_or_no_press_is_not_limited(field: Field) -> None:
    from tl_core.channels.notify.templates import HALT_LIMIT
    from tl_core.channels.stopwork.halt import MAX_PER_HOUR

    permit = field.permit()
    for _ in range(MAX_PER_HOUR):
        field.text(f"HALT {AREA}")
    field.clear()
    for _ in range(8):  # an answer is no HALT: never counted, never refused
        field.text("NO")
    assert render(HALT_LIMIT) not in field.sent()
    field.text(f"HALT {AREA}")  # the cap is on: this repeat is refused ...
    assert field.bodies(field.lab.sms)[-1] == render(HALT_LIMIT) and field.plan("uma") is None
    field.lab.clock.advance(hours=1, minutes=1)
    field.text(f"HALT {AREA}")  # ... until the hour has passed; a plan is shown again
    field.text("Y")  # and the answer works
    assert field.state(permit) == "Suspended"


def test_the_limit_counts_echoes_sent_not_lines_that_name_no_permit(field: Field) -> None:
    field.permit()
    for _ in range(8):
        field.text("HALT north yard")
    field.clear()
    field.text(f"HALT {AREA}")
    assert [b for b in field.sent() if ECHO in b]


def test_the_echo_has_the_two_buttons_where_the_adapter_has_buttons_and_none_by_sms(
    field: Field,
) -> None:
    field.permit()
    field.text(f"HALT {AREA}")
    field.ctext(f"HALT {AREA}")
    (by_sms,) = [e for e in field.lab.sms.outbox if ECHO in e.message.body]
    (by_chat,) = [e for e in field.lab.chat.outbox if ECHO in e.message.body]
    assert by_sms.message.actions == ()
    assert [(a.id, a.label) for a in by_chat.message.actions] == [
        (ACTION_CONFIRM, "Suspend"),
        (ACTION_DECLINE, "Cancel"),
    ]


def test_the_echo_ref_is_in_the_plan_and_the_plan_lives_ten_minutes_of_the_clock(
    field: Field,
) -> None:
    field.permit()
    field.ctext(f"HALT {AREA}")
    row = field.plan_row(field.binding("rob"))
    assert field.echo_ref() in str(row.plan_json) and not row.used
    assert (as_time(row.expires_at) - field.lab.clock.now).total_seconds() == 600
    plan = field.plan("rob")
    assert plan is not None and plan.echo_ref == field.echo_ref()


def test_an_echo_that_could_not_be_sent_voids_the_plan(field: Field) -> None:
    field.permit()
    real = field.lab.sms.send

    def send(message: Any) -> Any:
        if ECHO in message.body:
            raise SendFailed("down")
        return real(message)

    field.lab.sms.send = send  # type: ignore[method-assign]
    field.text(f"HALT {AREA}")
    assert len(field.safety()) == 3  # the parties were told
    assert field.plan_row(
        field.binding("uma")
    ).used  # a Y confirms nothing the sender was not shown
    assert field.plan("uma") is None


def test_an_opted_out_binding_gets_the_single_opt_out_line_and_nothing_else(field: Field) -> None:
    field.permit()
    field.lab.command("uma", "OptOut")
    field.clear()
    assert field.text(f"HALT {AREA}") is Received.DROPPED  # receive runs nothing
    assert field.bodies(field.lab.sms) == [render(OPTOUT_CONFIRM)]
    assert field.plan_row(field.binding("uma")) is None and field.lab.chat.outbox == []


def test_the_handler_itself_refuses_an_opted_out_binding(field: Field) -> None:
    field.permit()
    field.lab.command("uma", "OptOut")
    field.clear()
    sent = field.call("halt", "uma", Parsed("halt", AREA.upper()))
    assert sent.sent and field.bodies(field.lab.sms) == [render(OPTOUT_CONFIRM)]
    assert field.plan_row(field.binding("uma")) is None and field.lab.chat.outbox == []


def test_the_handler_does_nothing_while_the_kill_switch_is_on(field: Field) -> None:
    field.permit()
    field.lab.set("channel.kill_switch", True)
    field.clear()
    sent = field.call("halt", "uma", Parsed("halt", AREA.upper()))
    assert not sent.sent and sent.reason == "kill_switch"
    assert field.sent() == [] and field.plan_row(field.binding("uma")) is None
    assert field.suspended() == []


def test_a_lone_surrogate_in_the_target_is_cleaned_before_any_database_use(field: Field) -> None:
    permit = field.permit()
    sent = field.call("halt", "uma", Parsed("halt", "CRANE ZONE B\ud800"))
    assert sent.sent
    plan = field.plan("uma")  # the cleaned text is the area: it names the permit
    assert plan is not None and plan.permits == (permit,)


def test_a_surrogate_inside_the_target_is_no_error_and_names_nothing(field: Field) -> None:
    field.permit()
    sent = field.call("halt", "uma", Parsed("halt", "CRANE\ud800ZONE B"))
    assert sent.sent and field.bodies(field.lab.sms) == [render(HALT_NONE)]


# --- the typed words, not the folded parse (README D13) --------------------------------------


def test_the_area_is_matched_on_the_words_typed_after_halt_not_on_the_folded_parse(
    field: Field,
) -> None:
    accented = field.permit(area="Zone sécurisée")
    plain = field.permit(area="Zone securisee")
    field.text("HALT zone sécurisée")
    plan = field.plan("uma")
    assert plan is not None and plan.permits == (accented,)  # not the plain one as well
    field.text("HALT Zone SECURISEE")
    plan = field.plan("uma")
    assert plan is not None and plan.permits == (plain,)


def test_an_edge_mark_typed_is_part_of_the_area_but_not_the_separator_after_halt(
    field: Field,
) -> None:
    dotted, bare = field.permit(area="Yard 2."), field.permit(area="Yard 2")
    field.text("HALT: yard 2.")
    plan = field.plan("uma")
    assert plan is not None and plan.permits == (dotted,)
    field.text("halt - Yard 2")
    plan = field.plan("uma")
    assert plan is not None and plan.permits == (bare,)


@pytest.mark.parametrize(
    "raw,want",
    [
        ("HALT crane zone B", "crane zone B"),
        ("  halt:  Crane Zone B ", "Crane Zone B"),
        ("Halt-zone sécurisée.", "zone sécurisée."),
        ("ＨＡＬＴ crane", "crane"),
        ("H\u200bALT crane", "crane"),
        ("HALT\u0301 crane", "crane"),
        ("HALT", ""),
    ],
)
def test_the_typed_target_is_what_follows_the_verb_cleaned(
    field: Field, raw: str, want: str
) -> None:
    from dataclasses import replace

    from tl_core.channels.grammar import parse_line
    from tl_core.channels.notify.reply import Sent

    seen: list[str] = []

    def record(uow: Any, ctx: Any, parsed: Any) -> Any:
        seen.append(typed_target(replace(ctx, text=raw), parsed))
        return Sent("help", False)  # nothing is sent

    field.text(raw, with_={"halt": record})
    assert parse_line(raw).kind == "halt"
    assert seen == [want]


def test_only_a_halt_carries_the_text_and_it_is_not_in_the_repr(field: Field) -> None:
    seen: list[Any] = []

    def spy(uow: Any, ctx: Any, parsed: Any) -> Any:
        seen.append((parsed.kind, ctx.text, repr(ctx)))
        from tl_core.channels.notify.reply import Sent

        return Sent("help", False)

    field.text("HALT crane zone B", with_={"halt": spy})
    field.text("Y", with_={"confirm": spy})
    field.text("NO", with_={"decline": spy})
    assert [(k, t) for k, t, _ in seen] == [
        ("halt", "HALT crane zone B"),
        ("confirm", None),
        ("decline", None),
    ]
    assert all("crane" not in r for _, _, r in seen)


# --- a redelivered HALT (the replay row gone) is a new plan and the first press is dead ------


def test_a_redelivered_halt_without_its_replay_row_makes_a_fresh_plan_and_kills_the_old_press(
    field: Field,
) -> None:
    from sqlalchemy import text
    from tl_adapters.db import open_uow

    permit = field.permit()
    field.ctext(f"HALT {AREA}", provider_message_id="h-1")
    first_ref, first = field.echo_ref(), field.plan_row(field.binding("rob"))
    with open_uow(field.lab.db) as uow:
        uow.conn().execute(text("DELETE FROM int_replay"))
    field.clear()
    field.ctext(f"HALT {AREA}", provider_message_id="h-1")  # the same message again
    second_ref, second = field.echo_ref(), field.plan_row(field.binding("rob"))
    assert second.nonce != first.nonce and second_ref != first_ref
    assert field.safety() == []  # the parties were told once
    field.clear()
    field.press(ACTION_CONFIRM, first_ref)  # the first echo's button is dead
    assert field.bodies(field.lab.chat) == [render(HALT_NOTHING)]
    assert field.suspended() == [] and field.state(permit) == "Active"
    field.press(ACTION_CONFIRM, second_ref)
    assert field.state(permit) == "Suspended"


def test_a_lone_surrogate_in_the_raw_text_is_cleaned_before_the_target_is_read() -> None:
    from types import SimpleNamespace

    ctx: Any = SimpleNamespace(text="HALT crane\ud800 zone")
    assert typed_target(ctx, Parsed("halt", "CRANE ZONE")) == "crane zone"
    assert typed_target(SimpleNamespace(text=None), Parsed("halt", "CRANE\ud800 ZONE")) == (  # type: ignore[arg-type]
        "CRANE ZONE"
    )
