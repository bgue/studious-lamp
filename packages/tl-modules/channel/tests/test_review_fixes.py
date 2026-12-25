"""Review fixes of the binding commands: no key on a start or a confirm, a STOP before the proof,
one writer per address under concurrency, the cap window, a late STOP, one key row."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

import pytest
from channel_support import SMS_A, Clock
from pydantic import ValidationError
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_core.services import idempotency
from tl_core.services.commands import CommandResult
from tl_core.services.errors import InvalidStateError
from tl_mod_channel import optout
from tl_mod_channel.commands import NO_KEY, ConfirmBinding, OptOut, StartBinding
from tl_mod_channel.handlers import texts
from tl_mod_channel.handlers.common import Acts, append, event
from tl_mod_channel.handlers.hashing import Hasher
from tl_mod_channel.names import MESSAGE_SENT
from tl_testkit.channels.fake_sms import FakeSms

Run = Callable[..., Any]
Rows = Callable[..., list[Any]]
Bind = Callable[..., str]
BASE: dict[str, Any] = {"actor": "user:rgarcia", "source": "test", "scope": "company"}


def start(run: Run, who: str = "rgarcia", address: str = SMS_A) -> Any:
    return run(
        who,
        "StartBinding",
        address_kind="phone_e164",
        address=address,
        adapter_instance="fake-sms",
    )


# --- F1: a repeat of a start or a confirm must run again, so neither takes a key ----------------


@pytest.mark.parametrize(
    "model, fields",
    [
        (StartBinding, {"address_kind": "phone_e164", "address": SMS_A, "adapter_instance": "x-y"}),
        (ConfirmBinding, {"code": "123456"}),
    ],
)
def test_a_start_and_a_confirm_refuse_an_idempotency_key(
    model: Any, fields: dict[str, Any]
) -> None:
    assert model(**BASE, **fields).idempotency_key is None
    with pytest.raises(ValidationError) as raised:
        model(**BASE, **fields, idempotency_key="a-key")
    text = str(raised.value)
    assert NO_KEY in text and "a-key" not in text and SMS_A not in text


def test_the_other_commands_still_take_a_key() -> None:
    assert OptOut(**BASE, idempotency_key="a-key").idempotency_key == "a-key"


# --- F3: a STOP before the proof is not undone by it --------------------------------------------


def test_a_stop_before_the_proof_leaves_the_consent_opted_out(
    run: Run, db: DbTarget, sms: FakeSms, code_of: Callable[[Any], str], sql: Rows
) -> None:
    started = start(run)
    with open_uow(db) as uow:
        optout.apply_opt_out(uow, started.stream_id, "word", Acts(actor="svc:channel", source="t"))
    done = run("rgarcia", "ConfirmBinding", code=code_of(sms))
    assert [e.event_type for e in done.events] == ["Binding.Activated"]
    row = sql("SELECT state, consent FROM cur_channel_binding")[0]
    assert (row.state, row.consent) == ("active", "opted_out")


def test_a_stop_before_the_proof_of_a_shared_number_writes_no_opt_in(
    run: Run, db: DbTarget, sms: FakeSms, code_of: Callable[[Any], str], bind: Bind
) -> None:
    bind("rgarcia", sms)
    second = start(run, "pnair")
    with open_uow(db) as uow:
        optout.apply_opt_out(uow, second.stream_id, "press", Acts(actor="svc:channel", source="t"))
    done = run("pnair", "ConfirmBinding", code=code_of(sms))
    assert [e.event_type for e in done.events] == ["Binding.NoticesOnly"]


# --- F4: the ledger serialises writers, so one address has one active binding -------------------


def test_two_accounts_proving_one_address_at_once_make_one_active_binding(
    run: Run, sms: FakeSms, code_of: Callable[[Any], str], sql: Rows
) -> None:
    start(run, "rgarcia")
    code_a = code_of(sms)
    start(run, "pnair")
    code_b = code_of(sms)
    gate = threading.Barrier(2)
    failures: list[BaseException] = []

    def confirm(who: str, code: str) -> None:
        try:
            gate.wait(timeout=10)
            run(who, "ConfirmBinding", code=code)
        except BaseException as exc:  # noqa: BLE001 - reported below
            failures.append(exc)

    threads = [
        threading.Thread(target=confirm, args=("rgarcia", code_a)),
        threading.Thread(target=confirm, args=("pnair", code_b)),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert failures == []
    states = sorted(str(r.state) for r in sql("SELECT state FROM cur_channel_binding"))
    assert states == ["active", "notices_only"]


# --- F5: the cap counts proof sends, whatever else the account's bindings sent since ------------


def test_the_cap_holds_after_many_unrelated_sends(
    run: Run, db: DbTarget, sms: FakeSms, clock: Clock
) -> None:
    started = start(run)
    start(run)
    start(run)
    noise = [
        event(
            MESSAGE_SENT,
            clock(),
            message_id=f"M{n:04d}",
            binding_id=started.stream_id,
            adapter="fake-sms",
            direction="outbound",
            template_id=texts.TEMPLATE_CHANGED,
            channel_kind="sms",
            relay=False,
            body_mac="0" * 64,
            status="sent",
        )
        for n in range(230)
    ]
    with open_uow(db) as uow:
        append(uow, Acts(actor="svc:channel", source="t"), started.stream_id, noise)
    with pytest.raises(InvalidStateError) as raised:
        start(run)
    assert str(raised.value) == texts.MSG_CAP and len(sms.outbox) == 3


# --- F9: a STOP that arrives after the end is not an error --------------------------------------


def test_apply_opt_out_on_an_ended_binding_changes_nothing(
    run: Run, db: DbTarget, sms: FakeSms, bind: Bind, sql: Rows
) -> None:
    mine = bind("rgarcia", sms)
    run("rgarcia", "EndBinding", binding_id=mine)
    before = len(sql("SELECT seq FROM events"))
    with open_uow(db) as uow:
        done = optout.apply_opt_out(uow, mine, "word", Acts(actor="svc:channel", source="t"))
    assert not done.changed and done.events == () and done.state == "ended"
    assert len(sql("SELECT seq FROM events")) == before


# --- F2: the first use of the server key makes one key, and later uses find it ------------------


def test_the_server_key_is_made_once(db: DbTarget, clock: Clock, sql: Rows) -> None:
    keys = []
    for _ in range(3):
        with open_uow(db) as uow:
            keys.append(Hasher(uow.conn(), 1, clock()).address("phone_e164", "i", "+14165550101"))
    assert len(set(keys)) == 1
    assert len(sql("SELECT 1 FROM int_secret WHERE owner_kind = 'action'")) == 1


# --- a key lost in a restore is never issued again over bindings that were hashed under it ------


def test_a_missing_key_is_not_reissued_over_existing_hashes(
    run: Run, db: DbTarget, sms: FakeSms, bind: Bind, sql: Rows
) -> None:
    bind("rgarcia", sms)
    with open_uow(db) as uow:  # a restore that lost the secret store
        uow.conn().execute(text("DELETE FROM int_secret WHERE owner_kind = 'action'"))
    with pytest.raises(InvalidStateError) as raised:
        start(run, "pnair", address="+1 604 555 0103")
    assert str(raised.value) == texts.MSG_KEY_LOST
    assert sql("SELECT 1 FROM int_secret WHERE owner_kind = 'action'") == []  # nothing issued
    assert len(sms.outbox) == 1


def test_a_clean_ledger_issues_the_key_on_first_use(run: Run, sms: FakeSms, sql: Rows) -> None:
    assert sql("SELECT 1 FROM int_secret WHERE owner_kind = 'action'") == []
    start(run)
    assert len(sql("SELECT 1 FROM int_secret WHERE owner_kind = 'action'")) == 1


# --- the eventless result of a failed confirm passes the command door --------------------------


def test_the_result_of_a_failed_confirm_is_a_valid_command_result(run: Run, db: DbTarget) -> None:
    start(run)
    failed = run("rgarcia", "ConfirmBinding", code="000000")
    again = CommandResult.model_validate(failed.model_dump(mode="json"))
    assert (again.stream_id, again.key, again.version, again.events) == ("", None, 0, [])
    assert idempotency.result_ids_of(failed) == [""]
    with open_uow(db) as uow:  # no key is allowed, so nothing is recorded for it
        idempotency.record(uow.conn(), "user:rgarcia", None, idempotency.result_ids_of(failed))
