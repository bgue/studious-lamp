"""``YES <code>`` and the buttons of a form's review: one plan, keyed, once, as the sender
(P2-SITEFORMS-S5; ADR-0037 d5, d9, d14; plan rows Sec-2, Sec-3, Sec-6, Sec-17)."""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.auth import accounts, audit  # noqa: E402
from tl_core.auth.queries import find_account  # noqa: E402
from tl_core.channels.formplan import code, handle_press, handle_yes  # noqa: E402
from tl_core.channels.grammar import Parsed  # noqa: E402
from tl_core.channels.inbound import Received  # noqa: E402
from tl_core.channels.notify.templates import (
    FORM_CHANGED,
    FORM_EXPIRED,
    FORM_LOCKED,
    FORM_REFUSED,
    FORM_VOID,
    FORM_WRONG,
    HALT_ECHO,  # noqa: E402
    HALT_NOTHING,
    HELP,
    render,
)
from tl_testkit.channels.formplan_world import (  # noqa: E402, I001
    CHAT_A,
    CHAT_B,
    FormField,
    Review,
    chat,
    clock,
    db,
    form_field,
    sms,
)

__all__ = ["chat", "clock", "db", "form_field", "sms"]
EXPIRED = render(FORM_EXPIRED)
CHANGED = render(FORM_CHANGED)
REFUSED = render(FORM_REFUSED)
VOID = render(FORM_VOID)
LOCKED = render(FORM_LOCKED)
NOTHING = render(HALT_NOTHING)


def wrong(left: int) -> str:
    return render(FORM_WRONG, tries=left)


def fresh(field: FormField, who: str = "uma", **kw: Any) -> tuple[Review, Review]:
    """Two reviews in a row for ``who`` whose typed codes differ: (the old one, the current)."""
    for _ in range(20):
        old = field.review(who, **kw)
        new = field.review(who, **kw)
        if old.typed != new.typed:
            return old, new
    raise AssertionError  # pragma: no cover


def sms_lines(field: FormField) -> list[str]:
    return field.bodies(field.lab.sms)


def permits(field: FormField) -> list[Any]:
    """The permits requested by a text (the world's own setup requests have source ``test``)."""
    return [e for e in field.events("Permit.Requested") if str(e.source).startswith("channel:")]


# --- the right code, once -------------------------------------------------------------------


def test_the_right_code_confirms_once_as_the_sender_with_the_channel_source(
    form_field: FormField,
) -> None:
    review = form_field.review()
    assert form_field.text(f"YES {review.typed}", provider_message_id="m-1") is Received.HANDLED
    assert len(form_field.run.calls) == 1
    (event,) = permits(form_field)
    binding = form_field.binding("uma")
    assert (event.actor, event.source, event.correlation_id) == (
        "user:uma",
        f"channel:{binding}",
        "channel:m-1",
    )
    assert form_field.run.calls == [(binding, "fill-1", "m-1")]  # the binding's, not the message's
    assert form_field.form_plan("uma") is None and form_field.plan_row(binding).used
    assert form_field.tries_today("uma") == 0


def test_a_redelivered_message_writes_nothing_and_a_second_yes_is_expired(
    form_field: FormField,
) -> None:
    review = form_field.review()
    form_field.text(f"YES {review.typed}", provider_message_id="m-1")
    before = form_field.count("events")
    assert form_field.text(f"YES {review.typed}", provider_message_id="m-1") is Received.DUPLICATE
    assert form_field.count("events") == before and len(form_field.run.calls) == 1
    form_field.clear()
    form_field.text(f"YES {review.typed}", provider_message_id="m-2")
    assert sms_lines(form_field) == [EXPIRED]
    assert len(permits(form_field)) == 1 and len(form_field.run.calls) == 1
    assert form_field.tries_today("uma") == 0  # an expired plan counts nothing


