"""The closed set of lines a fill sends, and what ``render`` takes (P2-SITEFORMS-S6; ADR-0038 d1;
plan Sec-7)."""

from __future__ import annotations

import string

import pytest
from tl_core.channels import formfill  # noqa: F401
from tl_core.channels.formfill import lines, parse
from tl_core.channels.limits import segments
from tl_core.channels.notify import templates
from tl_core.channels.notify.templates import MAX_PROMPT_CHARS, TEMPLATE_IDS, TemplateError, render

NEW = (
    "form.list",
    "form.empty",
    "form.nofill",
    "form.exists",
    "form.dropped",
    "form.saved",
    "form.link",
    "form.ready",
    "form.idle",
    "form.bad",
    "form.first",
    "form.required",
    "form.toolong",
    "form.hint",
    "form.question",
    "optout.fill",
)
#: The list and the prompt are the two lines that may run to several segments.
LONG = {"form.list", "form.question", "optout.fill"}
FILLED = {
    "form.list": {"listed": [(1, "daily-prestart", "P123-FDS-0001", "06:30")]},
    "form.link": {"url": "https://tl.example/web/forms/t/X?project=P123"},
    "form.ready": {"url": "https://tl.example/web/forms/t/X?project=P123"},
    "form.bad": {"shape": "a number from 0 to 99"},
    "form.question": {"prompt": "Question 1 of 2: Is the area clear?\n1 yes, 2 no, 3 n/a"},
}


def test_every_new_row_is_in_the_closed_set_and_takes_only_its_fillings() -> None:
    assert set(NEW) <= TEMPLATE_IDS
    for template_id in NEW:
        line = templates._TEXTS["en"][template_id]  # pyright: ignore[reportPrivateUsage]
        names = {f for _, f, _, _ in string.Formatter().parse(line) if f}
        assert names <= {"items", "shape", "prompt", "link"}
        text = render(template_id, **FILLED.get(template_id, {}))
        assert text.startswith("Throughline: ") or template_id == "optout.fill"
        if template_id not in LONG:
            assert segments(text) == 1, template_id


def test_the_opt_out_line_of_a_fill_is_the_opt_out_line_and_one_sentence() -> None:
    plain, fill = render("optout.confirm"), render("optout.fill")
    assert fill.startswith(plain)
    assert fill.removeprefix(plain) == " Your form was not sent and its answers are deleted."


def test_the_list_holds_at_most_five_forms_and_only_a_code_a_key_and_a_time() -> None:
    five = [(i, "daily-prestart", f"P1-FDS-000{i}", "06:30") for i in range(1, 6)]
    items = [x for x in render("form.list", listed=five).split("\n") if x[:1].isdigit()]
    assert len(items) == 5
    with pytest.raises(TemplateError):
        render("form.list", listed=[*five, (6, "x", None, None)])
    with pytest.raises(TemplateError):
        render("form.list", listed=[])
    for bad in (
        (1, "Daily Prestart", None, None),  # a title is not a code
        (1, "daily-prestart", "a key with spaces", None),
        (1, "daily-prestart", None, "6:30 am"),
        (0, "daily-prestart", None, None),
    ):
        with pytest.raises(TemplateError):
            render("form.list", listed=[bad])


def test_a_shape_is_one_of_the_closed_phrases_and_an_answer_is_not() -> None:
    for shape in ("a number", "1, 2 or 3", "a date as YYYY-MM-DD", "a time as HH:MM"):
        assert shape in render("form.bad", shape=shape)
    with pytest.raises(TemplateError):
        render("form.bad", shape="Bay 3")
    with pytest.raises(TemplateError):
        render("form.bad", shape="")


def test_a_prompt_is_bounded_and_never_empty() -> None:
    assert render("form.question", prompt="x" * MAX_PROMPT_CHARS).endswith("x")
    for bad in ("", "x" * (MAX_PROMPT_CHARS + 1), "a\x00b"):
        with pytest.raises(TemplateError):
            render("form.question", prompt=bad)


def test_a_link_is_a_web_address_and_none_says_on_the_web() -> None:
    with pytest.raises(TemplateError):
        render("form.link", url="javascript:alert(1)")
    assert render("form.link") == "Throughline: fill that form on the web."


def test_a_line_that_takes_no_filling_ignores_none_it_is_given_by_name() -> None:
    assert render("form.nofill") == render("form.nofill", shape="a number")  # fixed: no slot


def test_the_shape_of_each_kind_is_in_the_set_and_never_the_bounds_of_a_hostile_field() -> None:
    kinds = (
        {"kind": "number", "min": 0, "max": 99},
        {"kind": "number", "min": 1.5},
        {"kind": "number", "max": 10},
        {"kind": "number"},
        {"kind": "number", "min": "evil {x}", "max": None},
        {"kind": "yes_no_na"},
        {"kind": "choice", "choices": ["a", "b"]},
        {"kind": "multi", "choices": ["a", "b"]},
        {"kind": "date"},
        {"kind": "time"},
        {"kind": "text"},
        {"kind": "photo"},
    )
    for field in kinds:
        assert render("form.bad", shape=parse.shape_of(field))
    assert lines.bad("a number")[0] == "form.bad"
