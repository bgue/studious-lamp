"""One writer per address, a crew phone, a rebind, the cool-off, the transition guards."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from channel_support import SMS_A, SMS_B, Clock
from tl_core.services.errors import InvalidStateError
from tl_mod_channel.handlers import texts
from tl_mod_channel.handlers.common import ALLOWED_FROM, Row, guard
from tl_testkit.channels.fake_sms import FakeSms

Run = Callable[..., Any]
Rows = Callable[..., list[Any]]
Bind = Callable[..., str]


def start(run: Run, who: str, address: str = SMS_A) -> Any:
    return run(
        who,
        "StartBinding",
        address_kind="phone_e164",
        address=address,
        adapter_instance="fake-sms",
    )


def state(sql: Rows, binding_id: str) -> str:
    return str(sql("SELECT state FROM cur_channel_binding WHERE id = :i", i=binding_id)[0].state)


def test_a_second_account_on_a_bound_address_is_notices_only(
    run: Run, sms: FakeSms, code_of: Callable[[Any], str], bind: Bind, sql: Rows
) -> None:
    first = bind("rgarcia", sms)
    second = start(run, "pnair")  # the same number: a crew phone
    done = run("pnair", "ConfirmBinding", code=code_of(sms))
    assert [e.event_type for e in done.events] == ["Binding.NoticesOnly", "Binding.OptedIn"]
    assert state(sql, first) == "active" and state(sql, second.stream_id) == "notices_only"


def test_at_most_one_active_binding_per_address_hash(
    run: Run, sms: FakeSms, code_of: Callable[[Any], str], bind: Bind, sql: Rows
) -> None:
    bind("rgarcia", sms)
    start(run, "pnair")
    run("pnair", "ConfirmBinding", code=code_of(sms))
    start(run, "lchen")
    run("lchen", "ConfirmBinding", code=code_of(sms))
    live = sql(
        "SELECT address_hash, COUNT(*) AS n FROM cur_channel_binding WHERE state = 'active' "
        "GROUP BY address_hash"
    )
    assert [r.n for r in live] == [1]
    assert len(sql("SELECT id FROM cur_channel_binding WHERE state = 'notices_only'")) == 2


def test_the_first_to_prove_a_shared_number_writes_and_the_other_does_not(
    run: Run, sms: FakeSms, code_of: Callable[[Any], str], sql: Rows
) -> None:
    a = start(run, "rgarcia")
    code_a = code_of(sms)
    b = start(run, "pnair")
    code_b = code_of(sms)
    run("pnair", "ConfirmBinding", code=code_b)
    run("rgarcia", "ConfirmBinding", code=code_a)
    assert state(sql, b.stream_id) == "active" and state(sql, a.stream_id) == "notices_only"


def test_an_account_may_not_bind_an_address_it_already_holds(
    run: Run, sms: FakeSms, bind: Bind
) -> None:
    bind("rgarcia", sms)
    with pytest.raises(InvalidStateError) as raised:
        start(run, "rgarcia")
    assert str(raised.value) == texts.MSG_BOUND


def test_a_rebind_needs_fresh_proof_and_ends_the_old_binding_only_then(
    run: Run, sms: FakeSms, code_of: Callable[[Any], str], bind: Bind, sql: Rows
) -> None:
    old = bind("rgarcia", sms, SMS_A)
    new = start(run, "rgarcia", SMS_B)
    assert state(sql, old) == "active" and state(sql, new.stream_id) == "pending"
    run("rgarcia", "ConfirmBinding", code="000000")  # no proof yet
    assert state(sql, old) == "active" and state(sql, new.stream_id) == "pending"
    done = run("rgarcia", "ConfirmBinding", code=code_of(sms))
    assert state(sql, old) == "ended" and state(sql, new.stream_id) == "active"
    kinds = [e.event_type for e in done.events]
    assert kinds.count("Binding.Ended") == 1 and "Binding.Activated" in kinds


def test_the_old_address_is_told_of_a_rebind_when_it_had_opted_in(
    run: Run, sms: FakeSms, code_of: Callable[[Any], str], bind: Bind
) -> None:
    bind("rgarcia", sms, SMS_A)
    start(run, "rgarcia", SMS_B)
    code = code_of(sms)
    sms.outbox.clear()
    run("rgarcia", "ConfirmBinding", code=code)
    told = [m.message for m in sms.outbox]
    assert [m.body for m in told] == [texts.BODY_CHANGED]
    assert told[0].to is not None and told[0].to.value == "+14165550101"


def test_an_opted_out_old_address_is_told_nothing(
    run: Run, sms: FakeSms, code_of: Callable[[Any], str], bind: Bind
) -> None:
    bind("rgarcia", sms, SMS_A)
    run("rgarcia", "OptOut")
    start(run, "rgarcia", SMS_B)
    code = code_of(sms)
    sms.outbox.clear()
    run("rgarcia", "ConfirmBinding", code=code)
    assert sms.outbox == []


def test_an_address_just_ended_cannot_be_bound_again_by_you_until_the_cooloff_is_over(
    run: Run, sms: FakeSms, clock: Clock, bind: Bind
) -> None:
    binding = bind("rgarcia", sms, SMS_A)
    run("rgarcia", "EndBinding", binding_id=binding)
    clock.advance(hours=23)
    with pytest.raises(InvalidStateError) as raised:
        start(run, "rgarcia", SMS_A)  # your own ended binding: the cool-off is yours alone
    assert str(raised.value) == texts.MSG_COOLOFF
    clock.advance(hours=2)
    assert start(run, "rgarcia", SMS_A).events


def test_the_cooloff_does_not_tell_that_someone_else_just_ended_a_number(
    run: Run, sms: FakeSms, clock: Clock, bind: Bind
) -> None:
    """F5: another account's ended binding answers like a number never bound (no oracle)."""
    binding = bind("rgarcia", sms, SMS_A)
    run("rgarcia", "EndBinding", binding_id=binding)
    clock.advance(hours=1)  # inside the window of rgarcia's own cool-off
    sms.outbox.clear()
    others = start(run, "pnair", SMS_A)  # ended by someone else: no refusal
    never = start(run, "lchen", SMS_B)  # a number nobody bound: the same answer
    assert others.events and never.events
    assert [e.event_type for e in others.events] == [e.event_type for e in never.events]
    assert len(sms.outbox) == 2  # a proof went to each