def test_a_message_that_already_acted_writes_nothing_twice(form_field: FormField) -> None:
    """The message id is the dedupe even without the replay row: an event of this binding with this
    message's correlation id means it acted."""
    first = form_field.review()
    form_field.direct(handle_yes_with(form_field), "uma", Parsed("yes", first.typed))
    assert len(permits(form_field)) == 1
    again = form_field.review()
    form_field.clear()
    form_field.direct(handle_yes_with(form_field), "uma", Parsed("yes", again.typed))
    assert len(permits(form_field)) == 1 and len(form_field.run.calls) == 1
    assert sms_lines(form_field) == [EXPIRED]
    assert form_field.form_plan("uma") is not None  # the new plan was not consumed


def handle_yes_with(field: FormField) -> Any:
    def call(uow: Any, ctx: Any, parsed: Parsed) -> Any:
        return handle_yes(uow, ctx, parsed, field.run)

    return call


# --- wrong codes ------------------------------------------------------------------------------


def test_a_code_of_another_binding_another_fill_or_an_old_nonce_is_wrong(
    form_field: FormField,
) -> None:
    mine = form_field.review("uma", fill="fill-1")
    theirs = form_field.review("pam", fill="fill-1")
    other_fill = code.typed_code(*key_args(form_field, "uma", "fill-2", mine))
    assert len({mine.typed, theirs.typed, other_fill}) == 3
    for supplied, left in ((theirs.typed, 2), (other_fill, 1)):
        form_field.clear()
        form_field.text(f"YES {supplied}")
        assert sms_lines(form_field) == [wrong(left)]
    assert form_field.run.calls == [] and permits(form_field) == []
    old, new = fresh(form_field, "pam")
    form_field.text("YES " + old.typed, sender="+14165550102")
    assert permits(form_field) == [] and form_field.attempts("pam") == 1
    assert form_field.tries_today("pam") == 1 and new.typed != old.typed


def key_args(field: FormField, who: str, fill: str, review: Review) -> tuple[Any, ...]:
    with open_uow(field.lab.db, readonly=True) as uow:
        from tl_core.channels.notify.send import binding as bound_of

        found = bound_of(uow.conn(), field.binding(who))
        assert found is not None
        key = code.server_key(uow.conn(), found, field.lab.clock.now)
    return (key, field.binding(who), fill, review.plan.digest, review.plan.nonce)


def test_three_wrong_tries_void_the_plan_even_for_the_right_code(form_field: FormField) -> None:
    review = form_field.review()
    bad = form_field.wrong_code(review)
    for left in (2, 1):
        form_field.clear()
        form_field.text(f"YES {bad}")
        assert sms_lines(form_field) == [wrong(left)]
    form_field.clear()
    form_field.text(f"YES {bad}")
    assert sms_lines(form_field) == [VOID]
    assert form_field.form_plan("uma") is None
    form_field.clear()
    form_field.text(f"YES {review.typed}")
    assert sms_lines(form_field) == [EXPIRED] and permits(form_field) == []
    assert form_field.run.calls == [] and form_field.tries_today("uma") == 3


@pytest.mark.parametrize("message", ["YES", "YES 4821 now", "YES " + "9" * 40, "yes ab-cd"])
def test_a_yes_with_no_usable_code_is_a_wrong_try(form_field: FormField, message: str) -> None:
    form_field.review()
    form_field.text(message)
    assert sms_lines(form_field) == [wrong(2)] and form_field.run.calls == []


def test_a_right_code_adds_no_try_and_does_not_reset_the_day(form_field: FormField) -> None:
    review = form_field.review()
    form_field.text(f"YES {form_field.wrong_code(review)}")
    form_field.text(f"YES {review.typed}")
    assert len(permits(form_field)) == 1 and form_field.tries_today("uma") == 1
    assert form_field.attempts("uma") == 1  # the plan's own count stays; the day's was not reset


# --- the day lock -----------------------------------------------------------------------------


def lock_up(field: FormField) -> Review:
    """Ten wrong tries over four plans; the last plan is live and unvoided."""
    for _ in range(3):
        review = field.review()
        for _ in range(3):
            field.text(f"YES {field.wrong_code(review)}")
    review = field.review()
    field.text(f"YES {field.wrong_code(review)}")
    assert field.tries_today("uma") == 10
    return review


