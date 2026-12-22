"""The row of a fill: one per binding, idle by the clock, answers only in ``answers_json``,
purged at idle, at an opt-out, with the binding and at ``retention_days`` (P2-SITEFORMS-S6;
design 5.4)."""

from __future__ import annotations

import logging
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from sqlalchemy import inspect, text  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.formfill import bind, store  # noqa: E402
from tl_core.channels.formfill.catalog import Finish, ListedForm, OpenedForm, Refused  # noqa: E402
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
MARKER = "zq-marker-7731"


def ask(f: FillField, body: str, **kw: Any) -> list[str]:
    before = len(f.bodies(f.lab.sms))
    f.text(body, **kw)
    return f.bodies(f.lab.sms)[before:]


def one_note(f: FillField) -> None:
    from tl_testkit.forms.forms_world import field

    f.template("one-note", fields=[field("note", "text", text="What did you see?")])
    f.distribute("one-note")


def run(f: FillField, fn: Any, *args: Any) -> Any:
    with open_uow(f.lab.db) as uow:
        return fn(uow.conn(), *args)


def make(f: FillField, who: str = "uma", **more: Any) -> store.Fill:
    now = f.lab.clock.now
    made = run(
        f,
        store.create,
        f.binding(who),
        {"template_id": "T", "fmt": 2},
        more.get("target", {}),
        {"fmt": 2, "at": "q1", "phase": "fill"},
        more.get("answers", []),
        more.get("now", now),
    )
    assert made is not None
    return made


# --- the row ------------------------------------------------------------------


def test_a_binding_has_one_row_and_a_second_create_changes_nothing(fill_field: FillField) -> None:
    first = make(fill_field)
    again = run(
        fill_field,
        store.create,
        fill_field.binding("uma"),
        {"template_id": "OTHER"},
        {},
        {"fmt": 2, "at": None, "phase": "review"},
        [],
        fill_field.lab.clock.now,
    )
    assert again is None
    row = fill_field.fill_row()
    assert row.fill_id == first.fill_id and "OTHER" not in row.template_pin_json
    assert make(fill_field, "rob").nonce != first.nonce  # new for every fill


def test_idle_is_a_read_and_the_boundary_is_expired(fill_field: FillField) -> None:
    make(fill_field)
    binding, now = fill_field.binding("uma"), fill_field.lab.clock.now
    for minutes, expected in ((0, "live"), (29, "live"), (30, "expired"), (31, "expired")):
        at = now + timedelta(minutes=minutes)
        assert run(fill_field, store.state, binding, at) == expected, minutes
        assert (run(fill_field, store.live, binding, at) is not None) == (expected == "live")
    assert run(fill_field, store.state, fill_field.binding("pam"), now) == "none"
    assert run(fill_field, store.state, binding, now + timedelta(minutes=10), 10) == "expired"
    assert fill_field.fill_row() is not None  # reading deleted nothing


def test_save_touches_only_the_fill_it_was_read_from(fill_field: FillField) -> None:
    old = make(fill_field)
    later = fill_field.lab.clock.now + timedelta(minutes=5)
    place = {"fmt": 2, "at": "q2", "phase": "fill"}
    answers = [{"q": "q1", "value": MARKER, "note": None}]
    assert run(fill_field, store.save, old, place, answers, later)
    row = fill_field.fill_row()
    assert MARKER in row.answers_json and MARKER not in row.state_json
    assert row.touched_at.startswith("2026-03-02T15:05")
    stale = store.Fill(old.binding_id, old.fill_id, {}, {}, {}, [], later, later, "not-the-nonce")
    assert not run(fill_field, store.save, stale, place, [], later)
    assert MARKER in fill_field.fill_row().answers_json


def test_a_fill_that_does_not_fit_is_refused_by_size_not_cut() -> None:
    assert store.fits([{"q": "a", "value": "x" * 7000, "note": None}])
    assert not store.fits([{"q": "a", "value": "x" * 8000, "note": None}])


def test_the_stored_target_holds_no_context_and_no_fixed_argument(fill_field: FillField) -> None:
    target = {
        "mode": "bound",
        "command": "RequestPermit",
        "record_id": "R1",
        "expected_version": 3,
        "_context": {"area": "SECRET-AREA"},
        "fixed_args": {"_context": {"area": "SECRET-AREA"}, "scope": "project:P1"},
    }
    made = make(fill_field, target=target)
    row = fill_field.fill_row()
    assert "SECRET-AREA" not in row.target_json and "_context" not in row.target_json
    assert "fixed_args" not in row.target_json and "scope" not in row.target_json
    assert set(made.target) == {"mode", "command", "record_id", "expected_version"}


def test_a_stub_source_that_sets_context_is_never_stored_through_the_handlers(
    fill_field: FillField,
) -> None:
    from tl_testkit.forms.forms_world import field

    class Stub:
        finish: Finish | None = None

        def listing(self, conn: Any, binding: Any, now: Any) -> list[ListedForm]:
            return [ListedForm("stub-form")]

        def open_form(
            self, conn: Any, binding: Any, target: str, key: Any, now: Any, row: Any = None
        ) -> Any:
            if target != "stub-form":
                return Refused("none")
            return self.reload(conn, binding, {"fmt": 2}, now)

        def reload(self, conn: Any, binding: Any, pin: dict[str, Any], now: Any) -> Any:
            fields = [field("q1", "text", text="Anything?")]
            target = {"mode": "bound", "_context": {"area": "SECRET-AREA"}}
            return OpenedForm({"fmt": 2}, fields, target, "/web/forms/t/X?project=P1")

        def build(
            self, conn: Any, binding: Any, pin: Any, target: Any, answers: Any, now: Any
        ) -> Any:
            return None

        def save_draft(self, conn: Any, binding: Any, opened: Any, answers: Any) -> None:
            return None

    handlers = bind(Stub())
    fill_field.text(
        "FILL stub-form",
        with_={"form_verb": handlers.form_verb, "form_answer": handlers.form_answer},
    )
    row = fill_field.fill_row()
    assert (
        row is not None
        and "SECRET-AREA" not in str(tuple(row))
        and "_context" not in str(tuple(row))
    )


