"""P2-FIELD walk rows (README, "Confidentiality design"): written with each piece, run in the
pre-live checklist (owner, 2026-12-19), not in a piece gate.

``::report`` (S2b): the reads of bindings, for five kinds of reader. Two worlds are built the same
way except that world A holds a binding of ``rgarcia`` and world B holds none. For every reader who
is neither the owner nor an admin, ``own_bindings`` answers an empty list and ``all_bindings``
refuses with one text, equal in A and in B, so the binding is not told by a difference; the owner
sees the binding with a masked tail and never the address; the admin sees it in A only.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core.auth import accounts
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.password import prepare_password
from tl_mod_channel import views
from tl_mod_channel.commands import ConfirmBinding, StartBinding
from tl_mod_channel.handlers.common import use_services
from tl_mod_channel.handlers.confirm import handle_confirm_binding
from tl_mod_channel.handlers.start import handle_start_binding
from tl_testkit.channels.fake_sms import FakeSms

PASSWORD = "correct horse battery"
NUMBER = "+14165550101"
#: anonymous (no account), internal, internal holding more words, a controller, an agent.
READERS = ("user:ghost", "user:uma", "user:vera", "user:dora", "agent:scout")
PEOPLE = {
    "ada": ("person", ("admin",)),
    "rgarcia": ("person", ("user",)),
    "uma": ("person", ("user",)),
    "vera": ("person", ("user",)),
    "dora": ("person", ("user", "document_controller")),
    "scout": ("agent", ("user",)),
}


def build(db: DbTarget, bound: bool) -> None:
    create_schema(db)
    for name, (kind, roles) in PEOPLE.items():
        with open_uow(db) as uow:
            accounts.create_account(
                uow,
                username=name,
                display_name=name.title(),
                kind=kind,  # type: ignore[arg-type]
                roles=list(roles),
                password=None if kind == "agent" else prepare_password(PASSWORD, username=name),
                by="svc:test",
            )
    if not bound:
        return
    sms = FakeSms()
    with use_services(adapters=lambda: {"fake-sms": sms}):
        start = StartBinding(
            actor="user:rgarcia",
            source="test",
            scope="company",
            address_kind="phone_e164",
            address=NUMBER,
            adapter_instance="fake-sms",
        )
        with open_uow(db) as uow:
            handle_start_binding(uow, start)
        code = sms.outbox[-1].message.body.split("code is ")[1][:6]
        confirm = ConfirmBinding(actor="user:rgarcia", source="test", scope="company", code=code)
        with open_uow(db) as uow:
            handle_confirm_binding(uow, confirm)


@pytest.fixture
def worlds(new_db: Callable[[], DbTarget]) -> Iterator[dict[str, DbTarget]]:
    made = {"bound": new_db(), "empty": new_db()}
    build(made["bound"], True)
    build(made["empty"], False)
    yield made


def observe(db: DbTarget, reader: str) -> tuple[list[Any], str]:
    with open_uow(db, readonly=True) as uow:
        own = views.own_bindings(uow.conn(), reader)
        try:
            views.all_bindings(uow.conn(), reader)
        except ForbiddenError as refused:
            return own, str(refused)
    raise AssertionError("a reader who is not an admin read every binding")


@pytest.mark.parametrize("reader", READERS)
def test_report_a_reader_who_is_not_the_owner_cannot_tell_a_binding_from_none(
    worlds: dict[str, DbTarget], reader: str
) -> None:
    assert observe(worlds["bound"], reader) == observe(worlds["empty"], reader)
    assert observe(worlds["bound"], reader)[0] == []


def test_report_the_owner_and_the_admin_see_it_and_never_the_address(
    worlds: dict[str, DbTarget],
) -> None:
    with open_uow(worlds["bound"], readonly=True) as uow:
        (mine,) = views.own_bindings(uow.conn(), "user:rgarcia")
        (seen,) = views.all_bindings(uow.conn(), "user:ada")
    assert mine == seen and mine.masked_tail == "…01" and NUMBER not in repr(mine)
    with open_uow(worlds["empty"], readonly=True) as uow:
        assert views.all_bindings(uow.conn(), "user:ada") == []