def test_ten_wrong_tries_in_a_day_lock_and_the_next_utc_day_unlocks(form_field: FormField) -> None:
    review = lock_up(form_field)
    form_field.clear()
    form_field.text(f"YES {review.typed}")  # the right code, the eleventh message
    assert sms_lines(form_field) == [LOCKED]
    assert permits(form_field) == [] and form_field.tries_today("uma") == 10
    form_field.lab.clock.advance(hours=1)  # still the same UTC day: still locked
    form_field.clear()
    form_field.text(f"YES {review.typed}")
    assert sms_lines(form_field) == [LOCKED]
    now = form_field.lab.clock.now
    midnight = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), tzinfo=UTC)
    form_field.lab.clock.set(midnight + timedelta(minutes=1))
    review = form_field.review()
    form_field.text(f"YES {review.typed}")
    assert len(permits(form_field)) == 1


def test_a_sign_in_after_the_lock_lifts_it_but_one_before_does_not(form_field: FormField) -> None:
    review = lock_up(form_field)
    with open_uow(form_field.lab.db) as uow:
        found = find_account(uow.conn(), username="uma")
        assert found is not None
        audit.record(
            uow.conn(),
            "sign_in_ok",
            now=form_field.lab.clock.now - timedelta(minutes=5),  # before the lock
            username_key="uma",
            account_id=found.account_id,
        )
    form_field.clear()
    form_field.text(f"YES {review.typed}")
    assert sms_lines(form_field) == [LOCKED]
    form_field.lab.clock.advance(minutes=1)
    with open_uow(form_field.lab.db) as uow:
        audit.record(
            uow.conn(),
            "sign_in_ok",
            now=form_field.lab.clock.now,
            username_key="uma",
            account_id=found.account_id,
        )
    form_field.lab.clock.advance(seconds=1)
    form_field.clear()
    form_field.text(f"YES {review.typed}")
    assert len(permits(form_field)) == 1 and form_field.tries_today("uma") == 0


def test_the_lock_is_per_binding(form_field: FormField) -> None:
    lock_up(form_field)
    other = form_field.review("pam")
    form_field.text(f"YES {other.typed}", sender="+14165550102")
    assert len(permits(form_field)) == 1


def test_a_press_is_locked_too(form_field: FormField) -> None:
    for _ in range(3):
        review = form_field.review("rob", echo="echo-r")
        for _ in range(3):
            form_field.ctext(f"YES {form_field.wrong_code(review)}")
    review = form_field.review("rob", echo="echo-r")
    form_field.ctext(f"YES {form_field.wrong_code(review)}")
    assert form_field.tries_today("rob") == 10
    form_field.clear()
    assert form_field.press(review.send(), "echo-r") is Received.HANDLED
    assert form_field.bodies(form_field.lab.chat) == [LOCKED] and permits(form_field) == []


# --- the press --------------------------------------------------------------------------------


def test_a_press_on_the_recorded_echo_with_its_press_id_confirms_once(
    form_field: FormField,
) -> None:
    review = form_field.review("rob", echo="echo-r")
    form_field.clear()
    assert form_field.press(review.send(), "echo-r") is Received.HANDLED
    (event,) = permits(form_field)
    assert (event.actor, event.source) == ("user:rob", f"channel:{form_field.binding('rob')}")
    form_field.clear()
    form_field.press(review.send(), "echo-r")
    assert form_field.bodies(form_field.lab.chat) == [EXPIRED] and len(permits(form_field)) == 1


def test_a_press_on_another_message_a_stale_id_or_a_first_echo_is_a_wrong_try(
    form_field: FormField,
) -> None:
    old = form_field.review("rob", echo="echo-1")
    new = form_field.review("rob", echo="echo-2")  # a new review: the old echo is stale
    assert old.press != new.press
    for action, ref in ((new.send(), "echo-other"), (old.send(), "echo-2"), (old.send(), "echo-1")):
        form_field.clear()
        form_field.press(action, ref)
        assert form_field.bodies(form_field.lab.chat) in ([CHANGED], [VOID]), (action, ref)
    assert permits(form_field) == [] and form_field.run.calls == []
    assert form_field.tries_today("rob") == 3 and form_field.form_plan("rob") is None


