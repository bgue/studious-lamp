"""Stop wins over a form (P2-SITEFORMS-S10, security finding F1).

While a stop-work waits for its ``Y``, no message reaches the form or a thread; an expired one
never turns a late ``Y`` into a form answer."""

from __future__ import annotations

import sys
from datetime import timedelta
from importlib import import_module
from pathlib import Path
from typing import Any, get_args, get_type_hints

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.formplan import store as form_store  # noqa: E402
from tl_core.channels.grammar import Parsed, parse_line  # noqa: E402
from tl_core.channels.inbound import ACTION_CONFIRM, ACTION_DECLINE, ACTION_STOP  # noqa: E402
from tl_core.channels.inbound.receive import PASS_BY_STOP  # noqa: E402
from tl_core.channels.notify import caps  # noqa: E402
from tl_core.channels.notify.templates import (  # noqa: E402
    FORM_IDLE,
    HALT_CANCELLED,
    HALT_DONE,
    HALT_ECHO,
    HALT_NOTHING,
    HELP,
    OPTOUT_CONFIRM,
    OPTOUT_FILL,
    render,
)
from tl_core.channels.reserved import OPT_OUT_WORDS  # noqa: E402
from tl_core.channels.stopwork import store as halt_store  # noqa: E402
from tl_core.channels.types import InboundAttachment  # noqa: E402
from tl_testkit.channels.fill_world import (  # noqa: E402, I001
    CHAT_B,
    FillField,
    chat,
    clock,
    db,
    fill_field,
    sms,
)

__all__ = ["chat", "clock", "db", "fill_field", "sms"]
NOTHING = render(HALT_NOTHING)
receive_module = import_module("tl_core.channels.inbound.receive")


def ask(f: FillField, body: str) -> list[str]:
    before = len(f.bodies(f.lab.sms))
    f.text(body)
    return f.bodies(f.lab.sms)[before:]


def echo_of(f: FillField, permit: str) -> str:
    return render(HALT_ECHO, keys=[f.key(permit)])


def threads(f: FillField) -> str:
    f.lab.set("threads.enabled", True)
    f.lab.set("threads.enabled_types", ["permits.Permit"])
    return f.key(f.permit(area="yard"))


def halted(f: FillField, *first: str) -> str:
    """``FILL 1`` and the answers of ``first``, then a stop-work that waits: the permit's id."""
    f.ready()
    permit = f.permit()
    for body in first:
        ask(f, body)
    ask(f, "HALT crane zone B")
    assert f.plan("uma") is not None
    return permit


def waiting(f: FillField) -> Any:
    row = f.plan_row(f.binding("uma"))
    return (row.plan_json, row.nonce, row.used, row.expires_at)


def fill_of(f: FillField) -> Any:
    row = f.fill_row()
    return None if row is None else (row.fill_id, row.touched_at, row.state_json, row.answers_json)


def stopped(f: FillField, permit: str) -> None:
    before = len(f.safety())
    got = ask(f, "Y")
    assert f.state(permit) == "Suspended", got
    assert got[-1] == render(HALT_DONE, keys=[f.key(permit)])
    assert len(f.suspended()) == 1 and len(f.safety()) == before  # told once, at the HALT


# --- the reviewer's runs ------------------------------------------------------------------------


@pytest.mark.parametrize("word", ["loose plank", "12", "SKIP", "BACK", "SAVE", "YES 1234"])
def test_reviewer_run_a_word_after_halt_does_not_replace_the_stop_work(
    fill_field: FillField, word: str
) -> None:
    """FILL 1, 1, HALT crane zone B, loose plank, Y: the permit is suspended."""
    permit = halted(fill_field, "FILL 1", "1")
    assert fill_field.safety(), "the parties were told of the stop"
    before, fill = waiting(fill_field), fill_of(fill_field)
    told = len(fill_field.safety())
    assert ask(fill_field, word) == [echo_of(fill_field, permit)]
    assert waiting(fill_field) == before and fill_of(fill_field) == fill
    assert len(fill_field.safety()) == told and fill_field.draft_count() == 0
    stopped(fill_field, permit)
    assert fill_of(fill_field) == fill


