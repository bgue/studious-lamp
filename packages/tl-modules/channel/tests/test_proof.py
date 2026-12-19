"""The proof of an address (P2-FIELD S2b): the code, its limits, the caps, the compare."""

from __future__ import annotations

import hmac
from collections.abc import Callable
from typing import Any

import pytest
from channel_support import SMS_A, SMS_B, Clock
from tl_core.auth.errors import ForbiddenError
from tl_core.services.errors import InvalidStateError
from tl_mod_channel.handlers import texts
from tl_testkit.channels.fake_sms import FakeSms

Run = Callable[..., Any]
Rows = Callable[..., list[Any]]


def start(run: Run, who: str = "rgarcia", address: str = SMS_A) -> Any:
    return run(
        who,
        "StartBinding",
        address_kind="phone_e164",
        address=address,
        adapter_instance="fake-sms",
    )


def test_a_start_sends_one_code_and_makes_a_pending_binding(
    run: Run, sms: FakeSms, sql: Rows
) -> None:
    made = start(run)
    assert len(sms.outbox) == 1
    sent = sms.outbox[0].message
    assert sent.to is not None and sent.to.value == "+14165550101"
    assert [e.event_type for e in made.events] == [
        "Record.Created",
        "Binding.Created",
        "Channel.MessageSent",
    ]
    (row,) = sql("SELECT state, consent FROM cur_channel_binding")
    assert (row.state, row.consent) == ("pending", "none")
    assert made.key == "BND-0001"


def test_the_right_code_activates_and_records_the_consent(
    run: Run, sms: FakeSms, code_of: Callable[[Any], str], sql: Rows
) -> None:
    started = start(run)
    done = run("rgarcia", "ConfirmBinding", code=code_of(sms))
    assert [e.event_type for e in done.events] == ["Binding.Activated", "Binding.OptedIn"]
    (row,) = sql("SELECT state, consent, consent_version FROM cur_channel_binding")
    assert (row.state, row.consent, row.consent_version) == ("active", "opted_in", "v1")
    assert sql("SELECT * FROM ch_proof") == []  # the code is gone with its proof
    (address,) = sql(
        "SELECT purge_after FROM ch_address WHERE binding_id = :b", b=started.stream_id
    )
    assert address.purge_after.startswith("9999")


def test_the_code_is_stored_only_as_a_keyed_hash(
    run: Run, sms: FakeSms, code_of: Callable[[Any], str], sql: Rows
) -> None:
    start(run)
    code = code_of(sms)
    (proof,) = sql("SELECT code_hash, attempts FROM ch_proof")
    assert code not in proof.code_hash and len(proof.code_hash) == 64 and proof.attempts == 0
    events = sql("SELECT payload FROM events")
    assert all(code not in str(e.payload) for e in events)


def test_three_wrong_codes_void_the_proof(
    run: Run, sms: FakeSms, code_of: Callable[[Any], str], sql: Rows
) -> None:
    start(run)
    right = code_of(sms)
    for _ in range(3):
        assert run("rgarcia", "ConfirmBinding", code="000000").events == []
    assert sql("SELECT * FROM ch_proof") == []
    assert run("rgarcia", "ConfirmBinding", code=right).events == []  # the right one is too late
    assert sql("SELECT state FROM cur_channel_binding")[0].state == "pending"


def test_two_wrong_codes_leave_the_proof_live(
    run: Run, sms: FakeSms, code_of: Callable[[Any], str], sql: Rows
) -> None:
    start(run)
    for _ in range(2):
        run("rgarcia", "ConfirmBinding", code="000000")
    assert sql("SELECT attempts FROM ch_proof")[0].attempts == 2
    assert run("rgarcia", "ConfirmBinding", code=code_of(sms)).events != []


def test_an_expired_code_does_not_work(
    run: Run, sms: FakeSms, clock: Clock, code_of: Callable[[Any], str], sql: Rows
) -> None:
    start(run)
    clock.advance(minutes=10, seconds=1)
    assert run("rgarcia", "ConfirmBinding", code=code_of(sms)).events == []
    assert sql("SELECT state FROM cur_channel_binding")[0].state == "pending"


def test_a_code_works_until_its_last_minute(
    run: Run, sms: FakeSms, clock: Clock, code_of: Callable[[Any], str]
) -> None:
    start(run)
    clock.advance(minutes=9, seconds=59)
    assert run("rgarcia", "ConfirmBinding", code=code_of(sms)).events != []


def test_a_wrong_code_a_missing_proof_and_an_unknown_person_read_the_same(
    run: Run, sms: FakeSms
) -> None:
    start(run)
    wrong = run("rgarcia", "ConfirmBinding", code="000000")
    nothing = run("pnair", "ConfirmBinding", code="000000")  # no binding at all
    assert wrong.events == nothing.events == []
    # one shape for every cause: the result names no binding, so it tells a stranger nothing
    assert (wrong.stream_id, wrong.key, wrong.version) == (nothing.stream_id, nothing.key, 0)
    assert wrong.stream_id == ""


