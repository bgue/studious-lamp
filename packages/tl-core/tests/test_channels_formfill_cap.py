"""The prompts of a live fill and the caps (P2-SITEFORMS-S6, decision of the orchestrator).

A prompt is a reply in a conversation the person started: the per-day cap does not hold it
(``day_cap=False``, prompts only). The kill switch, the monthly budget, STOP and the fill's expiry
still stop it, and every other caller of ``reply`` still meets the day cap.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.formfill import lines  # noqa: E402
from tl_core.channels.formfill.lines import ESSENTIAL_IDS, PROMPT_IDS  # noqa: E402
from tl_core.channels.notify.reply import reply  # noqa: E402
from tl_core.channels.notify.templates import FORM_DROPPED, FORM_IDLE, render  # noqa: E402
from tl_core.settings import resolver  # noqa: E402
from tl_testkit.channels.fill_world import (  # noqa: E402, I001
    FillField,
    chat,
    clock,
    db,
    fill_field,
    sms,
)
from tl_testkit.forms import forms_world  # noqa: E402

__all__ = ["chat", "clock", "db", "fill_field", "sms"]

QUESTIONS = 12
KEEP_DEFAULT_DAY_CAP = True  # this module runs at the default cap of 6


def twelve() -> list[dict[str, Any]]:
    return [
        forms_world.field(f"n{i}", "number", text=f"Reading {i}?", min=0, max=99)
        for i in range(1, QUESTIONS + 1)
    ]


def ask(f: FillField, body: str) -> list[str]:
    before = len(f.bodies(f.lab.sms))
    f.text(body)
    return f.bodies(f.lab.sms)[before:]


def begin(f: FillField) -> None:
    f.template(fields=twelve())
    f.distribute()
    assert "Question 1 of 12" in ask(f, "FILL 1")[0]


def used(f: FillField) -> int:
    return int(f.lab.rows("SELECT COALESCE(SUM(units), 0) AS n FROM ch_meter")[0].n)


def day_cap_of(f: FillField) -> Any:
    with open_uow(f.lab.db, readonly=True) as uow:
        return resolver.value_of(uow.conn(), "channel.notices.per_person_per_day")


def test_the_default_day_cap_is_six_and_a_fill_of_twelve_questions_completes(
    fill_field: FillField,
) -> None:
    assert day_cap_of(fill_field) == 6
    begin(fill_field)
    for n in range(1, QUESTIONS):
        (line,) = ask(fill_field, str(n))
        assert f"Question {n + 1} of 12" in line  # every prompt came, past the sixth
    # the review ends the questions and is a prompt too: the person gets it past the day cap
    (review,) = ask(fill_field, "12")
    assert "Reply YES " in review and "to send" in review
    assert '"phase":"review"' in fill_field.fill_row().state_json
    assert len(fill_field.answered()) == QUESTIONS
    sent = fill_field.lab.rows("SELECT COUNT(*) AS n FROM ch_notice WHERE state = 'sent'")[0].n
    assert sent > 6  # the notices of the day are counted, only not held by the cap


def test_only_a_prompt_skips_the_day_cap_and_no_line_through_reply_is_essential(
    fill_field: FillField, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[str, bool, bool]] = []

    def spy(*args: Any, **kw: Any) -> Any:
        seen.append((args[4], kw.get("essential", False), kw.get("day_cap", True)))
        return reply(*args, **kw)

    monkeypatch.setattr("tl_core.channels.formfill.driver.reply", spy)
    fill_field.template()
    fill_field.distribute()
    for body in ("FORMS", "FILL 1", "Y", "BACK", "BACK", "SKIP", "x", "FORMS", "NO"):
        ask(fill_field, body)
    ids = {template_id for template_id, _, _ in seen}
    assert {"form.list", "form.question", "form.bad", "form.first", "form.required"} <= ids
    for template_id, essential, day_cap in seen:
        assert (template_id in PROMPT_IDS) == (not day_cap), template_id
        assert essential is False and template_id not in ESSENTIAL_IDS, template_id


def test_the_essential_lines_are_these_six_and_no_other() -> None:
    assert ESSENTIAL_IDS == {
        "form.dropped",
        "form.idle",
        "form.locked",
        "optout.fill",
        "form.link",
        "form.saved",
    }
    assert PROMPT_IDS == {
        "form.question",
        "form.bad",
        "form.ready",
        "form.review",  # S7: the review and the line after the send are prompts, not essential
        "form.review_long",
        "form.sent",
    }
    assert not PROMPT_IDS & ESSENTIAL_IDS


def test_a_sender_looping_at_the_review_meets_the_day_cap(fill_field: FillField) -> None:
    fill_field.template("one-note", fields=[forms_world.field("note", "text", text="Seen?")])
    fill_field.distribute("one-note")
    ask(fill_field, "FILL 1")
    ask(fill_field, "Rail loose")  # the review: every other word is the one hint line
    got = [ask(fill_field, "a free word") for _ in range(30)]
    hints = [x for x in got if x]
    assert 0 < len(hints) < 6  # held once the day's count (prompts included) reached 6
    assert got[-1] == [] and got[0] != []


def test_the_budget_holds_a_non_essential_line_too(fill_field: FillField) -> None:
    fill_field.template("one-note", fields=[forms_world.field("note", "text", text="Seen?")])
    fill_field.distribute("one-note")
    ask(fill_field, "FILL 1")
    ask(fill_field, "Rail loose")
    assert ask(fill_field, "a free word") != []
    fill_field.lab.set("channel.volume.monthly_cap_units", used(fill_field))
    assert ask(fill_field, "a free word") == []


def test_the_essential_lines_still_go_when_the_day_cap_and_the_budget_are_spent(
    fill_field: FillField,
) -> None:
    begin(fill_field)
    fill_field.lab.set("channel.volume.monthly_cap_units", used(fill_field))
    for _ in range(8):
        ask(fill_field, "FORMS")
    assert ask(fill_field, "FORMS") == [] and ask(fill_field, "FILL 1") == []  # held
    (dropped,) = ask(fill_field, "NO")
    assert dropped == render(FORM_DROPPED)  # essential: sent over both


def test_the_kill_switch_stops_a_prompt(fill_field: FillField) -> None:
    begin(fill_field)
    ask(fill_field, "1")
    fill_field.lab.set("channel.kill_switch", True)
    before = used(fill_field)
    assert ask(fill_field, "2") == []  # nothing sent; the answer is not echoed anywhere
    assert used(fill_field) == before


def test_a_spent_monthly_budget_stops_a_prompt_but_not_an_essential_line(
    fill_field: FillField,
) -> None:
    begin(fill_field)
    for n in range(1, 8):  # past the day cap of 6, so only the budget can stop the next
        ask(fill_field, str(n))
    fill_field.lab.set("channel.volume.monthly_cap_units", used(fill_field))
    spent = used(fill_field)
    assert ask(fill_field, "8") == []  # the prompt is held by the monthly budget
    assert used(fill_field) == spent
    assert len(ask(fill_field, "NO")) == 1  # the discard line is essential and still goes


def test_a_wrong_answer_line_is_held_by_the_budget_too(fill_field: FillField) -> None:
    begin(fill_field)
    fill_field.lab.set("channel.volume.monthly_cap_units", used(fill_field))
    assert ask(fill_field, "not a number") == []


def test_stop_ends_the_fill_and_a_later_answer_gets_no_prompt(fill_field: FillField) -> None:
    begin(fill_field)
    for n in range(1, 8):
        ask(fill_field, str(n))
    assert len(ask(fill_field, "STOP")) == 1  # the one opt-out line
    assert fill_field.fill_row() is None
    assert ask(fill_field, "9") == []  # opted out: nothing more is sent


def test_an_expired_fill_gets_the_idle_line_and_no_prompt(fill_field: FillField) -> None:
    begin(fill_field)
    for n in range(1, 8):
        ask(fill_field, str(n))
    fill_field.lab.clock.advance(minutes=31)
    assert ask(fill_field, "8") == [render(FORM_IDLE)]
    assert fill_field.fill_row() is None


def test_a_non_prompt_line_sent_by_the_driver_is_still_held_by_the_day_cap(
    fill_field: FillField, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The exemption follows the template id, not the call: any other id meets the cap."""
    monkeypatch.setattr(lines, "question", lambda prompt: lines.help_line())
    fill_field.lab.set("channel.notices.per_person_per_day", 1)
    fill_field.ready()
    assert len(ask(fill_field, "FILL 1")) == 1  # the first of the day
    assert ask(fill_field, "Y") == []  # the second is held: it is not a prompt id


def _to_the_last_question(f: FillField) -> None:
    begin(f)
    for n in range(1, QUESTIONS):  # past the day cap of 6; the next answer ends the questions
        ask(f, str(n))


def test_a_spent_monthly_budget_holds_the_review_and_the_fill_does_not_move(
    fill_field: FillField,
) -> None:
    _to_the_last_question(fill_field)
    fill_field.lab.set("channel.volume.monthly_cap_units", used(fill_field))
    assert ask(fill_field, "12") == []  # a prompt skips the day cap, not the budget
    assert '"phase":"review"' not in fill_field.fill_row().state_json  # hard stop: not advanced
    assert len(fill_field.answered()) == QUESTIONS - 1 and fill_field.form_plan("uma") is None


def test_the_kill_switch_holds_the_ready_line(fill_field: FillField) -> None:
    _to_the_last_question(fill_field)
    fill_field.lab.set("channel.kill_switch", True)
    assert ask(fill_field, "12") == []
