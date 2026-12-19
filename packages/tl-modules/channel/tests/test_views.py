"""The module's own reads of bindings (P2-FIELD D15): own and admin only, never the address."""

from __future__ import annotations

import inspect
from collections.abc import Callable
from typing import Any

import pytest
from channel_support import SMS_A, SMS_B
from tl_adapters.db import DbTarget, open_uow
from tl_core.auth.errors import ForbiddenError
from tl_mod_channel import views
from tl_mod_channel.handlers.purge import purge_due
from tl_testkit.channels.fake_sms import FakeSms

Run = Callable[..., Any]
Bind = Callable[..., str]


def test_own_bindings_show_the_account_its_kind_and_a_masked_tail_only(
    db: DbTarget, sms: FakeSms, bind: Bind
) -> None:
    mine = bind("rgarcia", sms, SMS_A)
    bind("pnair", sms, SMS_B)
    with open_uow(db, readonly=True) as uow:
        (view,) = views.own_bindings(uow.conn(), "user:rgarcia")
    assert view.binding_id == mine and view.key == "BND-0001"
    assert (view.address_kind, view.state, view.consent) == ("phone_e164", "active", "opted_in")
    assert view.masked_tail == "…01"
    assert "4165550101" not in repr(view) and "+1" not in repr(view)


def test_the_masked_tail_is_two_characters_and_gone_with_the_address(
    db: DbTarget, sms: FakeSms, bind: Bind, run: Run, clock: Any
) -> None:
    mine = bind("rgarcia", sms)
    assert views.MASK_TAIL == 2 and views.masked("+14165550101") == "…01"
    run("rgarcia", "EndBinding", binding_id=mine)
    clock.advance(days=31)
    with open_uow(db) as uow:
        purge_due(uow.conn(), clock())
    with open_uow(db, readonly=True) as uow:
        (view,) = views.own_bindings(uow.conn(), "user:rgarcia")
    assert view.masked_tail is None and view.state == "ended"


def test_a_person_sees_nothing_of_anothers_bindings(db: DbTarget, sms: FakeSms, bind: Bind) -> None:
    bind("rgarcia", sms, SMS_A)
    with open_uow(db, readonly=True) as uow:
        assert views.own_bindings(uow.conn(), "user:pnair") == []
        assert views.own_bindings(uow.conn(), "user:ada") == []


def test_all_bindings_is_the_admins(db: DbTarget, sms: FakeSms, bind: Bind) -> None:
    bind("rgarcia", sms, SMS_A)
    bind("pnair", sms, SMS_B)
    with open_uow(db, readonly=True) as uow:
        assert [v.account for v in views.all_bindings(uow.conn(), "user:ada")] == [
            "user:rgarcia",
            "user:pnair",
        ]
        for actor in ("user:rgarcia", "agent:scout", "user:ghost", "svc:x"):
            with pytest.raises(ForbiddenError):
                views.all_bindings(uow.conn(), actor)


def test_the_views_are_the_only_readers_of_a_binding() -> None:
    """The module offers two reads of bindings and no router, tool or command group of its own."""
    readers = {
        name
        for name, member in vars(views).items()
        if inspect.isfunction(member) and member.__module__ == views.__name__ and name[0] != "_"
    }
    assert readers == {"own_bindings", "all_bindings", "masked"}
    from tl_core.modules import load_modules

    spec = next(m for m in load_modules() if m.name == "channel")
    assert not spec.read_routers and not spec.tools
    assert spec.cli_groups == ("tl_mod_channel.cli:channel_app",)