def test_a_press_with_no_recorded_echo_is_a_wrong_try(form_field: FormField) -> None:
    review = form_field.review("rob")  # no echo ref recorded
    form_field.clear()
    form_field.press(review.send(), "echo-r")
    assert form_field.bodies(form_field.lab.chat) == [CHANGED] and permits(form_field) == []
    assert form_field.tries_today("rob") == 1


def test_a_press_on_another_senders_review_counts_on_the_presser_and_never_on_the_owner(
    form_field: FormField,
) -> None:
    review = form_field.review("rob", echo="echo-r")
    form_field.clear()
    # ``sue`` is bound and has no plan: she presses the button of rob's review
    assert form_field.press(review.send(), "echo-r", sender=CHAT_A) is Received.HANDLED
    assert form_field.bodies(form_field.lab.chat) == [EXPIRED]  # what a dead review gets
    assert permits(form_field) == [] and form_field.run.calls == []
    assert form_field.attempts("rob") == 0 and form_field.tries_today("rob") == 0  # owner untouched
    assert form_field.tries_today("sue") == 1
    for _ in range(5):  # the owner's plan survives any number of presses of the others
        form_field.press(review.send(), "echo-r", sender=CHAT_A)
    assert form_field.attempts("rob") == 0 and form_field.tries_today("rob") == 0
    assert form_field.tries_today("sue") == 6 and form_field.form_plan("rob") is not None
    form_field.clear()
    form_field.press(review.send(), "echo-r", sender=CHAT_B)  # rob still confirms his own review
    assert len(permits(form_field)) == 1 and form_field.run.calls != []


def test_ten_presses_on_another_review_lock_the_presser_and_not_the_owner(
    form_field: FormField,
) -> None:
    review = form_field.review("rob", echo="echo-r")
    for _ in range(10):
        form_field.press(review.send(), "echo-r", sender=CHAT_A)
    assert form_field.tries_today("sue") == 10 and form_field.tries_today("rob") == 0
    form_field.clear()
    form_field.press(review.send(), "echo-r", sender=CHAT_A)
    assert form_field.bodies(form_field.lab.chat) == [LOCKED]  # sue's own form replies are paused
    form_field.clear()
    form_field.press(review.send(), "echo-r", sender=CHAT_B)  # rob's are not
    assert len(permits(form_field)) == 1


def test_a_press_on_another_review_gets_the_same_reply_live_dead_or_unknown(
    form_field: FormField,
) -> None:
    """No oracle on another person's plan: a live review, a voided one, a used one and a message
    nobody holds all answer the one ``form.expired`` line."""
    answers: list[list[str]] = []

    def sue_presses(action: str, ref: str) -> None:
        form_field.clear()
        assert form_field.press(action, ref, sender=CHAT_A) is Received.HANDLED
        answers.append(form_field.bodies(form_field.lab.chat))

    live = form_field.review("rob", echo="echo-live")
    sue_presses(live.send(), "echo-live")
    voided = form_field.review("rob", echo="echo-void")
    for _ in range(3):
        form_field.ctext(f"YES {form_field.wrong_code(voided)}")
    assert form_field.form_plan("rob") is None
    sue_presses(voided.send(), "echo-void")
    used = form_field.review("rob", echo="echo-used")
    form_field.press(used.send(), "echo-used")
    assert form_field.form_plan("rob") is None and len(permits(form_field)) == 1
    sue_presses(used.send(), "echo-used")
    sue_presses(f"fsend:{'0' * 16}", "echo-none")
    assert answers == [[EXPIRED]] * 4
    assert (
        form_field.tries_today("sue") == 1 and form_field.tries_today("rob") == 3
    )  # live one only


def test_a_press_with_the_same_ref_on_another_adapter_is_not_another_review(
    form_field: FormField,
) -> None:
    """A review's ref is looked up on the presser's own adapter only: rob's echo ``echo-r`` is a
    chat ref, so a text-message sender pressing the same ref counts nothing anywhere."""
    form_field.review("rob", echo="echo-r")
    with open_uow(form_field.lab.db, readonly=True) as uow:
        from tl_core.channels.formplan import store as plans

        conn, now = uow.conn(), form_field.lab.clock.now
        sue, uma = form_field.binding("sue"), form_field.binding("uma")
        assert plans.foreign_echo(conn, "fake-chat", sue, "echo-r", now)
        assert not plans.foreign_echo(conn, "fake-sms", uma, "echo-r", now)
        assert not plans.foreign_echo(conn, "fake-chat", form_field.binding("rob"), "echo-r", now)
        assert not plans.foreign_echo(conn, "fake-chat", sue, "", now)


