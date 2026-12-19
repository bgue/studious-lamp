"""The address stays out of the ledger; the hashes (P2-FIELD Sec-9, Sec-12; ADR-0036 d3)."""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Callable
from typing import Any

import pytest
from channel_support import CHAT_A, NOW, SMS_A, SMS_B
from tl_adapters.db import DbTarget, open_uow
from tl_core.integration.secrets import issue_secret
from tl_mod_channel.handlers import texts
from tl_mod_channel.handlers.common import parse_payload, use_services
from tl_mod_channel.handlers.hashing import (
    LABEL_ADDRESS,
    LABEL_BODY,
    LABEL_CODE,
    Hasher,
    _server_key,  # pyright: ignore[reportPrivateUsage]
)
from tl_testkit.channels.fake_chat import FakeChat
from tl_testkit.channels.fake_sms import FakeSms

Run = Callable[..., Any]
Rows = Callable[..., list[Any]]
Bind = Callable[..., str]


def test_no_event_holds_the_address_the_code_or_a_body(
    run: Run, sms: FakeSms, chat: FakeChat, code_of: Callable[[Any], str], bind: Bind, sql: Rows
) -> None:
    bind("rgarcia", sms, SMS_A)
    code_sms = code_of(sms)
    bind("pnair", chat, CHAT_A)
    code_chat = code_of(chat)
    run("rgarcia", "OptOut")
    ledger = " ".join(str(r.payload) for r in sql("SELECT payload FROM events"))
    # a code is six digits and could sit by chance inside a hash or an id, so the sent bodies
    # carry it and the ledger is scanned for the whole number, the chat id and the bodies
    for secret in ("+14165550101", "4165550101", "416 555 0101", CHAT_A, "Throughline"):
        assert secret not in ledger, secret
    assert code_sms and code_chat
    for body in (m.message.body for m in sms.outbox + chat.outbox):
        assert body not in ledger


def test_the_address_is_in_ch_address_and_the_binding_holds_only_the_hash(
    run: Run, sms: FakeSms, bind: Bind, sql: Rows
) -> None:
    mine = bind("rgarcia", sms, SMS_A)
    (address,) = sql("SELECT address, address_kind FROM ch_address WHERE binding_id = :b", b=mine)
    assert address.address == "+14165550101" and address.address_kind == "phone_e164"
    (row,) = sql("SELECT * FROM cur_channel_binding WHERE id = :i", i=mine)
    assert "+14165550101" not in str(tuple(row)) and len(row.address_hash) == 64
    created = sql("SELECT payload FROM events WHERE event_type = 'Binding.Created'")[0].payload
    assert row.address_hash in str(created)


def test_a_proof_send_is_one_event_with_a_mac_of_the_body_not_the_body(
    run: Run, sms: FakeSms, sql: Rows
) -> None:
    run(
        "rgarcia",
        "StartBinding",
        address_kind="phone_e164",
        address=SMS_A,
        adapter_instance="fake-sms",
    )
    (sent,) = sql("SELECT payload FROM events WHERE event_type = 'Channel.MessageSent'")
    payload = str(sent.payload)
    assert "binding.proof" in payload and "body_mac" in payload
    assert sms.outbox[0].message.body not in payload and "notice_class" not in payload


def test_the_hash_is_the_hmac_of_kind_instance_and_address_under_the_derived_key(
    db: DbTarget, run: Run, sms: FakeSms, bind: Bind, sql: Rows
) -> None:
    mine = bind("rgarcia", sms, SMS_A)
    (row,) = sql(
        "SELECT address_hash, adapter_instance FROM cur_channel_binding WHERE id = :i", i=mine
    )
    with open_uow(db) as uow:
        key = _server_key(uow.conn(), 1, NOW)
    derived = hmac.new(key, LABEL_ADDRESS, hashlib.sha256).digest()
    message = f"phone_e164:{row.adapter_instance}:+14165550101".encode()
    assert row.address_hash == hmac.new(derived, message, hashlib.sha256).hexdigest()


