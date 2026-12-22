"""The purge of an idle fill also clears what a bare reply would be posted to (P2-SITEFORMS-S10,
F2): the person was never told the form closed."""

from __future__ import annotations

import pytest  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.inbound import Received  # noqa: E402
from tl_core.channels.notify.send import NoticeRequest, write_notice  # noqa: E402
from tl_core.channels.notify.send import binding as bound_of  # noqa: E402
from tl_core.channels.notify.templates import HELP, render  # noqa: E402
from tl_core.util import new_ulid  # noqa: E402
from tl_mod_channel.handlers.purge import purge_due  # noqa: E402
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


def purge(f: FillField) -> None:
    with open_uow(f.lab.db) as uow:
        purge_due(uow.conn(), f.lab.clock.now)


def idle_fill(f: FillField) -> str:
    """A focus (a key typed before the fill), a fill left idle: the permit's key."""
    f.ready()
    f.lab.set("threads.enabled", True)
    f.lab.set("threads.enabled_types", ["permits.Permit"])
    key = f.key(f.permit())
    assert f.text(f"{key} on my way") is Received.POSTED
    f.text("FILL 1")
    f.lab.clock.advance(minutes=31)
    return key


def test_a_late_answer_after_the_purge_is_not_posted(fill_field: FillField) -> None:
    idle_fill(fill_field)
    purge(fill_field)
    assert fill_field.fill_row() is None
    before = len(fill_field.posts())
    assert fill_field.text("loose plank") is Received.HELPED
    assert len(fill_field.posts()) == before
    assert fill_field.bodies(fill_field.lab.sms)[-1] == render(HELP)


def test_a_key_typed_after_the_purge_is_the_focus_again(fill_field: FillField) -> None:
    key = idle_fill(fill_field)
    purge(fill_field)
    before = len(fill_field.posts())
    assert fill_field.text(f"{key} back now") is Received.POSTED
    assert fill_field.text("done") is Received.POSTED
    assert len(fill_field.posts()) == before + 2


@pytest.mark.parametrize("minutes", [0, 29])
def test_the_purge_leaves_the_focus_of_a_fill_that_is_not_idle(
    fill_field: FillField, minutes: int
) -> None:
    idle_fill(fill_field)
    fill_field.lab.clock.advance(minutes=minutes - 31)  # back to ``minutes`` after the FILL
    purge(fill_field)
    assert fill_field.fill_row() is not None
    row = fill_field.plan_row(fill_field.binding("uma"))
    assert row is not None and row.record_id


def noticed(f: FillField) -> None:
    """A form, a permit with a thread, and a notice about it sent to ``uma``: her focus."""
    f.lab.set("threads.enabled", True)
    f.lab.set("threads.enabled_types", ["permits.Permit"])
    f.template("one-note", fields=[field("note", "text", text="What did you see?")])
    f.distribute("one-note")
    permit = f.permit()
    with open_uow(f.lab.db) as uow:
        to = bound_of(uow.conn(), f.binding("uma"))
        assert to is not None
        req = NoticeRequest(
            permit, f.key(permit), "permit", "project:P123", "blocking", "notice.form_due"
        )
        write_notice(uow.conn(), new_ulid(), req, to, "sent", 1, f.lab.clock.now)


def test_the_notice_is_the_focus_without_a_purge(fill_field: FillField) -> None:
    noticed(fill_field)
    assert fill_field.text("loose plank") is Received.POSTED


def test_a_late_answer_to_a_review_is_not_posted_after_the_purge(fill_field: FillField) -> None:
    noticed(fill_field)
    fill_field.text("FILL 1")
    fill_field.text("Rail loose")
    assert fill_field.form_plan("uma") is not None
    fill_field.lab.clock.advance(minutes=31)
    purge(fill_field)
    assert fill_field.text("loose plank") is Received.HELPED
    assert fill_field.posts() == []


@pytest.mark.parametrize("answer", [None, "Y", "NO"])
def test_the_cleared_focus_outlives_a_stop_work_sent_before_the_purge(
    fill_field: FillField, answer: str | None
) -> None:
    noticed(fill_field)
    fill_field.text("FILL 1")
    fill_field.lab.clock.advance(minutes=25)
    fill_field.text("HALT crane zone B")
    fill_field.lab.clock.advance(minutes=6)
    purge(fill_field)
    assert fill_field.fill_row() is None
    if answer is not None:
        fill_field.text(answer)
    before = len(fill_field.posts())  # an answered stop-work writes its own system line
    fill_field.lab.clock.advance(minutes=6)
    assert fill_field.text("loose plank") is Received.HELPED
    assert len(fill_field.posts()) == before
