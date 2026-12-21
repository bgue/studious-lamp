"""The verbs of a fill: ``FORMS``, ``FILL``, ``BACK``, ``SKIP``, ``SAVE``, ``NO`` and the end of the
questions (P2-SITEFORMS-S6; ADR-0037 d2; design 5.3)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest
from tl_mod_forms import message_catalog

sys.path.insert(0, str(Path(__file__).parent))

from tl_core.channels.formfill import store as formfill_store  # noqa: E402
from tl_core.channels.inbound import Received  # noqa: E402
from tl_core.channels.notify.templates import (  # noqa: E402
    FORM_BAD,
    FORM_DROPPED,
    FORM_EMPTY,
    FORM_EXISTS,
    FORM_FIRST,
    FORM_LINK,
    FORM_NOFILL,
    FORM_REFUSED,
    FORM_REQUIRED,
    FORM_SAVED,
    FORM_TOOLONG,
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
NOFILL = render(FORM_NOFILL)
EXISTS = render(FORM_EXISTS)
DROPPED = render(FORM_DROPPED)
FIRST = render(FORM_FIRST)
REQUIRED = render(FORM_REQUIRED)
SAVED = render(FORM_SAVED)
EMPTY = render(FORM_EMPTY)


def bad(shape: str) -> str:
    return render(FORM_BAD, shape=shape)


def ask(f: FillField, body: str, **kw: Any) -> list[str]:
    """Text ``body`` as uma; the lines it drew, oldest first."""
    before = len(f.bodies(f.lab.sms))
    f.text(body, **kw)
    return f.bodies(f.lab.sms)[before:]


def start(f: FillField) -> str:
    template = f.ready()
    assert "Is the area clear?" in ask(f, "FILL 1")[0]
    return template


# --- FORMS and FILL -----------------------------------------------------------


def test_forms_lists_the_message_forms_of_the_person_by_code_key_and_time(
    fill_field: FillField,
) -> None:
    fill_field.template()
    key = fill_field.distribute(due_time="06:30")
    (line,) = ask(fill_field, "FORMS")
    assert line.splitlines()[1] == f"1. daily-prestart {key} due 06:30"
    assert fill_field.fill_row() is None  # a list starts nothing
    assert "Daily pre-start" not in line  # a heading is the controller's text: never sent


def test_forms_lists_at_most_five_and_only_the_message_ones_and_only_the_persons_own(
    fill_field: FillField,
) -> None:
    for n in range(7):
        fill_field.template(f"form-{n}")
        fill_field.distribute(f"form-{n}", heading=f"Form {n}")
    fill_field.template("web-only", channels=["web"])
    fill_field.distribute("web-only", surfaces=["web"])
    fill_field.template("for-rob")
    fill_field.distribute("for-rob", audience=["account:rob"])
    (line,) = ask(fill_field, "FORMS")
    shown = [x for x in line.splitlines() if x[:1].isdigit()]
    assert len(shown) == 5
    assert "web-only" not in line and "for-rob" not in line
    assert ask(fill_field, "FORMS") == [line]  # the numbering is stable


def test_a_person_with_no_form_is_told_so_and_a_bare_fill_answers_as_forms_does(
    fill_field: FillField,
) -> None:
    assert ask(fill_field, "FORMS") == [EMPTY]
    fill_field.ready()
    listed = ask(fill_field, "FORMS")
    assert ask(fill_field, "FILL") == listed
    assert fill_field.fill_row() is None


def test_fill_by_number_and_by_code_start_the_same_fill_and_the_first_question_is_asked(
    fill_field: FillField,
) -> None:
    template = fill_field.ready()
    (first,) = ask(fill_field, "fill 1")
    assert first.startswith("Throughline: Question 1 of 7: Is the area clear?\n1 yes, 2 no, 3 n/a")
    row = fill_field.fill_row()
    assert row is not None and template in row.template_pin_json
    assert row.target_json == "{}" and row.answers_json == "[]"
    assert '"at":"ok"' in row.state_json and "answer" not in row.state_json
    ask(fill_field, "NO")
    assert ask(fill_field, "Fill Daily-Prestart")[0] == first  # the code, any case
    assert fill_field.fill_row().fill_id != row.fill_id  # a new fill, a new nonce


def test_a_second_fill_keeps_the_first_and_says_how_to_drop_it(fill_field: FillField) -> None:
    start(fill_field)
    ask(fill_field, "1")
    before = fill_field.fill_row()
    assert ask(fill_field, "FILL 1") == [EXISTS]
    after = fill_field.fill_row()
    assert (after.fill_id, after.answers_json, after.touched_at) == (
        before.fill_id,
        before.answers_json,
        before.touched_at,
    )


def test_fill_of_a_number_out_of_range_an_unknown_code_and_a_form_not_yours_read_alike(
    fill_field: FillField,
) -> None:
    fill_field.template()
    fill_field.distribute(audience=["account:rob"])  # uma is not in it
    fill_field.template("hidden-from-uma", channels=["web", "message"])
    sent = []
    for body in ("FILL 9", "FILL 0", "FILL nothing-like-it", "FILL daily-prestart", "FILL 1"):
        events = fill_field.count("events")
        sent.append((ask(fill_field, body), fill_field.count("events") - events))
    assert {tuple(lines) for lines, _ in sent} == {(NOFILL,)}
    assert len({n for _, n in sent}) == 1  # the same writes: the reply's MessageSent only
    assert fill_field.fill_row() is None
    assert (
        fill_field.events("Form.Created") == [] and fill_field.events("Submission.Submitted") == []
    )


def test_a_third_token_and_a_second_that_is_not_a_key_are_nofill(fill_field: FillField) -> None:
    fill_field.ready()
    for body in ("FILL 2 KEY", "FILL 1 P123-FDS-0001 extra", "FILL 1 two words", "FILL ../x"):
        assert ask(fill_field, body) == [NOFILL], body
    assert fill_field.fill_row() is None


def test_a_form_with_a_key_and_a_web_only_form_answer_the_link_and_start_nothing(
    fill_field: FillField,
) -> None:
    web = render(FORM_LINK, url=f"{fill_field.lab.base}")  # the base is the lab's
    fill_field.ready()
    fill_field.template("web-only", channels=["web"])
    fill_field.distribute("web-only", surfaces=["web"])
    keyed = ask(fill_field, "FILL daily-prestart P123-FDS-0001")
    plain = ask(fill_field, "FILL web-only")
    for line in (*keyed, *plain):
        assert line.startswith("Throughline: fill that form on the web. " + fill_field.lab.base)
        assert "/web/forms/t/" in line and "?project=P123" in line
    assert web.startswith("Throughline: fill that form on the web.")
    assert fill_field.fill_row() is None


def test_an_intake_template_and_one_with_a_required_signature_are_not_offered(
    fill_field: FillField,
) -> None:
    forms = fill_field.forms()
    sign = [*_text_field(), _field("sig", "signature")]
    fill_field.template("sign-off", fields=sign, channels=["web"])
    fill_field.distribute("sign-off", surfaces=["web"])
    intake = forms.intake_template()
    assert intake and ask(fill_field, "FORMS") == [EMPTY]
    assert "/web/forms/t/" in ask(fill_field, "FILL sign-off")[0]
    assert fill_field.fill_row() is None


def _field(fid: str, kind: str, **more: Any) -> dict[str, Any]:
    from tl_testkit.forms.forms_world import field

    return field(fid, kind, **more)


def _text_field() -> list[dict[str, Any]]:
    return [_field("topic", "text")]


# --- the answers --------------------------------------------------------------


def test_each_kind_takes_its_answer_and_moves_on(fill_field: FillField) -> None:
    start(fill_field)
    steps = [
        ("1", "Question 2 of 7"),
        ("1,5", "Question 3 of 7"),
        ("green", "Question 4 of 7"),
        ("1 3", "Question 5 of 7"),
        ("2026-03-02", "Question 6 of 7"),
        ("07:15", "Question 7 of 7"),  # the optional photo is skipped by the driver
        ("Mind the gap", None),
    ]
    line = ""
    for text, next_question in steps:
        (line,) = ask(fill_field, text)
        assert next_question is None or next_question in line, (text, line)
    assert fill_field.answered() == {
        "ok": "yes",
        "count": 1.5,
        "colour": "Green",
        "tools": ["Saw", "Ladder"],
        "day": "2026-03-02",
        "at": "07:15",
        "note": "Mind the gap",
    }
    assert "Reply YES " in line and "7 Mind the gap" in line  # the questions ended: the review
    assert '"phase":"review"' in fill_field.fill_row().state_json


def test_a_refused_answer_repeats_the_question_names_the_shape_and_never_the_answer(
    fill_field: FillField,
) -> None:
    start(fill_field)
    marker = "zq-marker-7731"
    cases = [
        (marker, "1, 2 or 3"),
        ("NO", None),  # the discard word is never an answer: it drops the form
    ]
    refused, expected = cases[0]
    got = ask(fill_field, refused)
    assert got[0] == bad(expected) and "Question 1 of 7" in got[1]
    assert marker not in "".join(got)
    assert fill_field.answered() == {}
    ask(fill_field, "1")
    for text, shape, question in (
        ("100", "a number from 0 to 99", "Question 2"),
        ("ten", "a number from 0 to 99", "Question 2"),
    ):
        got = ask(fill_field, text)
        assert got[0] == bad(shape) and question in got[1], text
        assert text not in got[0]
    ask(fill_field, "7")
    for text, shape in (("purple", "a number from 1 to 3"), ("4", "a number from 1 to 3")):
        assert ask(fill_field, text)[0] == bad(shape)
    ask(fill_field, "2")
    for text in ("1 1", "Saw Hammer"):
        assert ask(fill_field, text)[0] == bad("numbers from 1 to 3, as 1 3")
    ask(fill_field, "2")
    for text in ("2026-13-45", "tomorrow"):
        assert ask(fill_field, text)[0] == bad("a date as YYYY-MM-DD")

    ask(fill_field, "2026-03-02")
    for text in ("24:00", "noon"):
        assert ask(fill_field, text)[0] == bad("a time as HH:MM")
    assert fill_field.answered().keys() == {"ok", "count", "colour", "tools", "day"}
    assert marker not in str(fill_field.sent())


@pytest.mark.parametrize(
    "reached,text,shape",
    [
        (1, "-1", "a number from 0 to 99"),
        (3, "9", "numbers from 1 to 3, as 1 3"),
        (4, "02/03/2026", "a date as YYYY-MM-DD"),
    ],
)
def test_the_other_refused_answers_name_their_shape(
    fill_field: FillField, reached: int, text: str, shape: str
) -> None:
    start(fill_field)
    for good in ("1", "7", "2", "2")[:reached]:
        ask(fill_field, good)
    assert ask(fill_field, text)[0] == bad(shape)


def test_yes_no_na_takes_the_numbers_and_the_letters_and_no_is_the_discard_word(
    fill_field: FillField,
) -> None:
    forms = [_field(f"q{i}", "yes_no_na") for i in range(6)]
    fill_field.template(fields=forms)
    fill_field.distribute()
    ask(fill_field, "FILL 1")
    for text in ("Y", "yes", "N", "n/a", "2", "NA"):
        ask(fill_field, text)
    assert list(fill_field.answered().values()) == ["yes", "yes", "no", "na", "no", "na"]
    ask(fill_field, "FILL 1")
    assert ask(fill_field, "NO") == [DROPPED]  # never an answer
    assert fill_field.fill_row() is None


def test_back_skip_and_the_first_question(fill_field: FillField) -> None:
    start(fill_field)
    assert ask(fill_field, "BACK") == [FIRST]
    assert ask(fill_field, "SKIP") == [REQUIRED]
    assert fill_field.answered() == {}
    ask(fill_field, "1")
    ask(fill_field, "5")
    (back,) = ask(fill_field, "back")
    assert "Question 2 of 7" in back
    ask(fill_field, "6")
    assert fill_field.answered()["count"] == 6  # an answer given again replaces
    for text in ("1", "1", "1", "2026-03-02", "07:15"):
        ask(fill_field, text)
    ask(fill_field, "SKIP")  # the optional text question is left out
    row = fill_field.fill_row()
    assert '"phase":"review"' in row.state_json and "note" not in fill_field.answered()
    (back,) = ask(fill_field, "BACK")  # from the review to the last question, past the photo
    assert "Question 7 of 7" in back or "Question 8" in back
    assert "Anything else?" in back


def test_save_makes_one_draft_as_the_person_and_ends_the_fill(fill_field: FillField) -> None:
    start(fill_field)
    ask(fill_field, "1")
    ask(fill_field, "5")
    assert ask(fill_field, "SAVE") == [SAVED]
    (saved,) = fill_field.events("Submission.DraftSaved")
    binding = fill_field.binding("uma")
    assert (saved.actor, saved.source) == ("user:uma", f"channel:{binding}")
    assert fill_field.draft_count() == 1 and fill_field.fill_row() is None
    assert ask(fill_field, "SAVE")[0].startswith("Throughline: reply STOP")  # nothing open: help


def test_save_that_is_refused_keeps_the_fill_and_says_one_fixed_line(
    fill_field: FillField, monkeypatch: pytest.MonkeyPatch
) -> None:
    start(fill_field)
    ask(fill_field, "1")

    def boom(**_: Any) -> Any:
        raise ValueError("secret answer text must never reach the sender")

    monkeypatch.setattr(message_catalog, "SaveFormDraft", boom)
    assert ask(fill_field, "SAVE") == [render(FORM_REFUSED)]
    assert fill_field.fill_row() is not None and fill_field.draft_count() == 0


def test_no_drops_the_fill_and_voids_a_live_plan(fill_field: FillField) -> None:
    start(fill_field)
    ask(fill_field, "1")
    review = fill_field.review(fill="x" * 26)
    assert fill_field.form_plan("uma") is not None and review
    assert ask(fill_field, "NO") == [DROPPED]
    assert fill_field.fill_row() is None and fill_field.form_plan("uma") is None
    # nothing to drop: the bare NO is the stop-work's, which has no plan to cancel
    assert ask(fill_field, "NO")[0].startswith("Throughline: nothing to confirm")


def test_a_redelivered_message_does_not_advance_the_fill_twice(fill_field: FillField) -> None:
    start(fill_field)
    assert fill_field.text("1", provider_message_id="m-7") is Received.HANDLED
    assert fill_field.text("1", provider_message_id="m-7") is Received.DUPLICATE
    assert fill_field.answered() == {"ok": "yes"}
    assert len(fill_field.bodies(fill_field.lab.sms)) == 2  # question 1, then question 2 once


def test_the_answers_stop_at_their_size_and_the_fill_goes_on(
    fill_field: FillField, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(formfill_store, "MAX_ANSWERS_CHARS", 300)
    fields = [_field(f"t{i}", "text", required=False) for i in range(4)]
    fill_field.template("long-form", fields=fields)
    fill_field.distribute("long-form")
    ask(fill_field, "FILL 1")
    ask(fill_field, "a" * 100)
    got = ask(fill_field, "b" * 250)
    assert got[0] == render(FORM_TOOLONG) and "Question 2 of 4" in got[1]
    assert fill_field.answered() == {"t0": "a" * 100}  # nothing of the refused answer is kept
    ask(fill_field, "short")  # the fill goes on
    assert fill_field.answered() == {"t0": "a" * 100, "t1": "short"}