def test_a_dead_proof_replaced_starts_no_cooloff(run: Run, sms: FakeSms, clock: Clock) -> None:
    start(run, "rgarcia", SMS_A)
    clock.advance(minutes=11)
    start(run, "rgarcia", SMS_B)  # the first, dead, ends as replaced
    assert start(run, "pnair", SMS_A).events


def test_set_notices_only_is_for_an_active_binding_of_the_actor(
    run: Run, sms: FakeSms, bind: Bind, sql: Rows
) -> None:
    mine = bind("rgarcia", sms)
    done = run("rgarcia", "SetNoticesOnly", binding_id=mine)
    assert [e.event_type for e in done.events] == ["Binding.NoticesOnly"]
    assert state(sql, mine) == "notices_only"
    with pytest.raises(InvalidStateError):
        run("rgarcia", "SetNoticesOnly", binding_id=mine)  # already notices only


def test_an_admin_cannot_make_another_persons_binding_notices_only(
    run: Run, sms: FakeSms, bind: Bind, sql: Rows
) -> None:
    from tl_core.services.errors import RecordNotFoundError

    mine = bind("rgarcia", sms)
    with pytest.raises(RecordNotFoundError):
        run("ada", "SetNoticesOnly", binding_id=mine)
    assert state(sql, mine) == "active"


@pytest.mark.parametrize("event_type", sorted(ALLOWED_FROM))
def test_nothing_follows_ended(event_type: str) -> None:
    ended = Row(
        "b", "BND-1", "user:x", "fake-sms", "i", "phone_e164", "h", 1, "ended", "none", False
    )
    with pytest.raises(InvalidStateError) as raised:
        guard(ended, event_type)
    assert str(raised.value) == texts.MSG_STATE


def test_activated_follows_pending_only() -> None:
    def row(state: str) -> Row:
        return Row("b", None, "user:x", "fake-sms", "i", "phone_e164", "h", 1, state, "none", False)

    guard(row("pending"), "Binding.Activated")
    for state in ("active", "notices_only", "ended"):
        with pytest.raises(InvalidStateError):
            guard(row(state), "Binding.Activated")
    with pytest.raises(InvalidStateError):
        guard(row("pending"), "Binding.OptedIn")  # nothing to opt in to before the proof


def test_a_confirmed_binding_takes_no_second_confirmation(
    run: Run, sms: FakeSms, code_of: Callable[[Any], str], bind: Bind, sql: Rows
) -> None:
    bind("rgarcia", sms)
    again = run("rgarcia", "ConfirmBinding", code=code_of(sms))  # the code is spent
    assert again.events == []
    assert len(sql("SELECT seq FROM events WHERE event_type = 'Binding.Activated'")) == 1
