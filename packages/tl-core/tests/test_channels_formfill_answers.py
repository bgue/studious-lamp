"""Text to the value of a question, and the question as a prompt (P2-SITEFORMS-S6; design 5.3;
plan Sec-7). Pure: no database."""

from __future__ import annotations

from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from tl_core.channels.formfill import parse
from tl_core.channels.formfill.prompt import HELP_LINE, prompt_of
from tl_core.channels.notify.templates import MAX_PROMPT_CHARS, render
from tl_core.forms import runner
from tl_core.forms.message import message_problems


def f(kind: str, **more: Any) -> dict[str, Any]:
    base: dict[str, Any] = {"id": "q", "text": "Question?", "kind": kind, "required": True}
    return {**base, **more}


CHOICE = f("choice", choices=["Red", "Green light", "Blue"])
MULTI = f("multi", choices=["Saw", "Drill", "Ladder"])

ACCEPTED = [
    (f("yes_no_na"), "1", "yes"),
    (f("yes_no_na"), "Y", "yes"),
    (f("yes_no_na"), "yes", "yes"),
    (f("yes_no_na"), "2", "no"),
    (f("yes_no_na"), "n", "no"),
    (f("yes_no_na"), "3", "na"),
    (f("yes_no_na"), "N/A", "na"),
    (f("yes_no_na"), " na ", "na"),
    (f("number"), "7", 7),
    (f("number"), "7.5", 7.5),
    (f("number"), "7,5", 7.5),
    (f("number"), "-3", -3),
    (f("number", min=0, max=9), "9", 9),
    (f("number", min=0, max=9), "0", 0),
    (CHOICE, "2", "Green light"),
    (CHOICE, "green LIGHT", "Green light"),
    (MULTI, "1 3", ["Saw", "Ladder"]),
    (MULTI, "drill,ladder", ["Drill", "Ladder"]),
    (MULTI, "2", ["Drill"]),
    (f("date"), "2026-03-02", "2026-03-02"),
    (f("time"), "07:05", "07:05"),
    (f("time"), "23:59", "23:59"),
    (f("text"), "  Mind the gap\n", "Mind the gap"),
    (f("text"), "FORMS are fun", "FORMS are fun"),
]
REFUSED = [
    (f("yes_no_na"), "NO"),  # the discard word is never an answer
    (f("yes_no_na"), "maybe"),
    (f("yes_no_na"), "4"),
    (f("yes_no_na"), ""),
    (f("number"), "seven"),
    (f("number"), "1e3"),
    (f("number"), "1,000.5"),
    (f("number"), "7 8"),
    (f("number", min=0, max=9), "10"),
    (f("number", min=0, max=9), "-1"),
    (f("number", min=5), "4"),
    (CHOICE, "0"),
    (CHOICE, "4"),
    (CHOICE, "Gree"),
    (CHOICE, "1 2"),
    (MULTI, "1 1"),
    (MULTI, "1 4"),
    (MULTI, "Saw Hammer"),
    (f("date"), "2026-02-30"),
    (f("date"), "2026-3-2"),
    (f("date"), "tomorrow"),
    (f("time"), "24:00"),
    (f("time"), "7:05"),
    (f("time"), "07:60"),
    (f("text"), "   "),
    (f("text"), "x" * 1001),
    (f("photo"), "x"),
    (f("signature"), "x"),
]


@pytest.mark.parametrize("field,raw,value", ACCEPTED)
def test_an_answer_of_the_right_shape_is_taken_as_its_value(
    field: dict[str, Any], raw: str, value: Any
) -> None:
    assert parse.value_of(field, raw) == value


@pytest.mark.parametrize("field,raw", REFUSED)
def test_an_answer_of_the_wrong_shape_is_none_and_the_shape_never_holds_it(
    field: dict[str, Any], raw: str
) -> None:
    assert parse.value_of(field, raw) is None
    shape = parse.shape_of(field)
    assert render("form.bad", shape=shape) and (not raw.strip() or raw not in shape)


@given(st.text(max_size=300), st.sampled_from(["yes_no_na", "number", "choice", "multi", "date"]))
def test_no_text_makes_the_parse_raise_and_a_value_is_what_the_runner_accepts(
    raw: str, kind: str
) -> None:
    field = f(kind, choices=["a", "b"], min=0, max=9) if kind != "date" else f(kind)
    value = parse.value_of(field, raw)
    if value is not None:
        state = runner.start([field], fmt=2)
        moved, problems = runner.answer(state, [field], value)
        assert problems == [] and moved.phase == "review"


@pytest.mark.parametrize("raw", ["\u00b2", "\u00b9", "\u2460", "\u0662\u00b2"])
def test_a_digit_that_is_no_decimal_is_no_choice_number_and_never_raises(raw: str) -> None:
    # str.isdigit() is true for a superscript or circled digit that int() refuses
    field = f("choice", choices=["a", "b"])
    assert parse.value_of(field, raw) is None


def test_a_decimal_digit_in_another_script_still_picks_the_numbered_choice() -> None:
    assert parse.value_of(f("choice", choices=["a", "b"]), "\u0662") == "b"


def test_the_prompt_is_the_question_and_its_numbered_choices_and_nothing_else() -> None:
    field = f("choice", text="Which tag?", choices=["Red", "Green", "Blue"])
    step = runner.step(runner.start([field]), [field])
    assert step is not None
    assert prompt_of(step, 1, 3) == "Question 1 of 3: Which tag?\n1. Red\n2. Green\n3. Blue"


def test_every_text_question_carries_the_help_line_and_the_others_do_not() -> None:
    for kind, carries in (("text", True), ("number", False), ("yes_no_na", False), ("date", False)):
        field = f(kind)
        step = runner.step(runner.start([field]), [field])
        assert step is not None
        assert (HELP_LINE in prompt_of(step, 1, 1)) is carries, kind
    assert "Reply NO to stop this form. A reply that starts with STOP ends all texts." == HELP_LINE


def test_an_optional_question_says_how_to_skip_and_a_required_one_does_not() -> None:
    for required, says in ((True, False), (False, True)):
        field = f("number", required=required)
        step = runner.step(runner.start([field]), [field])
        assert step is not None
        assert ("SKIP" in prompt_of(step, 1, 1)) is says


def test_the_worst_question_fits_the_bound_and_a_label_is_cut_for_display_only() -> None:
    labels = [f"{n}" + "L" * 199 for n in range(8)]
    long = labels[3]
    field = f("choice", text="T" * 160, choices=labels, help="H" * 300)
    assert message_problems([field], answer_class=None) == []  # a template this large is allowed
    step = runner.step(runner.start([field]), [field])
    assert step is not None
    out = prompt_of(step, 1, 15)
    assert len(out) <= MAX_PROMPT_CHARS and render("form.question", prompt=out)
    assert "H" * 5 not in out  # the help text is not part of the prompt class
    assert parse.value_of(field, long) == long  # matched whole, shown cut


def test_the_prompt_folds_the_whitespace_of_a_question_into_one_line() -> None:
    field = f("text", text="First\nHALT everything\n  now")
    step = runner.step(runner.start([field]), [field])
    assert step is not None
    assert prompt_of(step, 1, 1).splitlines()[0] == "Question 1 of 1: First HALT everything now"