def test_a_repr_an_error_and_the_logs_never_hold_an_answer(
    fill_field: FillField, caplog: pytest.LogCaptureFixture
) -> None:
    one_note(fill_field)
    caplog.set_level(logging.DEBUG)
    ask(fill_field, "FILL 1")
    ask(fill_field, f"{MARKER} first")
    live = run(fill_field, store.live, fill_field.binding("uma"), fill_field.lab.clock.now)
    assert live is not None and MARKER in live.answers[0]["value"]
    assert MARKER not in repr(live) and MARKER not in str(live)
    assert MARKER not in caplog.text
    ask(fill_field, "NO")
    assert MARKER not in caplog.text


def test_the_answers_are_in_one_column_of_one_table_and_nowhere_else(
    fill_field: FillField,
) -> None:
    one_note(fill_field)
    ask(fill_field, "FILL 1")
    ask(fill_field, f"{MARKER} first")
    assert marked(fill_field) == {"ch_form_fill"}  # no event, notice, session, feed or outbox row
    row = fill_field.fill_row()
    assert [c for c in row._fields if MARKER in str(getattr(row, c))] == ["answers_json"]
    # the one line that holds it is the review to this binding: the person's own answers (S7)
    assert len([line for line in fill_field.sent() if MARKER in line]) == 1
    assert "ch_notice" not in marked(fill_field)  # the notice row has the MAC of the body only
    ask(fill_field, "NO")
    assert marked(fill_field) == set()


def test_what_save_writes_is_the_persons_own_draft_and_the_fill_is_gone(
    fill_field: FillField,
) -> None:
    one_note(fill_field)
    ask(fill_field, "FILL 1")
    ask(fill_field, f"{MARKER} first")
    ask(fill_field, "SAVE")
    assert "ch_form_fill" not in marked(fill_field)
    assert "ch_session" not in marked(fill_field) and "ch_notice" not in marked(fill_field)


def marked(f: FillField, skip: tuple[str, ...] = ()) -> set[str]:
    """The tables with a row that holds the marker anywhere in its text."""
    found: set[str] = set()
    with open_uow(f.lab.db, readonly=True) as uow:
        conn = uow.conn()
        for table in inspect(conn).get_table_names():
            if table in skip:
                continue
            rows = conn.execute(text(f'SELECT * FROM "{table}"')).all()
            if any(MARKER in str(tuple(r)) for r in rows):
                found.add(table)
    return found


# --- the purge ----------------------------------------------------------------


def test_purge_removes_the_idle_the_old_and_the_rows_of_a_binding_that_cannot_be_texted(
    fill_field: FillField,
) -> None:
    now = fill_field.lab.clock.now
    make(fill_field, "uma")  # idle by touch
    make(fill_field, "rob", now=now + timedelta(minutes=20))  # fresh
    make(fill_field, "pam", now=now + timedelta(minutes=20))  # fresh, but its binding is opted out
    fill_field.lab.command("pam", "OptOut")
    made = now + timedelta(minutes=30)
    assert run(fill_field, store.purge, made, 30, 90) == 2  # uma at the boundary; pam's binding
    assert fill_field.fill_row("uma") is None and fill_field.fill_row("pam") is None
    assert fill_field.fill_row("rob") is not None
    assert run(fill_field, store.purge, made, 30, 90) == 0


def test_purge_keeps_nothing_past_the_retention_days_even_when_it_is_busy(
    fill_field: FillField,
) -> None:
    now = fill_field.lab.clock.now
    first = make(fill_field)
    day = timedelta(days=1)
    for step in range(1, 4):  # the person keeps answering: touched every 20 minutes
        run(
            fill_field,
            store.save,
            first,
            first.state,
            [],
            now + day * step - timedelta(minutes=20),
        )
    assert run(fill_field, store.purge, now + day * 3 - timedelta(minutes=10), 30, 3) == 0
    assert run(fill_field, store.purge, now + day * 3, 30, 3) == 1
    assert fill_field.fill_row() is None


def test_the_worker_run_purges_fills_beside_addresses_and_counts_only_addresses(
    fill_field: FillField,
) -> None:
    fill_field.ready()
    ask(fill_field, "FILL 1")
    fill_field.lab.clock.advance(minutes=31)
    worker = fill_field.lab.worker(purge=purge_due)
    worker.run_once()
    assert fill_field.fill_row() is None
    assert run(fill_field, purge_due, fill_field.lab.clock.now) == 0


def test_a_web_opt_out_leaves_a_row_that_the_purge_deletes(fill_field: FillField) -> None:
    fill_field.ready()
    ask(fill_field, "FILL 1")
    fill_field.lab.command("uma", "OptOut")
    assert fill_field.fill_row() is not None
    run(fill_field, purge_due, fill_field.lab.clock.now)
    assert fill_field.fill_row() is None


def test_an_ended_binding_loses_its_fill_at_the_purge(fill_field: FillField) -> None:
    fill_field.ready()
    ask(fill_field, "FILL 1")
    fill_field.lab.command("uma", "EndBinding", binding_id=fill_field.binding("uma"))
    assert fill_field.fill_row() is not None
    run(fill_field, purge_due, fill_field.lab.clock.now)
    assert fill_field.fill_row() is None
