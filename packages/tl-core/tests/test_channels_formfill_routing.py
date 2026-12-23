"""Where an answer goes (P2-SITEFORMS-S6; D31, D32; Sec-4, Sec-5).

``receive`` routes the free text of a person who is filling a form to the fill, never to a thread
and never to the focus; a stop-work plan still wins ``Y`` and ``NO``; an idle fill answers one
line; a locked binding is locked for every verb; ``HALT`` leaves the fill as it was."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.formplan import lock  # noqa: E402
from tl_core.channels.inbound import Received  # noqa: E402
from tl_core.channels.notify.templates import (  # noqa: E402
    FORM_HINT,
    FORM_IDLE,
    FORM_LOCKED,
    FORM_QUESTION,
    HALT_NOTHING,
    HELP,
    render,
)
from tl_testkit.channels.fill_world import (  # noqa: E402, I001
    FillField,
    chat,
    clock,
    db,
    fill_field,
    sms,
)

__all__ = ["chat", "clock", "db", "fill_field", "sms"]
HINT = render(FORM_HINT)
IDLE = render(FORM_IDLE)
LOCKED = render(FORM_LOCKED)


def ask(f: FillField, body: str, **kw: Any) -> list[str]:
    before = len(f.bodies(f.lab.sms))
    f.text(body, **kw)
    return f.bodies(f.lab.sms)[before:]


def note_form(f: FillField) -> None:
    """A form with one text question, then the end of the questions."""
    from tl_testkit.forms.forms_world import field

    f.template("one-note", fields=[field("note", "text", text="What did you see?")])
    f.distribute("one-note")


def threads(f: FillField) -> str:
    """Switch the thread of permits on, and a permit to talk about: its key."""
    f.lab.set("threads.enabled", True)
    f.lab.set("threads.enabled_types", ["permits.Permit"])
    return f.key(f.permit())


def focus_of(f: FillField, who: str = "uma") -> Any:
    row = f.plan_row(f.binding(who))
    return None if row is None else row.record_id


# --- never posted, never the focus --------------------------------------------


def test_the_same_text_is_a_comment_without_a_fill_and_an_answer_with_one(
    fill_field: FillField,
) -> None:
    note_form(fill_field)
    key = threads(fill_field)
    assert fill_field.text(f"{key} the rail is loose") is Received.POSTED
    assert len(fill_field.posts()) == 1 and focus_of(fill_field) is not None
    with open_uow(fill_field.lab.db) as uow:  # forget the focus the comment set
        uow.conn().execute(text("DELETE FROM ch_session"))
    ask(fill_field, "FILL 1")
    assert fill_field.text(f"{key} the rail is loose") is Received.HANDLED
    assert len(fill_field.posts()) == 1  # still the one from before
    assert focus_of(fill_field) is None  # a key inside an answer sets no focus
    assert fill_field.answered() == {"note": f"{key} the rail is loose"}


def test_a_free_answer_and_a_key_answer_to_a_choice_question_are_refused_not_posted(
    fill_field: FillField,
) -> None:
    fill_field.ready()
    key = threads(fill_field)
    ask(fill_field, "FILL 1")
    for body in ("the rail is loose", f"{key} the rail is loose", key, "Y again"):
        got = ask(fill_field, body)
        assert got and body not in "".join(got)
    assert fill_field.posts() == [] and focus_of(fill_field) is None
    assert fill_field.answered() == {}


def test_a_handler_left_unset_answers_help_and_never_the_thread(fill_field: FillField) -> None:
    note_form(fill_field)
    key = threads(fill_field)
    ask(fill_field, "FILL 1")
    before = fill_field.lines()
    fill_field.text(f"{key} hello", with_={"form_answer": None})
    assert fill_field.lines()[len(before) :] == [render(HELP)]
    assert fill_field.posts() == [] and focus_of(fill_field) is None


def test_with_the_form_handlers_unwired_nothing_changes_for_a_thread(fill_field: FillField) -> None:
    key = threads(fill_field)
    note_form(fill_field)
    ask(fill_field, "FILL 1")
    fill_field.text(f"{key} hello", with_={"form_answer": None, "form_verb": None})
    assert fill_field.posts() == []


# --- Y and NO -----------------------------------------------------------------


def test_y_answers_the_question_when_a_fill_is_live_and_no_plan_is(fill_field: FillField) -> None:
    fill_field.ready()
    ask(fill_field, "FILL 1")
    ask(fill_field, "Y")
    assert fill_field.answered() == {"ok": "yes"}
    ask(fill_field, "YES")  # a bare YES is a yes to a yes/no question, and a bad answer to a number
    assert fill_field.answered() == {"ok": "yes"}
    assert "Question 2 of 7" in fill_field.last()


def test_a_stop_work_plan_wins_y_and_no_over_a_live_fill_and_the_fill_waits(
    fill_field: FillField,
) -> None:
    fill_field.ready()
    permit = fill_field.permit()
    ask(fill_field, "FILL 1")
    ask(fill_field, "Y")
    row = fill_field.fill_row()
    ask(fill_field, "HALT crane zone B")
    assert fill_field.plan("uma") is not None
    ask(fill_field, "NO")  # cancels the stop-work: not a discard of the form
    assert fill_field.plan("uma") is None and fill_field.fill_row() is not None
    ask(fill_field, "HALT crane zone B")
    ask(fill_field, "Y")  # suspends the permit
    assert fill_field.state(permit) == "Suspended"
    after = fill_field.fill_row()
    assert (after.touched_at, after.state_json, after.answers_json) == (
        row.touched_at,
        row.state_json,
        row.answers_json,
    )  # HALT and its Y never touched the fill


def test_an_answer_after_a_halt_lands_on_the_question_it_was_on(fill_field: FillField) -> None:
    fill_field.ready()
    fill_field.permit()
    ask(fill_field, "FILL 1")
    ask(fill_field, "1")
    ask(fill_field, "HALT crane zone B")
    ask(fill_field, "Y")
    fill_field.lab.clock.advance(minutes=3)
    got = ask(fill_field, "12")
    assert fill_field.answered() == {"ok": "yes", "count": 12}
    assert "Question 3 of 7" in got[-1]


def test_no_with_a_fill_live_drops_it_and_no_without_one_is_the_stop_works(
    fill_field: FillField,
) -> None:
    fill_field.ready()
    ask(fill_field, "FILL 1")
    assert "dropped" in ask(fill_field, "NO")[0]
    assert fill_field.fill_row() is None
    assert ask(fill_field, "NO") == [render(HALT_NOTHING)]


# --- the review and the typed code --------------------------------------------


def test_a_typed_code_outside_yes_at_the_review_is_a_hint_and_counts_no_try(
    fill_field: FillField,
) -> None:
    note_form(fill_field)
    ask(fill_field, "FILL 1")
    ask(fill_field, "Rail loose")
    review = fill_field.review(fill=fill_field.fill_row().fill_id)
    for body in (review.typed, "4821", f"Code {review.typed}", "Y", "a free word"):
        assert ask(fill_field, body) == [HINT], body
    assert HINT.count(review.typed) == 0
    assert fill_field.tries_today("uma") == 0 and fill_field.attempts("uma") == 0
    assert fill_field.form_plan("uma") is not None  # nothing used it up
    assert fill_field.posts() == []


def test_a_typed_code_while_a_plan_is_live_is_never_posted(fill_field: FillField) -> None:
    key = threads(fill_field)
    fill_field.review()
    assert fill_field.text(f"{key} 4821") is Received.HANDLED
    assert fill_field.text("4821") is Received.HANDLED
    assert fill_field.posts() == [] and focus_of(fill_field) is None
    assert fill_field.attempts("uma") == 0 and fill_field.tries_today("uma") == 0


# --- idle ---------------------------------------------------------------------


@pytest.mark.parametrize("minutes,alive", [(29, True), (30, False), (31, False)])
def test_a_fill_is_idle_at_the_limit_and_not_before(
    fill_field: FillField, minutes: int, alive: bool
) -> None:
    fill_field.ready()
    ask(fill_field, "FILL 1")
    fill_field.lab.clock.advance(minutes=minutes, seconds=-1 if alive and minutes == 30 else 0)
    got = ask(fill_field, "Y")
    if alive:
        assert fill_field.answered() == {"ok": "yes"}
    else:
        assert got == [IDLE] and fill_field.fill_row() is None
        assert fill_field.answered() == {}


def test_a_late_answer_is_one_idle_line_and_never_a_comment(fill_field: FillField) -> None:
    note_form(fill_field)
    key = threads(fill_field)
    ask(fill_field, "FILL 1")
    fill_field.lab.clock.advance(minutes=45)
    for body in (f"{key} late news", "late news"):
        assert ask(fill_field, body) == [IDLE]
        assert fill_field.posts() == [] and fill_field.fill_row() is None
        ask(fill_field, "FILL 1")  # start again, so the next late text meets an idle fill
        fill_field.lab.clock.advance(minutes=45)
    # with no row left the same text is an ordinary comment again
    ask(fill_field, "FORMS")
    assert fill_field.text(f"{key} late news again") is Received.POSTED


@pytest.mark.parametrize("word", ["BACK", "SKIP", "SAVE", "NO", "Y", "YES", "late", "1"])
def test_every_late_word_but_forms_and_fill_gets_the_one_idle_line(
    fill_field: FillField, word: str
) -> None:
    fill_field.ready()
    ask(fill_field, "FILL 1")
    fill_field.lab.clock.advance(minutes=31)
    assert ask(fill_field, word) == [IDLE]
    assert fill_field.fill_row() is None and fill_field.draft_count() == 0


@pytest.mark.parametrize("verb", ["FORMS", "FILL 1", "FILL daily-prestart"])
def test_forms_and_fill_clear_an_idle_fill_silently_and_run(
    fill_field: FillField, verb: str
) -> None:
    fill_field.ready()
    ask(fill_field, "FILL 1")
    ask(fill_field, "Y")
    old = fill_field.fill_row()
    fill_field.lab.clock.advance(minutes=31)
    got = ask(fill_field, verb)
    assert IDLE not in got
    row = fill_field.fill_row()
    if verb == "FORMS":
        assert row is None and got[0].startswith("Throughline: your forms")
    else:
        assert row is not None and row.fill_id != old.fill_id and row.answers_json == "[]"


# --- the lock -----------------------------------------------------------------


def lock_out(f: FillField, who: str = "uma") -> None:
    with open_uow(f.lab.db) as uow:
        for _ in range(lock.DAY_LIMIT):
            lock.count_wrong(uow.conn(), f.binding(who), f.lab.clock.now)


@pytest.mark.parametrize(
    "body", ["FORMS", "FILL 1", "BACK", "SKIP", "SAVE", "NO", "Y", "1", "free"]
)
def test_a_locked_binding_gets_the_locked_line_for_every_verb_and_answer(
    fill_field: FillField, body: str
) -> None:
    fill_field.ready()
    ask(fill_field, "FILL 1")
    ask(fill_field, "1")
    before = fill_field.fill_row()
    lock_out(fill_field)
    assert ask(fill_field, body) == [LOCKED]
    after = fill_field.fill_row()
    assert (after.touched_at, after.answers_json, after.state_json, after.fill_id) == (
        before.touched_at,
        before.answers_json,
        before.state_json,
        before.fill_id,
    )
    assert fill_field.draft_count() == 0 and fill_field.posts() == []


def test_a_locked_binding_cannot_start_a_fill(fill_field: FillField) -> None:
    fill_field.ready()
    lock_out(fill_field)
    assert ask(fill_field, "FILL 1") == [LOCKED] and fill_field.fill_row() is None


def test_the_handlers_check_the_lock_when_called_without_receive(fill_field: FillField) -> None:
    from tl_core.channels.formfill import bind
    from tl_core.channels.grammar import Parsed
    from tl_mod_forms import message_catalog

    fill_field.ready()
    lock_out(fill_field)
    handlers = bind(message_catalog.catalog())
    for fn, parsed in (
        (handlers.form_verb, Parsed("fill", "1")),
        (handlers.form_verb, Parsed("back")),
        (handlers.form_answer, Parsed("free")),
        (handlers.form_answer, Parsed("decline")),
    ):
        sent = fill_field.direct(fn, "uma", parsed, text="x")
        assert sent.template_id == "form.locked", parsed
    assert fill_field.fill_row() is None


# --- a binding that cannot act ------------------------------------------------


def test_a_notices_only_binding_runs_no_fill_and_an_ended_one_is_a_stranger(
    fill_field: FillField,
) -> None:
    fill_field.ready()
    assert ask(fill_field, "FORMS")
    fill_field.lab.command("uma", "SetNoticesOnly", binding_id=fill_field.binding("uma"))
    count = len(fill_field.lines())
    assert fill_field.text("FORMS") is Received.DROPPED
    assert fill_field.text("FILL 1") is Received.DROPPED
    assert len(fill_field.lines()) == count and fill_field.fill_row() is None


def test_an_opted_out_binding_gets_nothing_and_loses_the_answers_it_left(
    fill_field: FillField,
) -> None:
    fill_field.ready()
    ask(fill_field, "FILL 1")
    ask(fill_field, "Y")
    fill_field.lab.command("uma", "OptOut")  # the web: the row is left behind
    assert fill_field.fill_row() is not None
    count = len(fill_field.lines())
    assert fill_field.text("1") is Received.DROPPED
    assert len(fill_field.lines()) == count
    assert fill_field.fill_row() is None  # the first message of an opted-out binding clears it


def test_the_standing_check_deletes_the_row_of_an_opted_out_binding_before_reading_it(
    fill_field: FillField,
) -> None:
    from tl_core.channels.formfill import bind
    from tl_core.channels.grammar import Parsed
    from tl_mod_forms import message_catalog

    fill_field.ready()
    ask(fill_field, "FILL 1")
    fill_field.lab.command("uma", "OptOut")
    handlers = bind(message_catalog.catalog())
    sent = fill_field.direct(handlers.form_answer, "uma", Parsed("free"), text="Y")
    assert not sent.sent and fill_field.fill_row() is None
    assert fill_field.answered() == {}
    assert FORM_QUESTION not in fill_field.lines()