def test_reviewer_run_a_key_after_halt_is_neither_a_comment_nor_an_answer(
    fill_field: FillField,
) -> None:
    key = threads(fill_field)
    permit = halted(fill_field, "FILL 1", "1")
    fill = fill_of(fill_field)
    assert ask(fill_field, f"{key} loose plank") == [echo_of(fill_field, permit)]
    assert fill_field.posts() == [] and fill_of(fill_field) == fill
    stopped(fill_field, permit)


def test_reviewer_run_a_bare_yes_after_halt_suspends_and_answers_nothing(
    fill_field: FillField,
) -> None:
    permit = halted(fill_field, "FILL 1")
    fill = fill_of(fill_field)
    ask(fill_field, "YES")
    assert fill_field.state(permit) == "Suspended" and fill_of(fill_field) == fill


def test_reviewer_run_a_late_y_is_nothing_to_stop_and_never_a_form_answer(
    fill_field: FillField,
) -> None:
    permit = halted(fill_field, "FILL 1")
    fill = fill_of(fill_field)
    fill_field.lab.clock.advance(minutes=11)
    assert ask(fill_field, "Y") == [NOTHING]
    assert fill_field.state(permit) == "Active" and fill_of(fill_field) == fill
    ask(fill_field, "Y")  # the plan is voided: the form goes on
    assert fill_field.answered() == {"ok": "yes"}


# --- the table ----------------------------------------------------------------------------------

STATES = ("no fill", "live fill", "idle fill", "review open")
#: A message of every parse kind of the grammar, and the shapes beside them.
KINDS = {
    "opt_out": "STOP",
    "help": "HELP",
    "start": "START",
    "halt": "HALT crane zone B",
    "confirm": "Y",
    "decline": "NO",
    "forms": "FORMS",
    "fill": "FILL 1",
    "back": "BACK",
    "skip": "SKIP",
    "save": "SAVE",
    "yes": "YES 1234",
    "key": "KEY note",
    "free": "loose plank",
}
SHAPES = ("YES", "YES \U0001f44d", "YES-1234", "YES please", "FILL daily-prestart", "", "media")
WORDS = [*KINDS.values(), *SHAPES]
CONFIRMS = ("Y", "YES", "YES \U0001f44d")


def test_the_table_holds_every_parse_kind_and_the_allow_list_is_small() -> None:
    kinds = set(get_args(get_type_hints(Parsed)["kind"]))
    assert set(KINDS) == kinds
    for kind, body in KINDS.items():
        assert parse_line(body.replace("KEY", "PTW-1")).kind == kind
    assert PASS_BY_STOP == {"confirm", "decline", "halt", "help", "opt_out", "start"}
    assert PASS_BY_STOP < kinds


def enter(f: FillField, state: str) -> str:
    """The form state of ``uma``, then a stop-work that waits, then the state's ageing."""
    f.lab.set("forms.message.idle_minutes", 5)
    if state == "review open":
        from tl_testkit.forms.forms_world import field

        f.template("one-note", fields=[field("note", "text", text="What did you see?")])
        f.distribute("one-note")
    else:
        f.ready()
    permit = f.permit()
    if state != "no fill":
        ask(f, "FILL 1")
    if state == "review open":
        ask(f, "Rail loose")
        assert f.form_plan("uma") is not None
    ask(f, "HALT crane zone B")
    assert f.plan("uma") is not None and f.form_plan("uma") is None
    if state == "idle fill":
        f.lab.clock.advance(minutes=6)
    return permit


