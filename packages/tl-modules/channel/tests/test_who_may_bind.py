"""Who may bind, and what may be bound (P2-FIELD D12; ADR-0036 d1, d9, d13)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from channel_support import CHAT_A, SMS_A, SMS_B
from pydantic import ValidationError
from tl_core.auth.errors import ForbiddenError, InvalidAccountError
from tl_core.services.errors import InvalidStateError
from tl_mod_channel.handlers import texts
from tl_mod_channel.handlers.phones import country_of, normalise_phone
from tl_testkit.channels.fake_chat import FakeChat
from tl_testkit.channels.fake_sms import FakeSms

Run = Callable[..., Any]
Rows = Callable[..., list[Any]]


def start(run: Run, who: str, address: str = SMS_A, **more: Any) -> Any:
    fields: dict[str, Any] = {
        "address_kind": "phone_e164",
        "address": address,
        "adapter_instance": "fake-sms",
    }
    return run(who, "StartBinding", **{**fields, **more})


def test_an_agent_account_is_refused_at_bind(run: Run, sms: FakeSms, sql: Rows) -> None:
    with pytest.raises(ForbiddenError) as raised:
        start(run, "scout", access=False)
    assert str(raised.value) == texts.MSG_WHO
    assert sms.outbox == [] and sql("SELECT id FROM cur_channel_binding") == []


def test_a_sim_account_is_refused_at_bind(run: Run, sms: FakeSms, sql: Rows) -> None:
    with pytest.raises(ForbiddenError):
        start(run, "simu", access=False)
    assert sms.outbox == [] and sql("SELECT id FROM cur_channel_binding") == []


def test_an_actor_with_no_account_is_refused(run: Run, people: dict[str, str]) -> None:
    people["ghost"] = "user:ghost"
    with pytest.raises(ForbiddenError):
        start(run, "ghost", access=False)


def test_an_admin_binds_only_their_own_account(run: Run, sql: Rows) -> None:
    made = start(run, "ada")
    (row,) = sql("SELECT account FROM cur_channel_binding WHERE id = :i", i=made.stream_id)
    assert row.account == "user:ada"


def test_no_command_names_another_account(run: Run) -> None:
    """The account is the actor, never a field: a body that names one is an unknown field."""
    for name, fields in (
        (
            "StartBinding",
            {"address_kind": "phone_e164", "address": SMS_A, "adapter_instance": "fake-sms"},
        ),
        ("ConfirmBinding", {"code": "123456"}),
        ("OptOut", {}),
        ("OptIn", {}),
        ("EndBinding", {"binding_id": "x"}),
        ("SetNoticesOnly", {"binding_id": "x"}),
    ):
        for field in ("account", "for_account", "on_behalf_of", "username"):
            with pytest.raises(ValidationError):
                run("ada", name, **fields, **{field: "user:rgarcia"})


def test_a_validation_error_does_not_echo_the_address(run: Run) -> None:
    with pytest.raises(ValidationError) as raised:
        start(run, "rgarcia", address="+1 416 555 0101", account="user:pnair")
    assert "4165550101" not in str(raised.value) and "416 555" not in str(raised.value)


@pytest.mark.parametrize(
    "number",
    [
        "+44 20 7946 0958",
        "+52 55 5555 0101",
        "+1 876 555 0101",
        "+1 787 555 0101",
        "+81 3 5555 0101",
    ],
)
def test_a_phone_outside_canada_and_the_us_is_refused(run: Run, sms: FakeSms, number: str) -> None:
    with pytest.raises(InvalidAccountError) as raised:
        start(run, "rgarcia", address=number)
    assert str(raised.value) == texts.MSG_COUNTRY
    assert not any(ch.isdigit() for ch in str(raised.value))
    assert sms.outbox == []


@pytest.mark.parametrize("number", [SMS_A, SMS_B, "+1 (902) 555-0105", "+12065550106"])
def test_a_canadian_or_us_phone_is_taken_in_any_common_form(run: Run, number: str) -> None:
    assert start(run, "rgarcia", address=number).events


def test_the_enabled_countries_are_the_setting(run: Run, db: Any) -> None:
    from tl_adapters.db import open_uow
    from tl_core.settings.service import set_setting

    with open_uow(db) as uow:
        set_setting(
            uow,
            key="channel.countries",
            layer="company",
            value=["CA"],
            actor="user:ada",
            source="test",
        )
    with pytest.raises(InvalidAccountError):
        start(run, "rgarcia", address=SMS_B)  # a US number
    assert start(run, "rgarcia", address=SMS_A).events


def test_a_number_that_is_not_e164_is_refused_and_not_echoed(run: Run) -> None:
    with pytest.raises(InvalidAccountError) as raised:
        start(run, "rgarcia", address="4165550101")
    assert str(raised.value) == texts.MSG_ADDRESS


def test_the_adapter_must_exist_and_speak_that_kind_of_address(run: Run, chat: FakeChat) -> None:
    with pytest.raises(InvalidAccountError) as raised:
        start(run, "rgarcia", adapter_instance="no-such-adapter")
    assert str(raised.value) == texts.MSG_ADAPTER
    with pytest.raises(InvalidAccountError):
        start(run, "rgarcia", adapter_instance="fake-chat")  # a phone on a chat adapter
    with pytest.raises(InvalidAccountError):
        run(
            "rgarcia",
            "StartBinding",
            address_kind="chat_user_id",
            address=CHAT_A,
            adapter_instance="fake-sms",
        )


def test_a_chat_user_id_binds_by_the_chat_adapter(run: Run, chat: FakeChat, sql: Rows) -> None:
    made = run(
        "pnair",
        "StartBinding",
        address_kind="chat_user_id",
        address=CHAT_A,
        adapter_instance="fake-chat",
    )
    assert len(chat.outbox) == 1
    (row,) = sql("SELECT address_kind FROM cur_channel_binding WHERE id = :i", i=made.stream_id)
    assert row.address_kind == "chat_user_id"


def test_a_binding_belongs_to_the_company(
    db: Any, run: Run, people: dict[str, str], sms: FakeSms
) -> None:
    from tl_adapters.db import open_uow
    from tl_mod_channel.commands import StartBinding
    from tl_mod_channel.handlers.start import handle_start_binding

    cmd = StartBinding(
        actor=people["rgarcia"],
        source="test",
        scope="project:P1",
        address_kind="phone_e164",
        address=SMS_A,
        adapter_instance="fake-sms",
    )
    with open_uow(db) as uow, pytest.raises(InvalidAccountError) as raised:
        handle_start_binding(uow, cmd)
    assert str(raised.value) == texts.MSG_SCOPE and sms.outbox == []


def test_the_phone_and_country_tables() -> None:
    assert normalise_phone("+1 (416) 555-0101") == "+14165550101"
    assert normalise_phone("416 555 0101") is None and normalise_phone("+0123456789") is None
    assert country_of("+14165550101") == "CA" and country_of("+12125550102") == "US"
    assert country_of("+18765550101") is None and country_of("+442079460958") == "GB"
    assert country_of("+819012345678") is None


def test_a_refused_second_account_start_is_the_state_text(run: Run) -> None:
    start(run, "rgarcia")
    with pytest.raises(InvalidStateError):
        start(run, "rgarcia", address=SMS_B)
