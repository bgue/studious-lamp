"""The one-use review link (P2-SITEFORMS-S7b; ADR-0037 d16; plan Sec-16).

A review too long for the segment limit carries a link to the signed-in fill page with the answers
loaded. The link is for one binding, one fill and one review; it dies when it is used, when ten
minutes pass, when the review is replaced, when the plan or the fill goes, and when the binding
stops; the table holds a hash and the token is nowhere else but the line."""

from __future__ import annotations

import logging
import re
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from sqlalchemy import event, text  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.formfill import link  # noqa: E402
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

MARKER = "zq-rail-7731"
TOKEN = re.compile(r"&fill=([0-9a-f]{20})(?!\w)")
LINE = re.compile(r"https://tl\.example/web/forms/t/(\w+)\?project=P123&fill=[0-9a-f]{20}")


def long_fields() -> list[dict[str, Any]]:
    f = forms_world.field
    return [f(f"t{i}", "text", text=f"Note {i}?") for i in (1, 2, 3)]


def ask(f: FillField, body: str) -> list[str]:
    before = len(f.bodies(f.lab.sms))
    f.text(body)
    return f.bodies(f.lab.sms)[before:]


def to_review(f: FillField, *, answer: str = MARKER) -> str:
    """uma fills a three-note general form to its (long) review line, returned."""
    f.lab.set("forms.message.review_segments", 1)
    f.template("long-form", fields=long_fields())
    f.distribute("long-form")
    assert "Question 1 of 3" in ask(f, "FILL long-form")[0]
    last: list[str] = []
    for n in range(3):
        last = ask(f, f"{answer} {n} " + "x" * 60)
    return last[-1]


def token_of(line: str) -> str:
    found = TOKEN.search(line)
    assert found is not None, line
    return found.group(1)


def redeem(f: FillField, token: str, account: str = "user:uma", **kw: Any) -> Any:
    with open_uow(f.lab.db) as uow:
        return link.redeem(uow.conn(), token, account, f.lab.clock.now, **kw)


def rows(f: FillField) -> list[Any]:
    return f.lab.rows("SELECT * FROM ch_form_link")


# --- the issue -------------------------------------------------------------------------------


def test_a_long_review_carries_the_count_the_code_and_one_link_and_no_answer(
    fill_field: FillField,
) -> None:
    line = to_review(fill_field)
    assert line.startswith("Throughline: 3 answers ready. Reply YES ")
    assert LINE.search(line) is not None and MARKER not in line
    (row,) = rows(fill_field)
    assert row.binding_id == fill_field.binding("uma") and row.used in (0, False)
    plan = fill_field.form_plan("uma")
    assert plan is not None and row.fill_id == plan.fill and row.digest == plan.digest
    assert len(row.link_hash) == 64