def send(f: FillField, body: str, key: str) -> list[str]:
    before = len(f.bodies(f.lab.sms))
    if body == "media":
        photo = InboundAttachment(kind="image", ref="m1", size_bytes=9, media_type="image/png")
        f.text("", attachments=(photo,))
    else:
        f.text(body.replace("KEY", key))
    return f.bodies(f.lab.sms)[before:]


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("body", WORDS)
def test_a_waiting_stop_work_holds_every_kind_of_message(
    fill_field: FillField, state: str, body: str
) -> None:
    key = threads(fill_field)
    permit = enter(fill_field, state)
    fill, plan, told = fill_of(fill_field), waiting(fill_field), len(fill_field.safety())
    got = send(fill_field, body, key)
    assert fill_field.posts() == [] and len(fill_field.safety()) == told
    assert fill_field.draft_count() == 0
    if body == "STOP":
        assert fill_field.state(permit) == "Active" and fill_field.fill_row() is None
        return
    assert fill_of(fill_field) == fill
    if body in CONFIRMS:
        assert fill_field.state(permit) == "Suspended"
        assert got[-1] == render(HALT_DONE, keys=[fill_field.key(permit)])
        return
    if body == "NO":
        assert fill_field.state(permit) == "Active" and got == [render(HALT_CANCELLED)]
        assert fill_field.plan("uma") is None
        return
    if body == "HELP":
        assert got == [render(HELP)]
    elif body == "START":
        assert got == []
    elif body == KINDS["halt"]:  # a new plan of the same permit: told already, then the echo
        assert got[-1] == echo_of(fill_field, permit)
    else:
        assert got == [echo_of(fill_field, permit)]
    if body != KINDS["halt"]:
        assert waiting(fill_field) == plan
    assert fill_field.state(permit) == "Active"
    stopped(fill_field, permit)


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("body", WORDS)
def test_an_expired_stop_work_suspends_nothing_and_only_a_late_yes_is_told(
    fill_field: FillField, state: str, body: str
) -> None:
    key = threads(fill_field)
    permit = enter(fill_field, state)
    fill, told = fill_of(fill_field), len(fill_field.safety())
    fill_field.lab.clock.advance(minutes=11)
    got = send(fill_field, body, key)
    assert fill_field.state(permit) == "Active" and fill_field.suspended() == []
    assert len(fill_field.safety()) == told  # the parties were told at the HALT, and once
    if body in CONFIRMS:
        assert got == [NOTHING] and fill_of(fill_field) == fill
        assert send(fill_field, body, key) != [NOTHING] or state == "no fill"
    elif body != KINDS["halt"]:
        assert echo_of(fill_field, permit) not in got and NOTHING not in got[1:]


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("how", ["Y", "NO"])
def test_an_answered_stop_work_leaves_the_form_to_its_words(
    fill_field: FillField, state: str, how: str
) -> None:
    permit = enter(fill_field, state)
    ask(fill_field, how)
    told = len(fill_field.safety())
    after = "Suspended" if how == "Y" else "Active"
    got = ask(fill_field, "1")
    assert echo_of(fill_field, permit) not in got and got != [NOTHING]
    assert fill_field.state(permit) == after and len(fill_field.safety()) == told
    assert len(fill_field.suspended()) == (how == "Y")
    if state == "live fill":
        assert fill_field.answered() == {"ok": "yes"}
    if state == "idle fill":
        assert got == [render(FORM_IDLE)] and fill_field.fill_row() is None


# --- the stop-work's own buttons ----------------------------------------------------------------


def chat_halt(f: FillField, area: str = "crane zone B") -> str:
    f.ctext(f"HALT {area}")
    return f.echo_ref()


def test_the_button_of_a_replaced_stop_work_stops_nothing_and_the_new_one_does(
    fill_field: FillField,
) -> None:
    crane, yard = fill_field.permit(), fill_field.permit(area="yard")
    old = chat_halt(fill_field)
    new = chat_halt(fill_field, "yard")
    fill_field.press(ACTION_CONFIRM, old)
    assert fill_field.state(crane) == fill_field.state(yard) == "Active"
    fill_field.press(ACTION_CONFIRM, new)
    assert fill_field.state(yard) == "Suspended" and fill_field.state(crane) == "Active"


@pytest.mark.parametrize("button", [ACTION_CONFIRM, ACTION_DECLINE])
def test_the_first_echos_button_still_fits_after_the_question_was_asked_again(
    fill_field: FillField, button: str
) -> None:
    permit = fill_field.permit()
    ref = chat_halt(fill_field)
    fill_field.ctext("loose plank")
    assert fill_field.bodies(fill_field.lab.chat)[-1] == echo_of(fill_field, permit)
    told = len(fill_field.safety())
    fill_field.press(button, ref)
    assert fill_field.state(permit) == ("Suspended" if button == ACTION_CONFIRM else "Active")
    assert len(fill_field.safety()) == told and fill_field.plan("rob") is None


def test_the_button_of_an_expired_stop_work_stops_nothing(fill_field: FillField) -> None:
    permit = fill_field.permit()
    ref = chat_halt(fill_field)
    fill_field.lab.clock.advance(minutes=11)
    fill_field.press(ACTION_CONFIRM, ref)
    assert fill_field.state(permit) == "Active" and fill_field.suspended() == []


# --- the marker and the caps --------------------------------------------------------------------


