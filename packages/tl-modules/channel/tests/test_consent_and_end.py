"""Opt-out, opt-in, notices only and ending a binding (ADR-0036 d4, d6, d14; D12; F9)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError
from tl_adapters.db import DbTarget, open_uow, rebuild_projections
from tl_core.services.errors import InvalidStateError, RecordNotFoundError
from tl_mod_channel import optout
from tl_mod_channel.handlers import texts
from tl_mod_channel.handlers.common import Acts
from tl_testkit.channels.fake_sms import FakeSms

Run = Callable[..., Any]
Rows = Callable[..., list[Any]]
Bind = Callable[..., str]


def consent(sql: Rows, binding_id: str) -> tuple[str, str | None]:
    row = sql(
        "SELECT consent, opt_out_reason FROM cur_channel_binding WHERE id = :i", i=binding_id
    )[0]
    return str(row.consent), row.opt_out_reason


def count(sql: Rows, event_type: str) -> int:
    return len(sql("SELECT seq FROM events WHERE event_type = :t", t=event_type))


def test_an_opt_out_writes_one_event_and_a_second_none(
    run: Run, sms: FakeSms, bind: Bind, sql: Rows
) -> None:
    mine = bind("rgarcia", sms)
    first = run("rgarcia", "OptOut")
    assert [e.event_type for e in first.events] == ["Binding.OptedOut"]
    assert first.events[0].payload["reason"] == "web"
    assert run("rgarcia", "OptOut").events == []
    assert count(sql, "Binding.OptedOut") == 1
    assert consent(sql, mine) == ("opted_out", "web")
    (state,) = sql("SELECT state FROM cur_channel_binding WHERE id = :i", i=mine)
    assert state.state == "active"  # silent, not ended


def test_opt_in_reverses_an_opt_out_and_only_that(
    run: Run, sms: FakeSms, bind: Bind, sql: Rows
) -> None:
    mine = bind("rgarcia", sms)
    assert run("rgarcia", "OptIn").events == []  # already opted in
    run("rgarcia", "OptOut")
    done = run("rgarcia", "OptIn")
    assert [e.event_type for e in done.events] == ["Binding.OptedIn"]
    assert done.events[0].payload["consent_version"] == "v1"
    assert consent(sql, mine) == ("opted_in", None)


def test_an_opted_out_binding_stays_opted_out_across_a_restart(
    run: Run, sms: FakeSms, bind: Bind, sql: Rows, db: DbTarget
) -> None:
    mine = bind("rgarcia", sms)
    run("rgarcia", "OptOut")
    rebuild_projections(db)  # the projection is rebuilt from the ledger
    assert consent(sql, mine) == ("opted_out", "web")
    assert run("rgarcia", "OptOut").events == []


def test_apply_opt_out_is_idempotent(db: DbTarget, sms: FakeSms, bind: Bind, sql: Rows) -> None:
    mine = bind("rgarcia", sms)
    acts = Acts(actor="svc:channel", source="test")
    with open_uow(db) as uow:
        first = optout.apply_opt_out(uow, mine, "word", acts)
    with open_uow(db) as uow:
        again = optout.apply_opt_out(uow, mine, "press", acts)
    assert first.changed and len(first.events) == 1
    assert not again.changed and again.events == () and again.consent == "opted_out"
    assert count(sql, "Binding.OptedOut") == 1 and consent(sql, mine)[1] == "word"


@pytest.mark.parametrize("reason", ["word", "press", "blocked", "web"])
def test_each_reason_is_written_as_given(
    run: Run, db: DbTarget, sms: FakeSms, bind: Bind, sql: Rows, reason: str
) -> None:
    mine = bind("rgarcia", sms)
    with open_uow(db) as uow:
        done = optout.apply_opt_out(uow, mine, reason, Acts(actor="svc:channel", source="test"))
    assert done.changed and consent(sql, mine) == ("opted_out", reason)


def test_an_unknown_reason_and_an_unknown_binding_are_refused(
    db: DbTarget, run: Run, sms: FakeSms, bind: Bind
) -> None:
    mine = bind("rgarcia", sms)
    acts = Acts(actor="svc:channel", source="test")
    with open_uow(db) as uow, pytest.raises(ValueError):
        optout.apply_opt_out(uow, mine, "because", acts)
    with open_uow(db) as uow, pytest.raises(RecordNotFoundError):
        optout.apply_opt_out(uow, "01ARZ3NDEKTSV4RRFFQ69G5FAV", "word", acts)


def test_a_person_can_only_claim_the_web_reason(run: Run) -> None:
    for reason in ("word", "press", "blocked"):
        with pytest.raises(ValidationError):
            run("rgarcia", "OptOut", reason=reason)


def test_an_opt_out_names_no_one_elses_binding(
    run: Run, sms: FakeSms, bind: Bind, sql: Rows
) -> None:
    mine = bind("rgarcia", sms)
    with pytest.raises(RecordNotFoundError):
        run("pnair", "OptOut", binding_id=mine)
    with pytest.raises(RecordNotFoundError):
        run("ada", "OptOut", binding_id=mine)
    assert consent(sql, mine)[0] == "opted_in"


def test_an_ended_binding_takes_no_opt_in_or_opt_out_and_writes_nothing(
    run: Run, sms: FakeSms, bind: Bind, sql: Rows
) -> None:
    mine = bind("rgarcia", sms)
    run("rgarcia", "EndBinding", binding_id=mine)
    before = len(sql("SELECT seq FROM events"))
    for name in ("OptOut", "OptIn"):
        with pytest.raises(InvalidStateError) as raised:
            run("rgarcia", name, binding_id=mine)
        assert str(raised.value) == texts.MSG_STATE
    assert len(sql("SELECT seq FROM events")) == before


def test_a_worker_ends_their_own_binding_with_the_bind_word_only(
    run: Run, sms: FakeSms, bind: Bind, sql: Rows
) -> None:
    mine = bind("rgarcia", sms)
    done = run("rgarcia", "EndBinding", binding_id=mine)  # the access word is checked by `run`
    ended = [e for e in done.events if e.event_type == "Binding.Ended"]
    assert [e.payload["reason"] for e in ended] == ["self"]
    assert sql("SELECT state FROM cur_channel_binding WHERE id = :i", i=mine)[0].state == "ended"


def test_a_worker_is_refused_on_a_colleagues_binding_as_for_one_that_is_not_there(
    run: Run, sms: FakeSms, bind: Bind, sql: Rows
) -> None:
    theirs = bind("pnair", sms)
    with pytest.raises(RecordNotFoundError) as colleague:
        run("rgarcia", "EndBinding", binding_id=theirs)
    with pytest.raises(RecordNotFoundError) as missing:
        run("rgarcia", "EndBinding", binding_id="01ARZ3NDEKTSV4RRFFQ69G5FAV")
    assert str(colleague.value) == str(missing.value) == texts.MSG_UNKNOWN
    assert sql("SELECT state FROM cur_channel_binding WHERE id = :i", i=theirs)[0].state == "active"


def test_an_admin_ends_either(run: Run, sms: FakeSms, bind: Bind, sql: Rows) -> None:
    theirs = bind("pnair", sms)
    done = run("ada", "EndBinding", binding_id=theirs)
    assert [e.payload["reason"] for e in done.events if e.event_type == "Binding.Ended"] == [
        "admin"
    ]
    mine = bind("ada", sms, "+1 902 555 0112")
    run("ada", "EndBinding", binding_id=mine)
    states = sql("SELECT state FROM cur_channel_binding")
    assert [r.state for r in states] == ["ended", "ended"]


def test_the_end_word_is_the_controller_word_and_the_own_word_is_the_user_word() -> None:
    from tl_core.auth.access_words import table_word
    from tl_mod_channel.names import BIND, END

    assert table_word(BIND) == "user" and table_word(END) == "controller"


def test_a_binding_ends_once(run: Run, sms: FakeSms, bind: Bind, sql: Rows) -> None:
    mine = bind("rgarcia", sms)
    run("rgarcia", "EndBinding", binding_id=mine)
    with pytest.raises(InvalidStateError):
        run("rgarcia", "EndBinding", binding_id=mine)
    assert count(sql, "Binding.Ended") == 1


def test_an_end_is_told_to_an_address_that_opted_in_and_to_none_that_did_not(
    run: Run, sms: FakeSms, bind: Bind
) -> None:
    mine = bind("rgarcia", sms)
    sms.outbox.clear()
    run("ada", "EndBinding", binding_id=mine)
    assert [m.message.body for m in sms.outbox] == [texts.BODY_CHANGED]
    other = bind("pnair", sms, "+1 902 555 0111")
    run("pnair", "OptOut")
    sms.outbox.clear()
    run("pnair", "EndBinding", binding_id=other)
    assert sms.outbox == []


def test_ending_sets_the_purge_day_of_the_address_and_the_purge_removes_it(
    run: Run, db: DbTarget, clock: Any, sms: FakeSms, bind: Bind, sql: Rows
) -> None:
    from tl_mod_channel.handlers.purge import purge_due

    mine = bind("rgarcia", sms)
    run("rgarcia", "EndBinding", binding_id=mine)
    (row,) = sql("SELECT purge_after FROM ch_address WHERE binding_id = :b", b=mine)
    assert row.purge_after.startswith("2026-04-01")  # the 30 days of channel.retention_days
    with open_uow(db) as uow:
        assert purge_due(uow.conn(), clock()) == 0
    clock.advance(days=31)
    with open_uow(db) as uow:
        assert purge_due(uow.conn(), clock()) == 1
    assert sql("SELECT * FROM ch_address") == []
    assert sql("SELECT state FROM cur_channel_binding")[0].state == "ended"  # the binding stays