def test_the_table_holds_the_hash_and_the_token_is_only_in_the_line(
    fill_field: FillField, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        line = to_review(fill_field)
    token = token_of(line)
    assert token not in " ".join(str(v) for r in rows(fill_field) for v in tuple(r))
    assert token not in caplog.text and MARKER not in caplog.text
    events = fill_field.lab.rows("SELECT payload FROM events")
    assert not [e for e in events if token in str(e.payload) or MARKER in str(e.payload)]
    issued = link.IssuedLink(token, fill_field.lab.clock.now)
    assert token not in repr(issued)


def test_a_short_review_makes_no_link(fill_field: FillField) -> None:
    fill_field.template("short-form", fields=long_fields()[:1])
    fill_field.distribute("short-form")
    ask(fill_field, "FILL short-form")
    last = ask(fill_field, "yes")[-1]
    assert "Reply YES " in last and "fill=" not in last
    assert rows(fill_field) == []


def test_no_base_address_means_no_link_and_no_row(fill_field: FillField) -> None:
    fill_field.lab.base = ""
    line = to_review(fill_field)
    assert "fill=" not in line and "http" not in line
    assert line.startswith("Throughline: 3 answers ready.")
    assert rows(fill_field) == []


def test_a_permit_form_has_no_page_to_show_so_no_link(fill_field: FillField) -> None:
    fill_field.lab.set("forms.message.review_segments", 1)
    fill_field.permit()
    ask(fill_field, "FILL ptw-hot-work-request")
    for answer in (MARKER + " " + "x" * 30, "a" * 40, "1", "b" * 40, "1"):
        last = ask(fill_field, answer)
    assert last[-1].startswith("Throughline: 5 answers ready.") and "fill=" not in last[-1]
    assert rows(fill_field) == []


# --- the redeem ------------------------------------------------------------------------------


def test_the_signed_in_account_reads_the_answers_once(fill_field: FillField) -> None:
    token = token_of(to_review(fill_field))
    got = redeem(fill_field, token)
    assert got is not None and [a["value"] for a in got.answers][0].startswith(MARKER)
    assert redeem(fill_field, token) is None  # a second use
    assert redeem(fill_field, token, "user:uma") is None


def test_of_two_reads_at_once_only_the_one_that_claims_the_link_gets_the_answers(
    fill_field: FillField,
) -> None:
    """The other read marks the link used between this one's check and its claim."""
    token = token_of(to_review(fill_field))
    with open_uow(fill_field.lab.db) as uow:
        conn = uow.conn()
        fired: list[int] = []

        def other_read_wins(c: Any, _cur: Any, statement: str, *_rest: Any) -> None:
            if statement.startswith("UPDATE ch_form_link SET used") and not fired:
                fired.append(1)
                c.execute(text("UPDATE ch_form_link SET used = :yes"), {"yes": True})

        event.listen(conn, "before_cursor_execute", other_read_wins)
        got = link.redeem(conn, token, "user:uma", fill_field.lab.clock.now)
    assert fired and got is None


def test_another_account_reads_nothing_and_does_not_burn_the_link(fill_field: FillField) -> None:
    token = token_of(to_review(fill_field))
    assert redeem(fill_field, token, "user:rob") is None
    assert redeem(fill_field, token, "user:pam") is None
    assert redeem(fill_field, token) is not None  # still the person's own


def test_an_expired_link_reads_nothing(fill_field: FillField) -> None:
    token = token_of(to_review(fill_field))
    fill_field.lab.clock.set(fill_field.lab.clock.now + link.LINK_LIFE)  # the boundary is expired
    assert redeem(fill_field, token) is None


def test_the_link_works_until_its_last_second(fill_field: FillField) -> None:
    token = token_of(to_review(fill_field))
    fill_field.lab.clock.set(fill_field.lab.clock.now + link.LINK_LIFE - timedelta(seconds=1))
    assert redeem(fill_field, token) is not None


def test_a_new_review_voids_the_old_link_even_for_the_same_answers(fill_field: FillField) -> None:
    first = token_of(to_review(fill_field))
    ask(fill_field, "BACK")
    assert redeem(fill_field, first) is None  # the plan was voided
    again = ask(fill_field, f"{MARKER} 2 " + "x" * 60)[-1]
    second = token_of(again)
    assert second != first
    assert redeem(fill_field, first) is None
    assert len(rows(fill_field)) == 1  # the old row is gone
    assert redeem(fill_field, second) is not None


def test_a_changed_answer_is_a_new_digest_and_the_old_link_dies(fill_field: FillField) -> None:
    first = token_of(to_review(fill_field))
    ask(fill_field, "BACK")
    second = token_of(ask(fill_field, "another answer " + "z" * 60)[-1])
    assert redeem(fill_field, first) is None and redeem(fill_field, second) is not None


@pytest.mark.parametrize("ender", ["NO", "STOP"])
def test_a_dropped_or_stopped_fill_leaves_a_dead_link(fill_field: FillField, ender: str) -> None:
    token = token_of(to_review(fill_field))
    fill_field.text(ender)
    assert redeem(fill_field, token) is None


def test_a_binding_that_is_no_longer_opted_in_leaves_a_dead_link_even_if_the_fill_stands(
    fill_field: FillField,
) -> None:
    """STOP deletes the fill too; this is the link's own check, were a fill to outlive consent."""
    token = token_of(to_review(fill_field))
    with open_uow(fill_field.lab.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_channel_binding SET consent = 'opted_out' WHERE id = :b"),
            {"b": fill_field.binding("uma")},
        )
    assert fill_field.fill_row() is not None
    assert redeem(fill_field, token) is None


def test_an_idle_fill_leaves_a_dead_link(fill_field: FillField) -> None:
    token = token_of(to_review(fill_field))
    fill_field.lab.clock.set(fill_field.lab.clock.now + timedelta(minutes=31))
    assert redeem(fill_field, token) is None


def test_a_sent_form_leaves_a_dead_link(fill_field: FillField) -> None:
    line = to_review(fill_field)
    code = re.search(r"YES ([0-9]{4})", line)
    assert code is not None
    ask(fill_field, f"YES {code.group(1)}")
    assert fill_field.fill_row() is None
    assert redeem(fill_field, token_of(line)) is None


def test_a_link_for_another_form_or_project_is_refused_and_left_unused(
    fill_field: FillField,
) -> None:
    token = token_of(to_review(fill_field))
    assert redeem(fill_field, token, expect={"template_id": "someone-elses"}) is None
    assert redeem(fill_field, token, expect={"scope": "project:P999"}) is None
    assert redeem(fill_field, token) is not None


@pytest.mark.parametrize(
    "token", ["", "x", "0" * 19, "0" * 21, "G" * 20, "0" * 20, "' OR 1=1 --", "a" * 400]
)
def test_a_token_that_was_never_issued_reads_nothing(fill_field: FillField, token: str) -> None:
    to_review(fill_field)
    assert redeem(fill_field, token) is None


def test_the_purge_takes_used_and_timed_out_links(fill_field: FillField) -> None:
    token = token_of(to_review(fill_field))
    with open_uow(fill_field.lab.db) as uow:
        assert link.purge(uow.conn(), fill_field.lab.clock.now) == 0  # a live one stays
    redeem(fill_field, token)
    with open_uow(fill_field.lab.db) as uow:
        assert link.purge(uow.conn(), fill_field.lab.clock.now) == 1
    assert rows(fill_field) == []