def test_the_marker_of_an_expired_stop_work_is_not_renewed_by_a_key(
    fill_field: FillField,
) -> None:
    key = threads(fill_field)
    halted(fill_field)
    fill_field.lab.clock.advance(minutes=11)
    ask(fill_field, f"{key} one")
    fill_field.lab.clock.advance(hours=23)
    ask(fill_field, f"{key} two")
    fill_field.lab.clock.advance(hours=2)
    ask(fill_field, "FILL 1")
    ask(fill_field, "Y")
    assert fill_field.answered() == {"ok": "yes"}


def test_no_forgets_an_expired_stop_work(fill_field: FillField) -> None:
    halted(fill_field)
    fill_field.lab.clock.advance(minutes=11)
    ask(fill_field, "NO")
    ask(fill_field, "FILL 1")
    ask(fill_field, "Y")
    assert fill_field.answered() == {"ok": "yes"}


def test_the_question_asked_again_uses_none_of_the_days_cap(fill_field: FillField) -> None:
    halted(fill_field, "FILL 1")

    def used() -> int:
        now = fill_field.lab.clock.now
        with open_uow(fill_field.lab.db, readonly=True) as uow:
            since = caps.day_start(now, "UTC")
            return caps.notices_since(uow.conn(), "user:uma", "sms", since)

    before = used()
    assert before > 0
    for _ in range(7):
        ask(fill_field, "loose plank")
    assert used() == before


def test_a_late_y_after_a_review_made_once_the_stop_expired_is_still_nothing_to_stop(
    fill_field: FillField,
) -> None:
    from tl_testkit.forms.forms_world import field

    fill_field.template("one-note", fields=[field("note", "text", text="What did you see?")])
    fill_field.distribute("one-note")
    fill_field.permit()
    ask(fill_field, "FILL 1")
    ask(fill_field, "HALT crane zone B")
    fill_field.lab.clock.advance(minutes=11)
    ask(fill_field, "Rail loose")  # the review, after the stop expired
    assert fill_field.form_plan("uma") is not None
    assert ask(fill_field, "Y") == [NOTHING]
    assert fill_field.form_plan("uma") is not None and fill_field.suspended() == []


def test_asking_again_does_not_use_the_hourly_count_of_the_echoes(fill_field: FillField) -> None:
    permit = halted(fill_field, "FILL 1")
    for _ in range(8):
        assert ask(fill_field, "loose plank") == [echo_of(fill_field, permit)]
    fill_field.lab.clock.advance(minutes=11)
    assert ask(fill_field, "HALT crane zone B")[-1] == echo_of(fill_field, permit)
    stopped(fill_field, permit)


def test_a_form_press_while_a_stop_work_waits_asks_the_stop_question(
    fill_field: FillField,
) -> None:
    fill_field.ready()
    permit = fill_field.permit()
    fill_field.ctext("HALT crane zone B")
    before = len(fill_field.bodies(fill_field.lab.chat))
    fill_field.press("fsend:0000000000000000", sender=CHAT_B)
    assert fill_field.bodies(fill_field.lab.chat)[before:] == [echo_of(fill_field, permit)]
    assert fill_field.plan("rob") is not None and fill_field.state(permit) == "Active"


def test_the_store_refuses_a_form_plan_over_a_waiting_stop_work(fill_field: FillField) -> None:
    permit = halted(fill_field, "FILL 1")
    before = waiting(fill_field)
    now, binding = fill_field.lab.clock.now, fill_field.binding("uma")
    with open_uow(fill_field.lab.db) as uow:
        args = (binding, "fill-1", "ab" * 32, now, timedelta(minutes=30))
        assert form_store.save(uow.conn(), *args) is None
    assert waiting(fill_field) == before
    stopped(fill_field, permit)
    with open_uow(fill_field.lab.db) as uow:  # answered: the slot is free again
        assert form_store.save(uow.conn(), *args) is not None


def test_a_new_halt_replaces_a_form_plan_and_an_older_stop_work(fill_field: FillField) -> None:
    fill_field.permit()
    other = fill_field.permit(area="yard")
    fill_field.review()
    ask(fill_field, "HALT crane zone B")
    assert fill_field.form_plan("uma") is None
    ask(fill_field, "HALT yard")
    plan = fill_field.plan("uma")
    assert plan is not None and plan.permits == (other,)