def test_a_press_of_a_review_nobody_holds_is_expired_and_counts_nothing(
    form_field: FormField,
) -> None:
    form_field.clear()
    form_field.press(f"fsend:{'0' * 16}", "echo-none", sender=CHAT_A)
    assert form_field.bodies(form_field.lab.chat) == [EXPIRED]
    assert form_field.tries_today("sue") == 0


def test_back_consumes_nothing_and_drop_claims_the_plan(form_field: FormField) -> None:
    review = form_field.review("rob", echo="echo-r")
    form_field.press(review.back(), "echo-r")
    assert form_field.run.backs == ["fill-1"] and form_field.form_plan("rob") is not None
    form_field.press(review.back(), "echo-r")  # again: nothing was consumed
    assert form_field.run.backs == ["fill-1", "fill-1"]
    form_field.press(review.drop(), "echo-r")
    assert form_field.run.drops == ["fill-1"] and form_field.form_plan("rob") is None
    form_field.clear()
    form_field.press(review.send(), "echo-r")
    assert form_field.bodies(form_field.lab.chat) == [EXPIRED] and permits(form_field) == []


def test_back_and_drop_check_the_sender_and_the_echo_like_send(form_field: FormField) -> None:
    review = form_field.review("rob", echo="echo-r")
    form_field.press(review.back(), "echo-other")
    form_field.press(review.drop(), "echo-r", sender=CHAT_A)
    form_field.press(f"fdrop:{'1' * 16}", "echo-r")
    assert form_field.run.backs == [] and form_field.run.drops == []
    # rob's two wrong presses are tries on his plan; sue's press of his review is one on her own day
    assert form_field.attempts("rob") == 2 and form_field.tries_today("rob") == 2
    assert form_field.tries_today("sue") == 1


# --- the run ------------------------------------------------------------------------------------


def test_a_run_that_raises_rolls_back_the_claim_and_the_sender_gets_no_reason(
    form_field: FormField,
) -> None:
    form_field.run.mode = "raise"
    review = form_field.review()
    form_field.clear()
    assert form_field.text(f"YES {review.typed}") is Received.HANDLED
    assert sms_lines(form_field) == [REFUSED]
    assert "secret" not in " ".join(sms_lines(form_field)) and permits(form_field) == []
    assert form_field.form_plan("uma") is not None  # the claim went with the savepoint
    assert form_field.tries_today("uma") == 0
    form_field.run.mode = "sent"
    form_field.text(f"YES {review.typed}")
    assert len(permits(form_field)) == 1


def test_a_refused_outcome_is_the_same_as_a_raise(form_field: FormField) -> None:
    form_field.run.mode = "refused"
    review = form_field.review()
    form_field.clear()
    form_field.text(f"YES {review.typed}")
    assert sms_lines(form_field) == [REFUSED] and form_field.form_plan("uma") is not None


def test_a_changed_target_releases_the_plan_only_when_a_new_review_may_follow(
    form_field: FormField,
) -> None:
    form_field.run.mode = "changed"
    review = form_field.review()
    form_field.text(f"YES {review.typed}")
    assert form_field.form_plan("uma") is None  # not asked to re-review: the claim stands
    form_field.run.rereview = True
    again = form_field.review()
    form_field.text(f"YES {again.typed}", provider_message_id="m-9")
    released = form_field.form_plan("uma")
    assert released is not None and released.nonce != again.plan.nonce
    form_field.text(f"YES {again.typed}", provider_message_id="m-10")  # the old code is dead
    assert permits(form_field) == [] and form_field.tries_today("uma") == 1


