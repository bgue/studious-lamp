"""``HALT``: the plan, the parties told first, the echo (P2-FIELD-S6b; README D13; Sec-6)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

from test_channels_stopwork_world import (  # noqa: E402, I001
    ACTION_CONFIRM,
    ACTION_DECLINE,
    AREA,
    PHONE_A,
    Field,
    chat,
    clock,
    db,
    field,
    sms,
)
from tl_core.channels.grammar import Parsed  # noqa: E402
from tl_core.channels.inbound import Received  # noqa: E402
from tl_core.channels.notify.caps import as_time  # noqa: E402
from tl_core.channels.notify.templates import (  # noqa: E402
    HALT_NONE,
    HALT_TOOMANY,
    HALT_WHICH,
    OPTOUT_CONFIRM,
    render,
)
from tl_core.channels.types import SendFailed  # noqa: E402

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


def test_a_plan_after_a_cancelled_plan_tells_the_parties_again(field: Field) -> None:
    field.permit()
    field.text(f"HALT {AREA}")
    field.text("NO")
    field.clear()
    field.text(f"HALT {AREA}")
    assert len(field.safety()) == 3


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