def test_one_live_code_per_account(run: Run, sms: FakeSms) -> None:
    start(run)
    with pytest.raises(InvalidStateError) as raised:
        start(run, address=SMS_B)
    assert str(raised.value) == texts.MSG_LIVE
    assert len(sms.outbox) == 1


def test_a_second_ask_for_the_same_address_is_a_resend_with_a_new_code(
    run: Run, sms: FakeSms, code_of: Callable[[Any], str], sql: Rows
) -> None:
    first = start(run)
    old = code_of(sms)
    again = start(run)
    assert (
        again.stream_id == first.stream_id and len(sql("SELECT id FROM cur_channel_binding")) == 1
    )
    assert [e.event_type for e in again.events] == ["Channel.MessageSent"]
    assert code_of(sms) != old
    assert run("rgarcia", "ConfirmBinding", code=old).events == []
    assert run("rgarcia", "ConfirmBinding", code=code_of(sms)).events != []


def test_a_dead_proof_gives_way_to_another_address(
    run: Run, sms: FakeSms, clock: Clock, code_of: Callable[[Any], str], sql: Rows
) -> None:
    start(run)
    clock.advance(minutes=11)
    other = start(run, address=SMS_B)
    states = {r.id: r.state for r in sql("SELECT id, state FROM cur_channel_binding")}
    assert states.pop(other.stream_id) == "pending" and list(states.values()) == ["ended"]
    assert run("rgarcia", "ConfirmBinding", code=code_of(sms)).events != []


def test_at_most_three_sends_an_hour_to_one_address(run: Run, sms: FakeSms, clock: Clock) -> None:
    for _ in range(3):
        start(run)
    with pytest.raises(InvalidStateError) as raised:
        start(run)
    assert str(raised.value) == texts.MSG_CAP and len(sms.outbox) == 3
    clock.advance(minutes=61)
    start(run)
    assert len(sms.outbox) == 4


def test_the_hourly_cap_is_per_address_hash_not_per_binding_or_account(
    run: Run, sms: FakeSms, sql: Rows
) -> None:
    start(run, "rgarcia")
    start(run, "rgarcia")
    start(run, "rgarcia")
    # a second account asking for the same number is a second binding: the address is spent
    with pytest.raises(InvalidStateError) as raised:
        start(run, "pnair")
    assert str(raised.value) == texts.MSG_CAP
    assert len(sql("SELECT id FROM cur_channel_binding")) == 1 and len(sms.outbox) == 3


def test_the_hourly_cap_also_counts_per_account(run: Run, sms: FakeSms, clock: Clock) -> None:
    start(run, address=SMS_A)
    clock.advance(minutes=11)  # the first proof is dead, the next address may be started
    start(run, address=SMS_B)
    clock.advance(minutes=11)
    start(run, address="+1 604 555 0103")
    clock.advance(minutes=11)
    with pytest.raises(InvalidStateError):
        start(run, address="+1 902 555 0104")  # a fourth address in the hour, by one account
    assert len(sms.outbox) == 3


def test_a_cap_counts_only_the_last_hour_of_sends(run: Run, sms: FakeSms, clock: Clock) -> None:
    start(run)
    start(run)
    clock.advance(minutes=30)
    start(run)
    clock.advance(minutes=31)  # the first two are now outside the hour; one send is inside
    start(run)
    start(run)
    assert len(sms.outbox) == 5


def test_the_code_is_compared_in_constant_time(
    run: Run, sms: FakeSms, monkeypatch: pytest.MonkeyPatch
) -> None:
    start(run)
    seen: list[tuple[bytes, bytes]] = []
    real = hmac.compare_digest

    def spy(a: Any, b: Any) -> bool:
        seen.append((a, b))
        return real(a, b)

    monkeypatch.setattr(hmac, "compare_digest", spy)
    run("rgarcia", "ConfirmBinding", code="000000")
    assert len(seen) == 1 and len(seen[0][0]) == len(seen[0][1]) == 64


def test_a_failed_send_writes_nothing(run: Run, sms: FakeSms, sql: Rows) -> None:
    sms.fail_next("provider_down")
    with pytest.raises(Exception) as raised:
        start(run)
    assert str(raised.value) == texts.MSG_SEND and "4165550101" not in str(raised.value)
    assert sql("SELECT id FROM cur_channel_binding") == [] and sql("SELECT * FROM ch_address") == []


def test_an_agent_cannot_confirm(run: Run) -> None:
    with pytest.raises(ForbiddenError):
        run("scout", "ConfirmBinding", access=False, code="123456")