@pytest.mark.parametrize("how", ["disabled", "agent"])
def test_an_agent_or_a_disabled_account_is_refused_by_act_as_person(
    form_field: FormField, how: str
) -> None:
    review = form_field.review()
    with open_uow(form_field.lab.db) as uow:
        conn = uow.conn()
        if how == "disabled":
            found = find_account(conn, username="uma")
            assert found is not None
            accounts.disable(uow, account_id=found.account_id, by="svc:test", reason="test")
        else:
            conn.execute(
                text("UPDATE cur_channel_binding SET account = 'agent:uma' WHERE id = :b"),
                {"b": form_field.binding("uma")},
            )
    form_field.clear()
    form_field.text(f"YES {review.typed}")
    assert sms_lines(form_field) in ([REFUSED], [])  # an agent binding is not found as a sender
    assert permits(form_field) == []


# --- a bare Y, a HALT, and the standing ---------------------------------------------------------


def test_a_bare_y_and_the_halt_buttons_never_touch_a_form_plan(form_field: FormField) -> None:
    form_field.review("uma")
    form_field.review("rob", echo="echo-r")
    form_field.clear()
    form_field.text("Y")
    # a live form plan makes a bare Y an answer of the fill (U4b1 routing): with no fill handler
    # wired in this world it is the one help line, never a confirm and never a try
    assert sms_lines(form_field) == [render(HELP)] and form_field.form_plan("uma") is not None
    form_field.press("confirm", "echo-r")
    form_field.press("decline", "echo-r")
    assert form_field.form_plan("rob") is not None and permits(form_field) == []
    assert form_field.attempts("uma") == 0 and form_field.attempts("rob") == 0
    assert form_field.tries_today("uma") == 0 and form_field.tries_today("rob") == 0


def test_a_halt_replaces_a_form_plan_and_the_old_code_asks_the_stop_question(
    form_field: FormField,
) -> None:
    permit = form_field.permit()
    review = form_field.review("uma")
    form_field.text("HALT crane zone B")
    assert form_field.form_plan("uma") is None
    form_field.clear()
    form_field.text(f"YES {review.typed}")
    echo = render(HALT_ECHO, keys=[form_field.key(permit)])
    assert sms_lines(form_field) == [echo] and permits(form_field) == []
    assert form_field.tries_today("uma") == 0


def test_a_yes_over_a_halt_plan_asks_again_and_the_halt_plan_stays(form_field: FormField) -> None:
    permit = form_field.permit()
    form_field.text("HALT crane zone B")
    plan = form_field.plan("uma")
    assert plan is not None
    form_field.clear()
    form_field.text("YES 1234")
    echo = render(HALT_ECHO, keys=[form_field.key(permit)])
    assert sms_lines(form_field) == [echo] and form_field.plan("uma") == plan


def test_an_expired_plan_is_expired_at_its_life(form_field: FormField) -> None:
    review = form_field.review()
    form_field.lab.clock.advance(minutes=30)
    form_field.clear()
    form_field.text(f"YES {review.typed}")
    assert sms_lines(form_field) in ([EXPIRED], []) and permits(form_field) == []
    assert form_field.tries_today("uma") == 0


def test_a_wrong_code_on_an_expired_plan_counts_nothing(form_field: FormField) -> None:
    form_field.review()
    form_field.lab.clock.advance(minutes=30)  # no receive: the row is not pruned, only expired
    sent = form_field.direct(handle_yes_with(form_field), "uma", Parsed("yes", "0000"))
    assert sent is not None
    assert permits(form_field) == [] and form_field.tries_today("uma") == 0
    assert form_field.attempts("uma") == 0


def test_a_binding_that_cannot_act_gets_the_one_fixed_line_and_no_counter_change(
    form_field: FormField,
) -> None:
    review = form_field.review("uma")
    binding = form_field.binding("uma")
    bad = Parsed("yes", form_field.wrong_code(review))
    form_field.lab.command("uma", "OptOut")
    sent = form_field.direct(handle_yes_with(form_field), "uma", bad)
    assert not sent.sent and sent.reason == "opted_out"
    for state in ("notices_only", "ended", "pending"):
        with open_uow(form_field.lab.db) as uow:
            uow.conn().execute(
                text("UPDATE cur_channel_binding SET state = :s WHERE id = :b"),
                {"s": state, "b": binding},
            )
        sent = form_field.direct(handle_yes_with(form_field), "uma", bad)
        assert not sent.sent and sent.reason == "binding_state"
    assert form_field.tries_today("uma") == 0 and form_field.attempts("uma") == 0
    assert permits(form_field) == [] and sms_lines(form_field) == []


