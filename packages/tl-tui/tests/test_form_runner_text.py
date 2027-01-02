"""The pure text of the forms log, the record screen and the runner (V3-F1b)."""

from __future__ import annotations

import dataclasses
from datetime import date
from typing import Any

from tl_core.forms import runner
from tl_testkit.tui.fakes_forms import fld, submission, template
from tl_tui import form_runner_text as t
from tl_tui.display import Labels
from tl_tui.layout import plain_lines

PEOPLE = Labels().with_people(
    {"user:rob": "Rob Lee", "user:ada": "Ada Admin", "user:kim": "Kim Ito"}
)

TPL, FIELDS = template(
    1,
    "Toolbox talk",
    [
        fld("topic", section="Talk", help="One line."),
        fld("count", "number", min=1, max=50, unit="people"),
        fld("ppe", "yes_no_na"),
        fld("hazards", "multi", choices=["Falls", "Lifting"], required=False),
        fld("pick", "choice", choices=["Low", "High"], required=False),
        fld("more", required=False, visible_when={"q": "ppe", "is": "no"}),
    ],
)


def step_of(fid: str) -> runner.Step:
    state = runner.start(FIELDS)
    # walk to the field: answer every earlier visible question with a valid value
    good: dict[str, Any] = {"topic": "x", "count": 3, "ppe": "yes", "hazards": ["Falls"]}
    while state.at != fid:
        state, problems = runner.answer(state, FIELDS, good[state.at or ""])
        assert not problems
    found = runner.step(state, FIELDS)
    assert found is not None
    return found


def test_a_number_is_a_number_and_a_miss_stays_text() -> None:
    step = step_of("count")
    assert t.parse_answer(step, " 12 ") == 12
    assert t.parse_answer(step, "2.5") == 2.5
    assert t.parse_answer(step, "many") == "many"


def test_yes_no_na_takes_short_forms_in_any_case() -> None:
    step = step_of("ppe")
    assert [t.parse_answer(step, w) for w in ("YES", "n", "N/A", "na")] == [
        "yes",
        "no",
        "na",
        "na",
    ]


def test_a_choice_is_taken_by_number_or_by_words() -> None:
    step = step_of("hazards")
    assert t.parse_answer(step, "1, lifting") == ["Falls", "Lifting"]
    assert t.parse_answer(step, "9") == ["9"]
    single = step_of("pick")
    assert t.parse_answer(single, "2") == "High"
    assert t.parse_answer(single, "high") == "High"


def test_step_text_names_the_question_how_to_answer_and_the_choices() -> None:
    lines = t.step_lines(step_of("count"))
    assert lines[0] == "Question count"
    assert "(required)" in lines
    assert "Answer with a number from 1 to 50 people." in lines
    hazards = t.step_lines(step_of("hazards"))
    assert "(optional, Enter on an empty line skips it)" in hazards
    assert "  1  Falls" in hazards and "  2  Lifting" in hazards
    first = runner.step(runner.start(FIELDS), FIELDS)
    assert first is not None
    assert t.step_lines(first)[:2] == ["Question topic", "One line."]
    assert t.step_head(first) == "Question 1 of 5 · Talk"


def test_a_hidden_field_is_not_counted_or_shown() -> None:
    first = runner.step(runner.start(FIELDS), FIELDS)
    assert first is not None and first.total == 5  # "more" is hidden until ppe is no


def test_the_value_comes_back_into_the_line_after_back() -> None:
    assert t.value_input(step_of("count")) == ""
    state = runner.start(FIELDS)
    state, _ = runner.answer(state, FIELDS, "x")
    state, _ = runner.answer(state, FIELDS, 7)
    state = runner.back(state, FIELDS)
    step = runner.step(state, FIELDS)
    assert step is not None and t.value_input(step) == "7"
    assert t.value_input(step_of("hazards")) == ""


def test_the_review_lists_answers_and_names_what_is_missing() -> None:
    state = runner.start(FIELDS)
    state, _ = runner.answer(state, FIELDS, "Ladders")
    view = runner.review(state, FIELDS)
    page = t.review_page(view, "Toolbox talk")
    lines = plain_lines(page)
    assert lines[0] == "Toolbox talk"
    assert any(line.startswith("Question topic") and "Ladders" in line for line in lines)
    assert "Missing" in lines and "count" in lines


def test_log_cells_use_words_and_dashes() -> None:
    sub = submission(7, TPL, "Accepted", "user:rob", [])
    cells = t.submission_cells(sub.row, {TPL.id: "Toolbox talk"}, PEOPLE)
    assert cells == ("P123-FRM-0007", "Toolbox talk", "Accepted", "Rob Lee", "2026-11-10")
    # a person the labels cannot name reads someone, never the username
    assert t.submission_cells(sub.row, {TPL.id: "Toolbox talk"})[3] == "someone"
    draft = submission(8, TPL, "Draft", "user:kim", [])
    assert t.submission_cells(draft.row, {})[0] == t.DRAFT_NUMBER
    assert t.submission_cells(draft.row, {})[1] == "—"
    assert t.template_cells(TPL) == ("TPL-0001", "Toolbox talk", "Published", "1", "6")


def test_summaries_count_by_state() -> None:
    assert t.submission_summary({"Submitted": 2, "Accepted": 1}, 3, 3) == (
        "3 form submissions: 2 Submitted, 1 Accepted"
    )
    assert t.submission_summary({}, 0, 0) == "0 form submissions"
    assert t.template_summary(1, 1) == "1 form template"
    assert t.template_summary(4, 2) == "2 of 4 form templates"