def test_the_hashes_of_the_purposes_and_of_the_inputs_differ(db: DbTarget) -> None:
    with open_uow(db) as uow:
        h = Hasher(uow.conn(), 1, NOW)
    same = "phone_e164:I1:+14165550101"
    assert (
        len(
            {
                h.address("phone_e164", "I1", "+14165550101"),
                h.code("I1", "+14165550101"),
                h.body(same),
            }
        )
        == 3
    )
    assert h.address("phone_e164", "I1", "+1") != h.address("chat_user_id", "I1", "+1")
    assert h.address("phone_e164", "I1", "+1") != h.address("phone_e164", "I2", "+1")
    assert h.address("phone_e164", "I1", "+1") != h.address("phone_e164", "I1", "+2")
    assert LABEL_ADDRESS != LABEL_CODE != LABEL_BODY


def test_one_server_key_is_made_once_and_kept(db: DbTarget) -> None:
    with open_uow(db) as uow:
        first = _server_key(uow.conn(), 1, NOW)
    with open_uow(db) as uow:
        assert _server_key(uow.conn(), 1, NOW) == first
    with open_uow(db) as uow, pytest.raises(LookupError):
        _server_key(uow.conn(), 2, NOW)


def test_the_same_number_hashes_the_same_for_two_accounts(
    run: Run, sms: FakeSms, code_of: Callable[[Any], str], bind: Bind, sql: Rows
) -> None:
    bind("rgarcia", sms, SMS_A)
    run(
        "pnair",
        "StartBinding",
        address_kind="phone_e164",
        address="+1 (416) 555-0101",
        adapter_instance="fake-sms",
    )
    hashes = {r.address_hash for r in sql("SELECT address_hash FROM cur_channel_binding")}
    assert len(hashes) == 1


def test_the_event_names_the_key_it_was_hashed_with(
    db: DbTarget, run: Run, sms: FakeSms, bind: Bind, sql: Rows
) -> None:
    one = bind("rgarcia", sms, SMS_A)
    with open_uow(db) as uow:
        issue_secret(uow.conn(), "action", f"{2:026d}", now=NOW)
    with use_services(key_id=2):
        two = bind("pnair", sms, SMS_B)
    rows = {r.id: r for r in sql("SELECT id, hash_key_id FROM cur_channel_binding")}
    assert (rows[one].hash_key_id, rows[two].hash_key_id) == (1, 2)
    made = sql("SELECT payload FROM events WHERE event_type = 'Binding.Created' ORDER BY seq")
    assert [parse_payload(r.payload)["hash_key_id"] for r in made] == [1, 2]


def test_a_created_event_with_no_key_id_reads_as_key_one(db: DbTarget, sql: Rows) -> None:
    from tl_core.ledger import NewEvent

    stream = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
    created = {
        "binding_id": stream,
        "account": "user:x",
        "adapter": "fake-sms",
        "adapter_instance": "01ARZ3NDEKTSV4RRFFQ69G5FAW",
        "address_kind": "phone_e164",
        "address_hash": "a" * 64,
        "feed_policy": "none",
    }
    with open_uow(db) as uow:
        uow.append(
            stream_id=stream,
            stream_type="channel.Binding",
            scope="company",
            expected_version=0,
            events=[
                NewEvent(
                    event_type="Record.Created",
                    payload={
                        "record_type": "channel.Binding",
                        "key": "BND-9",
                        "title": "t",
                        "description": None,
                        "psets": {},
                    },
                ),
                NewEvent(event_type="Binding.Created", payload=created),
            ],
            actor="user:x",
            source="test",
            correlation_id="01ARZ3NDEKTSV4RRFFQ69G5FAX",
        )
    assert (
        sql("SELECT hash_key_id FROM cur_channel_binding WHERE id = :i", i=stream)[0].hash_key_id
        == 1
    )


def test_a_refusal_never_names_the_address(run: Run, sms: FakeSms) -> None:
    sms.fail_next("provider_down")
    with pytest.raises(Exception) as raised:
        run(
            "rgarcia",
            "StartBinding",
            address_kind="phone_e164",
            address=SMS_A,
            adapter_instance="fake-sms",
        )
    assert "4165550101" not in repr(raised.value) and texts.MSG_SEND == str(raised.value)