def test_receive_drops_a_form_reply_from_an_opted_out_binding(form_field: FormField) -> None:
    review = form_field.review("uma")
    form_field.lab.command("uma", "OptOut")
    form_field.clear()
    assert form_field.text(f"YES {review.typed}") is Received.DROPPED
    assert form_field.sent() == [] and permits(form_field) == []


def test_the_kill_switch_stops_the_confirm_and_keeps_the_plan(form_field: FormField) -> None:
    review = form_field.review("uma")
    form_field.lab.set("channel.kill_switch", True)
    sent = form_field.direct(handle_yes_with(form_field), "uma", Parsed("yes", review.typed))
    assert not sent.sent and sent.reason == "kill_switch"
    assert form_field.run.calls == [] and form_field.attempts("uma") == 0
    form_field.lab.set("channel.kill_switch", False)
    assert form_field.form_plan("uma") is not None


def test_a_press_handler_needs_a_press(form_field: FormField) -> None:
    form_field.review("uma")
    with pytest.raises(ValueError):
        form_field.direct(
            lambda uow, ctx, parsed: handle_press(uow, ctx, parsed, form_field.run),
            "uma",
            Parsed("yes"),
        )


# --- the seam in receive ------------------------------------------------------------------------


def test_with_no_form_handler_a_form_text_answers_help_and_is_never_posted(
    form_field: FormField,
) -> None:
    from tl_core.channels.notify.templates import HELP

    form_field.enable_threads()
    for body in ("YES 1234", "FORMS", "FILL 2", "BACK", "SKIP", "SAVE"):
        form_field.clear()
        got = form_field.sms(body, handlers={})
        assert got is Received.HELPED and sms_lines(form_field) == [render(HELP)], body
    assert form_field.posts() == []


def test_a_form_verb_goes_to_its_handler_with_the_parse(form_field: FormField) -> None:
    from tl_testkit.channels.inbound_world import Calls

    seen = Calls()
    got = form_field.sms("fill hot work", handlers={"form_verb": seen})
    assert got is Received.HANDLED
    ((ctx, parsed),) = seen.seen
    assert parsed == Parsed("fill", "HOT WORK") and ctx.binding.id == form_field.binding("uma")
    assert form_field.posts() == []  # the system line is for halt, Y and NO only


# --- the store ----------------------------------------------------------------------------------


def test_each_plan_kind_is_blind_to_the_other(form_field: FormField) -> None:
    from tl_core.channels.stopwork import store as halt_store

    form_field.review("uma")
    with open_uow(form_field.lab.db, readonly=True) as uow:
        conn, binding, now = uow.conn(), form_field.binding("uma"), form_field.lab.clock.now
        assert halt_store.live_plan(conn, binding, now) is None
    form_field.permit()
    form_field.text("HALT crane zone B")
    with open_uow(form_field.lab.db, readonly=True) as uow:
        assert halt_store.live_plan(uow.conn(), binding, now) is not None
    assert form_field.form_plan("uma") is None


def test_the_day_count_outlives_the_session_row(form_field: FormField) -> None:
    review = form_field.review("uma")
    form_field.text(f"YES {form_field.wrong_code(review)}")
    assert form_field.tries_today("uma") == 1
    form_field.lab.clock.advance(minutes=31)  # the plan expired, the row is pruned on a receive
    form_field.text("hello")
    assert form_field.plan_row(form_field.binding("uma")) is None
    assert form_field.tries_today("uma") == 1


def test_a_plan_needs_a_fill_id_and_a_digest(form_field: FormField) -> None:
    from tl_core.channels.formplan import store as plans

    with open_uow(form_field.lab.db) as uow:
        for fill, digest in (
            ("", "a" * 64),
            ("f" * 41, "a" * 64),
            ("f", "A" * 64),
            ("f", "a" * 63),
        ):
            with pytest.raises(ValueError):
                plans.save(
                    uow.conn(),
                    form_field.binding("uma"),
                    fill,
                    digest,
                    form_field.lab.clock.now,
                    timedelta(minutes=5),
                )