def test_a_form_with_nothing_to_ask_waits_behind_the_stop_work(fill_field: FillField) -> None:
    from tl_testkit.forms.forms_world import field

    fill_field.template("only-photo", fields=[field("p", "photo", required=False, text="Photo?")])
    fill_field.distribute("only-photo")
    permit = fill_field.permit()
    ask(fill_field, "HALT crane zone B")
    before = waiting(fill_field)
    assert ask(fill_field, "FILL 1") == [echo_of(fill_field, permit)]
    assert waiting(fill_field) == before and fill_field.fill_row() is None
    stopped(fill_field, permit)


# --- an opt-out word while a stop-work waits ----------------------------------------------------


def opted_out(f: FillField) -> bool:
    row = f.lab.rows("SELECT consent FROM cur_channel_binding WHERE id = :i", i=f.binding("uma"))[0]
    return str(row.consent) == "opted_out"


@pytest.mark.parametrize("word", [*OPT_OUT_WORDS, "stop texting me"])
def test_an_opt_out_word_over_a_waiting_stop_work_says_cancelled_first(
    fill_field: FillField, word: str
) -> None:
    permit = halted(fill_field)
    told = len(fill_field.safety())
    assert ask(fill_field, word) == [render(HALT_CANCELLED), render(OPTOUT_CONFIRM)]
    assert opted_out(fill_field) and fill_field.plan("uma") is None
    assert ask(fill_field, "Y") == []
    ask(fill_field, "START")  # back again: the voided plan is not
    ask(fill_field, "Y")
    assert fill_field.state(permit) == "Active" and fill_field.suspended() == []
    assert len(fill_field.safety()) == told


def test_an_opt_out_over_a_stop_work_and_a_fill_says_cancelled_then_the_fill_line(
    fill_field: FillField,
) -> None:
    halted(fill_field, "FILL 1")
    assert ask(fill_field, "STOP") == [render(HALT_CANCELLED), render(OPTOUT_FILL)]
    assert fill_field.fill_row() is None


@pytest.mark.parametrize("how", ["LEAVE", "press"])
def test_the_chats_opt_out_word_and_button_say_cancelled_first(
    fill_field: FillField, how: str
) -> None:
    permit = fill_field.permit()
    ref = chat_halt(fill_field)
    before = len(fill_field.bodies(fill_field.lab.chat))
    if how == "press":
        fill_field.press(ACTION_STOP, ref)
    else:
        fill_field.ctext(how)
    got = fill_field.bodies(fill_field.lab.chat)[before:]
    assert got == [render(HALT_CANCELLED), render(OPTOUT_CONFIRM)]
    assert fill_field.plan("rob") is None and fill_field.state(permit) == "Active"


@pytest.mark.parametrize("waited", [False, True])
def test_an_opt_out_with_no_waiting_stop_work_is_one_line(
    fill_field: FillField, waited: bool
) -> None:
    if waited:
        halted(fill_field)
        fill_field.lab.clock.advance(minutes=11)
    assert ask(fill_field, "STOP") == [render(OPTOUT_CONFIRM)]


def test_the_opt_out_stands_when_the_cancelled_line_fails(
    fill_field: FillField, monkeypatch: pytest.MonkeyPatch
) -> None:
    halted(fill_field)
    real = receive_module.reply
    tries: list[int] = []

    def reply(uow: Any, env: Any, to: Any, address: Any, template_id: str, **kw: Any) -> Any:
        if template_id == HALT_CANCELLED:
            tries.append(env.tries)
            raise RuntimeError("the line broke")
        return real(uow, env, to, address, template_id, **kw)

    monkeypatch.setattr(receive_module, "reply", reply)
    assert ask(fill_field, "STOP") == [render(OPTOUT_CONFIRM)]
    assert tries == [1] and opted_out(fill_field) and fill_field.plan("uma") is None


def test_clearing_the_focus_never_replaces_a_waiting_stop_work_in_the_statement(
    fill_field: FillField,
) -> None:
    permit = halted(fill_field)
    before = waiting(fill_field)
    with open_uow(fill_field.lab.db) as uow:
        halt_store.clear_focus(uow.conn(), fill_field.binding("uma"), fill_field.lab.clock.now)
    assert waiting(fill_field) == before
    assert fill_field.plan_row(fill_field.binding("uma")).record_id == ""
    stopped(fill_field, permit)
