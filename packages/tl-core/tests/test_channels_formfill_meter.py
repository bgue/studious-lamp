"""Metering of a fill (P2-SITEFORMS-S7b; design 5.9): every prompt and reply of a fill goes through
``notify.reply.reply`` and is counted in ``ch_meter`` by the core segment count; a budget stop holds
the line and spends nothing; a confirm the budget cannot answer still runs once.

``form.capped`` (the one line a held fill would get) is NOT built: it needs a seventh essential id
or a prompt exception, and the essential set is fixed at six (S7b report, Blocked)."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

from tl_core.channels.limits import segments  # noqa: E402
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

QUESTIONS = 4
RAISE = "ptw-hot-work-request"
ANSWERS = ("Bay 3", "weld support", "1", "Ana", "1")


def ask(f: FillField, body: str) -> list[str]:
    before = len(f.bodies(f.lab.sms))
    f.text(body)
    return f.bodies(f.lab.sms)[before:]


def units(f: FillField) -> int:
    return int(f.lab.rows("SELECT COALESCE(SUM(units), 0) AS n FROM ch_meter")[0].n)


def spent_by_notices(f: FillField) -> int:
    return int(f.lab.rows("SELECT COALESCE(SUM(units), 0) AS n FROM ch_notice")[0].n)


def test_every_line_of_a_fill_is_metered_by_its_segments(fill_field: FillField) -> None:
    fields = [
        forms_world.field(f"n{i}", "number", text=f"Reading {i}?", min=0, max=99)
        for i in range(1, QUESTIONS + 1)
    ]
    fill_field.template("meter-form", fields=fields)
    fill_field.distribute("meter-form")
    fill_field.lab.sms.outbox.clear()
    base = units(fill_field)
    got = ask(fill_field, "FILL meter-form")
    for n in range(1, QUESTIONS + 1):
        got += ask(fill_field, str(n))
    got += ask(fill_field, "not a number at all")  # a refusal is a line too
    got += ask(fill_field, "FORMS")
    assert (
        len(got) == QUESTIONS + 3
    )  # the first question, each answer's line, the refusal, the list
    delivered = sum(segments(body, "sms") for body in fill_field.bodies(fill_field.lab.sms))
    assert units(fill_field) - base == delivered
    assert spent_by_notices(fill_field) >= delivered  # every reply is also a counted notice


def raise_review(f: FillField) -> str:
    f.permit()
    ask(f, f"FILL {RAISE}")
    last: list[str] = []
    for answer in ANSWERS:
        last = ask(f, answer)
    found = re.search(r"YES ([0-9]{4})", last[-1])
    assert found is not None
    return found.group(1)


def requested(f: FillField) -> list[Any]:
    return [e for e in f.events("Permit.Requested") if e.source.startswith("channel:")]


def test_a_confirm_after_the_budget_is_spent_runs_once_and_spends_nothing_more(
    fill_field: FillField,
) -> None:
    """The command was confirmed by the person and is not rolled back because the line that says so
    cannot be paid for; the budget is not exceeded and a second YES runs nothing."""
    code = raise_review(fill_field)
    fill_field.lab.set("channel.volume.monthly_cap_units", units(fill_field))
    held = units(fill_field)
    assert ask(fill_field, f"YES {code}") == []  # form.sent is held by the budget
    assert len(requested(fill_field)) == 1  # the command stands
    assert fill_field.fill_row() is None and units(fill_field) == held  # nothing spent
    again = ask(fill_field, f"YES {code}")  # S5's essential line: true for a used review too
    assert len(again) == 1 and "no longer waiting" in again[0] and len(requested(fill_field)) == 1
    assert "nothing was sent" not in again[0].lower()  # the command ran: the line must not say so
    assert "Check the web" in again[0]
