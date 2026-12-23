"""F7, F8 and F9 of the wave's security review (P2-SITEFORMS-S10): a disabled account, a digest
that outlived its answers, and lists cut without a word."""

from __future__ import annotations

import json
import logging
from typing import Any

import pytest  # noqa: E402
from tl_core.channels.notify.templates import UNKNOWN_KEY, render  # noqa: E402
from tl_mod_channel.handlers.purge import purge_due  # noqa: E402
from tl_mod_forms import due_notice, message_catalog  # noqa: E402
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
UNKNOWN = render(UNKNOWN_KEY)


def ask(f: FillField, body: str) -> list[str]:
    before = len(f.bodies(f.lab.sms))
    f.text(body)
    return f.bodies(f.lab.sms)[before:]


def disable(f: FillField, who: str = "uma") -> None:
    from sqlalchemy import text
    from tl_adapters.db import open_uow

    with open_uow(f.lab.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_account SET status = 'disabled' WHERE username = :u"), {"u": who}
        )


def one_note(f: FillField) -> None:
    f.template("one-note", fields=[field("note", "text", text="What did you see?")])
    f.distribute("one-note")


def reviewing(f: FillField) -> str:
    """A review waits for ``YES <code>``: the code."""
    one_note(f)
    ask(f, "FILL 1")
    got = ask(f, "Rail loose")[-1]
    return got.split("Reply YES ")[1].split()[0]


def plan_of(f: FillField) -> dict[str, Any]:
    row = f.plan_row(f.binding("uma"))
    return {} if row is None or row.plan_json is None else json.loads(str(row.plan_json))


# --- F7 -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("body", ["1", "SKIP", "SAVE", "BACK", "NO", "FORMS"])
def test_an_open_fill_of_a_disabled_account_is_dropped_as_an_unknown_key(
    fill_field: FillField, body: str
) -> None:
    fill_field.ready()
    ask(fill_field, "FILL 1")
    disable(fill_field)
    assert ask(fill_field, body) == [UNKNOWN]
    assert fill_field.fill_row() is None and fill_field.draft_count() == 0


def test_a_disabled_account_cannot_send_its_review_and_sees_no_form(
    fill_field: FillField,
) -> None:
    code = reviewing(fill_field)
    disable(fill_field)
    assert ask(fill_field, f"YES {code}") == [UNKNOWN]
    assert fill_field.fill_row() is None and fill_field.events("Submission.Submitted") == []
    assert ask(fill_field, "FORMS") != [] and "one-note" not in fill_field.last()
    ask(fill_field, "FILL one-note")
    assert fill_field.fill_row() is None


# --- F8 -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["NO", "YES", "purge", "idle"])
def test_the_plan_of_a_fill_that_is_gone_holds_no_digest(fill_field: FillField, how: str) -> None:
    code = reviewing(fill_field)
    assert plan_of(fill_field)["digest"]
    if how == "purge":
        fill_field.lab.clock.advance(minutes=29)
        from tl_adapters.db import open_uow

        fill_field.lab.set("forms.message.idle_minutes", 5)
        with open_uow(fill_field.lab.db) as uow:
            purge_due(uow.conn(), fill_field.lab.clock.now)
    elif how == "idle":
        fill_field.lab.set("forms.message.idle_minutes", 5)
        fill_field.lab.clock.advance(minutes=6)
        ask(fill_field, "late")
    else:
        ask(fill_field, f"YES {code}" if how == "YES" else "NO")
    assert fill_field.fill_row() is None
    assert set(plan_of(fill_field)) <= {"kind"}
    assert fill_field.form_plan("uma") is None


def test_dropping_a_fill_leaves_a_waiting_stop_work(fill_field: FillField) -> None:
    fill_field.ready()
    fill_field.permit()
    ask(fill_field, "FILL 1")
    ask(fill_field, "HALT crane zone B")
    fill_field.text("STOP")  # the opt-out deletes the fill
    assert plan_of(fill_field)["kind"] == "halt"


# --- F9 -----------------------------------------------------------------------------------------


def test_the_due_notice_reads_every_page_of_distributions_and_of_a_persons_rows(
    fill_field: FillField, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(due_notice, "MAX_LIMIT", 2)
    fill_field.template()
    for _ in range(5):  # five due distributions, two read at a time
        fill_field.distribute(due_time="06:30", audience=["account:uma"])
    fill_field.lab.clock.advance(days=1)
    stats = due_notice.run_due(
        fill_field.env().open_uow, fill_field.lab.env(), fill_field.lab.clock.now
    )
    assert stats.due == 5


def test_a_cut_list_of_a_persons_own_forms_says_so_in_counts_only(
    fill_field: FillField,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    fill_field.template()
    keys = [fill_field.distribute(), fill_field.distribute()]
    monkeypatch.setattr(message_catalog, "_ROWS", 1)
    with caplog.at_level(logging.WARNING, logger=message_catalog.__name__):
        ask(fill_field, "FORMS")
    found = [r.getMessage() for r in caplog.records if r.name == message_catalog.__name__]
    assert found == ["a person's forms by message are cut: 1 rows left out, 1 of 1 projects read"]
    assert not any(k in found[0] for k in [*keys, "uma", "daily"])