def test_the_record_page_shows_questions_by_their_words() -> None:
    sub = submission(
        2, TPL, "Accepted", "user:rob", [{"q": "topic", "value": "Drill", "note": "serviced"}]
    )
    lines = plain_lines(t.submission_page(sub, TPL, FIELDS, PEOPLE))
    assert lines[0] == "P123-FRM-0002 · Toolbox talk"
    assert lines[1] == "Accepted"
    assert any(ln.startswith("Question topic") and "Drill (serviced)" in ln for ln in lines)
    assert any(ln.startswith("Reviewed by") and "Ada Admin" in ln for ln in lines)
    assert any(ln.startswith("Note") and "Checked and filed." in ln for ln in lines)
    panel = plain_lines(t.submission_page(sub, TPL, FIELDS, panel=True))
    assert not any("Question topic" in ln for ln in panel)  # answers are for the record screen


def test_a_record_answer_is_what_the_reader_may_see_never_the_id() -> None:
    stored = "01HIDDENRECORDID000000000A"
    sub = submission(3, TPL, "Accepted", "user:rob", [{"q": "topic", "value": stored}])
    for seen in ("P123-ITM-0001", "not available"):
        told = dataclasses.replace(sub, lookups={"topic": seen})
        lines = "\n".join(plain_lines(t.submission_page(told, TPL, FIELDS, PEOPLE)))
        assert seen in lines and stored not in lines


def test_a_list_answer_reads_joined_and_none_is_a_dash() -> None:
    assert t.answer_text(["Falls", "Lifting"]) == "Falls, Lifting"
    assert t.answer_text(None) == "—" and t.answer_text([]) == "—"


# --- U4: date shortcuts, leaving, partial answers ---------------------------------------------

MON = date(2026, 11, 30)  # a Monday
DATE_STEP = runner.Step(
    id="d",
    text="When",
    kind="date",
    required=True,
    section=None,
    help=None,
    unit=None,
    min=None,
    max=None,
    choices=(),
    value=None,
    note=None,
    number=1,
    total=1,
)


def test_date_shortcuts_table() -> None:
    table = {
        "t": "2026-11-30",
        "y": "2026-11-29",  # YESTERDAY (owner D4), not tomorrow
        "+0": "2026-11-30",
        "+1": "2026-12-01",
        "+30": "2026-12-30",
        "+3650": "2036-11-27",
        "tue": "2026-12-01",
        "fri": "2026-12-04",
        "sun": "2026-12-06",
        "mon": "2026-12-07",  # typed on a Monday: next week, not today
        "Monday": "2026-12-07",
        " FRI ": "2026-12-04",
    }
    for raw, want in table.items():
        found = t.resolve_date(raw, MON)
        assert found is not None and found.isoformat() == want, raw
    for raw in ("", "+", "+3651", "-1", "+ 5", "+1d", "fr", "2026-12-04", "tomorrow", "yy"):
        assert t.resolve_date(raw, MON) is None, raw


def test_weekdays_across_a_month_end() -> None:
    friday = date(2026, 10, 30)
    assert t.resolve_date("mon", friday) == date(2026, 11, 2)
    assert t.resolve_date("thu", friday) == date(2026, 11, 5)
    assert t.resolve_date("fri", friday) == date(2026, 11, 6)  # the next Friday, not today
    assert t.resolve_date("+3", friday) == date(2026, 11, 2)
    assert t.resolve_date("t", date(2026, 12, 31)) == date(2026, 12, 31)
    assert t.resolve_date("+1", date(2026, 12, 31)) == date(2027, 1, 1)
    assert t.resolve_date("y", date(2026, 3, 1)) == date(2026, 2, 28)


def test_the_echo_names_the_day() -> None:
    assert t.date_echo("fri", MON) == "fri -> 2026-12-04 (Fri)"
    assert t.date_echo("Mon", MON) == "mon -> 2026-12-07 (Mon)"
    assert t.date_echo("2026-12-04", MON) == "" and t.date_echo("", MON) == ""


def test_a_date_answer_takes_a_shortcut_only_with_a_today() -> None:
    assert t.parse_answer(DATE_STEP, "fri", MON) == "2026-12-04"
    assert t.parse_answer(DATE_STEP, "2026-12-04", MON) == "2026-12-04"
    assert t.parse_answer(DATE_STEP, "someday", MON) == "someday"  # the rules refuse it
    assert t.parse_answer(DATE_STEP, "fri") == "fri"
    assert t.parse_answer(step_of("topic"), "t", MON) == "t"  # not a date question


def test_leaving_asks_only_when_dirty_and_a_second_esc_keeps() -> None:
    assert t.leave_choice(False) == "leave" and t.leave_choice(True) == "ask"
    assert t.leave_answer("s") == "save" and t.leave_answer("d") == "discard"
    assert t.leave_answer("k") == "keep" and t.leave_answer("escape") == "keep"
    assert t.leave_answer("x") is None and t.leave_answer("enter") is None
    assert t.KEY_FILL == "Enter answer  Up back  Ctrl+S save draft  Esc leave"
    assert t.draft_saved_text("14:32") == "Draft saved 14:32"


def test_partial_answers_are_the_entered_ones_in_field_order() -> None:
    state = runner.start(FIELDS)
    state, _ = runner.answer(state, FIELDS, "Ladders")
    state, _ = runner.answer(state, FIELDS, 4, note="four")
    got = t.partial_answers(runner.review(state, FIELDS), fmt=2)
    assert got == [{"q": "topic", "value": "Ladders"}, {"q": "count", "value": 4, "note": "four"}]
    assert t.partial_answers(runner.review(runner.start(FIELDS), FIELDS), fmt=2) == []
