"""A fill and an opt-out (P2-SITEFORMS-S6; ADR-0037 d2, design 5.3; Sec-5): a reserved word always
wins, deletes the fill and its answers in the same unit and sends the fill variant of the line;
``HALT`` does not touch the fill; the walk of the sources."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from tl_core.channels.inbound import Received  # noqa: E402
from tl_core.channels.notify.templates import OPTOUT_CONFIRM, OPTOUT_FILL, render  # noqa: E402
from tl_testkit.channels.fill_world import (  # noqa: E402, I001
    CHAT_B,
    FillField,
    chat,
    clock,
    db,
    fill_field,
    sms,
)

__all__ = ["chat", "clock", "db", "fill_field", "sms"]
PLAIN = render(OPTOUT_CONFIRM)
FILL = render(OPTOUT_FILL)
SRC = Path(__file__).parents[1] / "src" / "tl_core" / "channels"


def ask(f: FillField, body: str, **kw: Any) -> list[str]:
    before = len(f.bodies(f.lab.sms))
    f.text(body, **kw)
    return f.bodies(f.lab.sms)[before:]


def filling(f: FillField, answers: tuple[str, ...] = ("Y",)) -> None:
    f.ready()
    ask(f, "FILL 1")
    for a in answers:
        ask(f, a)
    assert f.fill_row() is not None


def opted_out(f: FillField, who: str = "uma") -> bool:
    return (
        str(
            f.lab.rows("SELECT consent FROM cur_channel_binding WHERE id = :i", i=f.binding(who))[
                0
            ].consent
        )
        == "opted_out"
    )


@pytest.mark.parametrize(
    "body",
    ["STOP", "stop", "Stop now", "  stop  ", "STOP!!", "stop valve swap", "STOP. Thanks", "cancel"],
)
def test_an_opt_out_word_deletes_the_fill_and_sends_the_fill_line(
    fill_field: FillField, body: str
) -> None:
    filling(fill_field)
    assert ask(fill_field, body) == [FILL]
    assert fill_field.fill_row() is None and opted_out(fill_field)
    assert ask(fill_field, "1") == []  # nothing runs for an opted-out binding


def test_stop_as_the_first_word_of_an_answer_wins_and_a_later_stop_is_just_a_word(
    fill_field: FillField,
) -> None:
    from tl_testkit.forms.forms_world import field

    fill_field.template("one-note", fields=[field("note", "text", text="What did you see?")])
    fill_field.distribute("one-note")
    ask(fill_field, "FILL 1")
    ask(fill_field, "the valve stop")  # not the first word: an answer
    assert fill_field.answered() == {"note": "the valve stop"}
    ask(fill_field, "NO")
    ask(fill_field, "FILL 1")
    assert ask(fill_field, "stop valve swap") == [FILL]  # the first word: an opt-out
    assert fill_field.fill_row() is None


def test_valve_stop_is_an_answer_and_stop_valve_swap_is_not(fill_field: FillField) -> None:
    from tl_testkit.forms.forms_world import field

    fill_field.template("one-note", fields=[field("note", "text", text="What did you see?")])
    fill_field.distribute("one-note")
    ask(fill_field, "FILL 1")
    assert fill_field.text("valve stop") is Received.HANDLED
    assert not opted_out(fill_field) and fill_field.answered() == {"note": "valve stop"}
    assert fill_field.text("stop valve swap") is Received.OPTED_OUT
    assert opted_out(fill_field) and fill_field.fill_row() is None


def test_a_stop_without_a_fill_sends_the_plain_line(fill_field: FillField) -> None:
    fill_field.ready()
    assert ask(fill_field, "STOP") == [PLAIN]


def test_a_stop_press_on_the_chat_deletes_the_fill_and_sends_the_fill_line(
    fill_field: FillField,
) -> None:
    fill_field.ready()
    fill_field.ctext("FILL 1")
    fill_field.ctext("Y")
    assert fill_field.fill_row("rob") is not None
    fill_field.press("stop", sender=CHAT_B)
    assert fill_field.fill_row("rob") is None
    assert fill_field.bodies(fill_field.lab.chat)[-1] == FILL


def test_the_answers_go_in_the_same_unit_as_the_opt_out(
    fill_field: FillField, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The reply of the opt-out fails after the delete: both roll back together."""
    filling(fill_field)
    module = sys.modules["tl_core.channels.inbound.receive"]

    def boom(*a: Any, **k: Any) -> Any:
        raise RuntimeError("after the delete, before the commit")

    monkeypatch.setattr(module, "_confirm", boom)
    with pytest.raises(RuntimeError):
        fill_field.text("STOP")
    assert fill_field.fill_row() is not None and not opted_out(fill_field)


