"""The purge of an idle fill also clears what a bare reply would be posted to (P2-SITEFORMS-S10,
F2): the person was never told the form closed."""

from __future__ import annotations

import pytest  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.inbound import Received  # noqa: E402
from tl_core.channels.notify.templates import HELP, render  # noqa: E402
from tl_mod_channel.handlers.purge import purge_due  # noqa: E402
from tl_testkit.channels.fill_world import (  # noqa: E402, I001
    FillField,
    chat,
    clock,
    db,
    fill_field,
    sms,
)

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
