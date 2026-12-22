"""Stop wins over a form (P2-SITEFORMS-S10, security finding F1).

While a stop-work waits for its ``Y``, no message reaches the form or a thread; an expired one
never turns a late ``Y`` into a form answer."""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.formplan import store as form_store  # noqa: E402
from tl_core.channels.inbound import Received  # noqa: E402
from tl_core.channels.notify.templates import (  # noqa: E402
    FORM_IDLE,
    HALT_CANCELLED,
    HALT_DONE,
    HALT_ECHO,
    HALT_NOTHING,
    render,
)
from tl_core.channels.stopwork import store as halt_store  # noqa: E402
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
KINDS = (
    "Y", "YES", "NO", "loose plank", "KEY note", "YES 1234", "YES please", "BACK", "SKIP",
    "SAVE",
)  # fmt: skip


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


def send(f: FillField, kind: str, key: str) -> list[str]:
    return ask(f, kind.replace("KEY", key))


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("kind", KINDS)
def test_a_waiting_stop_work_holds_every_kind_of_message(
    fill_field: FillField, state: str, kind: str
) -> None:
    key = threads(fill_field)
    permit = enter(fill_field, state)
    fill, plan, told = fill_of(fill_field), waiting(fill_field), len(fill_field.safety())
    got = send(fill_field, kind, key)
    assert fill_field.posts() == [] and fill_of(fill_field) == fill
    assert len(fill_field.safety()) == told and fill_field.draft_count() == 0
    if kind in ("Y", "YES"):
        assert fill_field.state(permit) == "Suspended"
        assert got[-1] == render(HALT_DONE, keys=[fill_field.key(permit)])
    elif kind == "NO":
        assert fill_field.state(permit) == "Active" and got == [render(HALT_CANCELLED)]
        assert fill_field.plan("uma") is None
    else:
        assert got == [echo_of(fill_field, permit)]
        assert fill_field.state(permit) == "Active" and waiting(fill_field) == plan
        stopped(fill_field, permit)


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("kind", ["Y", "YES"])
def test_an_expired_stop_work_answers_nothing_to_stop_once_in_every_state(
    fill_field: FillField, state: str, kind: str
) -> None:
    permit = enter(fill_field, state)
    fill = fill_of(fill_field)
    fill_field.lab.clock.advance(minutes=11)
    assert ask(fill_field, kind) == [NOTHING]
    assert fill_field.state(permit) == "Active" and fill_of(fill_field) == fill
    assert fill_field.suspended() == []
    assert ask(fill_field, kind) != [NOTHING] or state == "no fill"  # voided: the form goes on


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("kind", ["loose plank", "BACK", "NO"])
def test_an_expired_stop_work_leaves_every_other_word_to_the_form(
    fill_field: FillField, state: str, kind: str
) -> None:
    permit = enter(fill_field, state)
    fill_field.lab.clock.advance(minutes=11)
    got = ask(fill_field, kind)
    assert echo_of(fill_field, permit) not in got and fill_field.state(permit) == "Active"
    assert got
    if state == "idle fill":
        assert got == [render(FORM_IDLE)]


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("how", ["Y", "NO"])
def test_an_answered_stop_work_leaves_the_form_to_its_words(
    fill_field: FillField, state: str, how: str
) -> None:
    permit = enter(fill_field, state)
    ask(fill_field, how)
    echo = echo_of(fill_field, permit)
    got = ask(fill_field, "1")
    assert echo not in got and got != [NOTHING]
    if state == "live fill":
        assert fill_field.answered() == {"ok": "yes"}
    if state == "idle fill":
        assert got == [render(FORM_IDLE)] and fill_field.fill_row() is None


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
    ask(fill_field, "FILL 1")
    assert waiting(fill_field) == before and fill_field.fill_row() is None
    stopped(fill_field, permit)