def test_the_kill_switch_path_deletes_the_fill_with_no_send(fill_field: FillField) -> None:
    filling(fill_field)
    fill_field.lab.set("channel.kill_switch", True)
    count = len(fill_field.lines())
    assert fill_field.text("STOP") is Received.OPTED_OUT
    assert len(fill_field.lines()) == count  # stop wins, nothing is sent
    assert fill_field.fill_row() is None and opted_out(fill_field)


def test_the_kill_switch_alone_reads_nothing_and_leaves_the_fill(fill_field: FillField) -> None:
    filling(fill_field)
    fill_field.lab.set("channel.kill_switch", True)
    assert fill_field.text("1") is Received.KILLED
    assert fill_field.fill_row() is not None


def test_start_after_a_stop_begins_a_new_fill_from_nothing(fill_field: FillField) -> None:
    filling(fill_field)
    ask(fill_field, "STOP")
    assert "messages are on again" in ask(fill_field, "START")[0]
    assert fill_field.fill_row() is None
    assert fill_field.answered() == {}
    assert "Question 1 of 7" in ask(fill_field, "FILL 1")[0]


def test_a_stop_from_a_shared_phone_clears_every_binding_it_silences(fill_field: FillField) -> None:
    filling(fill_field)
    ask(fill_field, "STOP")
    assert fill_field.fill_row() is None
    ask(fill_field, "STOP")  # a second one says nothing and changes nothing
    assert len(fill_field.bodies(fill_field.lab.sms)) == 3


# --- HALT ---------------------------------------------------------------------


def test_halt_takes_the_plan_slot_and_the_fill_waits_unchanged(fill_field: FillField) -> None:
    filling(fill_field, ("Y", "5"))
    fill_field.permit()
    before = fill_field.fill_row()
    fill_field.lab.clock.advance(minutes=4)
    ask(fill_field, "HALT crane zone B")
    after = fill_field.fill_row()
    assert (after.touched_at, after.state_json, after.answers_json, after.fill_id) == (
        before.touched_at,
        before.state_json,
        before.answers_json,
        before.fill_id,
    )
    assert fill_field.plan("uma") is not None


def test_halt_replaces_a_form_plan_and_the_fill_is_not_the_plan(fill_field: FillField) -> None:
    filling(fill_field)
    fill_field.permit()
    fill_field.review(fill=fill_field.fill_row().fill_id)
    assert fill_field.form_plan("uma") is not None
    ask(fill_field, "HALT crane zone B")
    assert fill_field.form_plan("uma") is None and fill_field.fill_row() is not None


# --- the sources --------------------------------------------------------------


def test_formfill_imports_no_module_and_no_gated_act_and_posts_no_thread() -> None:
    import re

    text = "\n".join(p.read_text() for p in sorted((SRC / "formfill").glob("*.py")))
    imports = re.findall(r"^\s*(?:from|import) ([\w.]+)", text, re.M)
    assert not [m for m in imports if m.startswith("tl_mod_")]
    assert not [m for m in imports if m.startswith("tl_core.channels.act")]
    assert "act_as_person" not in text
    assert "post_as_person" not in text and "set_focus" not in text and "begin_nested" in text
    # the one door to the gated act is the form plan's: used by SAVE and by the confirm's run (S7)
    assert "act_form_command" in text and text.count("act_form_command(") == 2
    # a system line is the only thing the fill posts, and only the run of the confirm posts it
    review = (SRC / "formfill" / "review.py").read_text()
    assert text.count("post_system(") == 1 and "post_system(" in review


def test_the_receive_routing_of_an_answer_never_reaches_the_thread() -> None:
    source = (SRC / "inbound" / "receive.py").read_text()
    route = source[source.index("def _fill_route") : source.index("def _press")]
    assert "_thread" not in route and "set_focus" not in route and "post_" not in route
