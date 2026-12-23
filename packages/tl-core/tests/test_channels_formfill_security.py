"""The security review of the fill (P2-SITEFORMS-S6): the stop-work wins ``Y`` and ``NO`` before
an idle fill; wrong answers are counted and end the fill; ``YES`` and words are no answer."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

from tl_core.channels.formfill.driver import MAX_BAD  # noqa: E402
from tl_core.channels.notify.templates import FORM_DROPPED, FORM_IDLE, render  # noqa: E402
from tl_testkit.channels.fill_world import (  # noqa: E402, I001
    FillField,
    chat,
    clock,
    db,
    fill_field,
    sms,
)
from tl_testkit.forms.forms_world import field  # noqa: E402

__all__ = ["chat", "clock", "db", "fill_field", "sms"]

IDLE = render(FORM_IDLE)
DROPPED = render(FORM_DROPPED)
MARKER = "zq-marker-5519"


def ask(f: FillField, body: str) -> list[str]:
    before = len(f.bodies(f.lab.sms))
    f.text(body)
    return f.bodies(f.lab.sms)[before:]


def note_form(f: FillField) -> None:
    f.template("one-note", fields=[field("note", "text", text="What did you see?")])
    f.distribute("one-note")


def state_of(f: FillField) -> dict[str, Any]:
    return json.loads(f.fill_row().state_json)


# --- F1: the stop-work plan wins Y and NO over an idle fill --------------------------------------


def halted_after_the_fill_went_idle(f: FillField) -> str:
    f.ready()
    permit = f.permit()
    ask(f, "FILL 1")
    f.lab.clock.advance(minutes=25)  # the fill is live, 5 minutes from idle
    ask(f, "HALT crane zone B")
    f.lab.clock.advance(minutes=6)  # idle now (31 minutes); the plan is 6 minutes old, live
    assert f.plan("uma") is not None
    return permit


def test_y_to_a_live_stop_work_plan_suspends_the_permit_though_the_fill_is_idle(
    fill_field: FillField,
) -> None:
    permit = halted_after_the_fill_went_idle(fill_field)
    got = ask(fill_field, "Y")
    assert IDLE not in got
    assert fill_field.state(permit) == "Suspended"
    assert fill_field.plan("uma") is None


def test_no_to_a_live_stop_work_plan_cancels_it_though_the_fill_is_idle(
    fill_field: FillField,
) -> None:
    permit = halted_after_the_fill_went_idle(fill_field)
    got = ask(fill_field, "NO")
    assert IDLE not in got
    assert fill_field.plan("uma") is None
    assert fill_field.state(permit) != "Suspended"


def test_an_idle_fill_with_no_stop_work_plan_still_answers_idle_to_y_and_no(
    fill_field: FillField,
) -> None:
    fill_field.ready()
    for word in ("Y", "NO"):
        ask(fill_field, "FILL 1")
        fill_field.lab.clock.advance(minutes=31)
        assert ask(fill_field, word) == [IDLE]
        assert fill_field.fill_row() is None


# --- F2: wrong answers are counted and end the fill ----------------------------------------------


def test_fifty_wrong_answers_send_two_prompts_two_bad_lines_and_one_drop_line(
    fill_field: FillField,
) -> None:
    fill_field.ready()
    ask(fill_field, "FILL 1")
    sent: list[str] = []
    for n in range(50):
        sent += ask(fill_field, f"{MARKER}-{n}")
        if n == MAX_BAD - 2:  # two wrong answers in: the run is a number and no text
            state = state_of(fill_field)
            assert state["bad"] == MAX_BAD - 1 and MARKER not in json.dumps(state)
    assert fill_field.fill_row() is None  # the fill is gone, the answers with it
    assert sent.count(DROPPED) == 1
    fill_lines = [x for x in sent if "Question" in x or "not understood" in x or x == DROPPED]
    assert len(fill_lines) == 2 * (MAX_BAD - 1) + 1
    assert fill_field.answered() == {}
    assert MARKER not in json.dumps(fill_field.events("Submission.DraftSaved"))


def test_a_good_answer_clears_the_run_and_back_and_skip_keep_it(fill_field: FillField) -> None:
    fill_field.ready()
    ask(fill_field, "FILL 1")
    ask(fill_field, "zz")
    ask(fill_field, "zz")
    assert state_of(fill_field)["bad"] == 2
    ask(fill_field, "Y")  # a good answer: the run is clear
    assert "bad" not in state_of(fill_field)
    ask(fill_field, "zz")
    ask(fill_field, "zz")
    assert state_of(fill_field)["bad"] == 2
    ask(fill_field, "BACK")  # moved, the run is kept
    assert state_of(fill_field)["bad"] == 2
    assert ask(fill_field, "zz") == [DROPPED]
    assert fill_field.fill_row() is None


# --- F4: YES followed by words is not an answer --------------------------------------------------


def test_yes_followed_by_words_to_a_text_question_is_not_cut_down_to_yes(
    fill_field: FillField,
) -> None:
    note_form(fill_field)
    ask(fill_field, "FILL 1")
    got = ask(fill_field, f"YES {MARKER} the rail is loose")
    assert "not understood" in got[0] and MARKER not in "".join(got)
    assert fill_field.answered() == {}
    assert state_of(fill_field)["bad"] == 1  # it counts toward the run
    ask(fill_field, "YES")  # a bare YES is still the word YES
    assert fill_field.answered() == {"note": "YES"}


def test_yes_followed_by_words_three_times_drops_the_fill(fill_field: FillField) -> None:
    note_form(fill_field)
    ask(fill_field, "FILL 1")
    for _ in range(MAX_BAD - 1):
        ask(fill_field, "YES the rail is loose")
    assert ask(fill_field, "yes a b") == [DROPPED]
    assert fill_field.fill_row() is None
