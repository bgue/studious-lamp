"""``PermitFormSource.message_entry``: what ``FILL <form code>`` opens in a project (S7).

The request form of a kind in force that lists ``message`` is a raise; the shared sign-on and
hand-back forms are stages; an issue form is the web's; anything else, a scope that is not a
project and a kind not in force are ``None``. Nothing about a person or a record is read."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core.schema_provider import use_provider
from tl_mod_permits.form_source import PermitFormSource
from tl_testkit.permits.permit_world import SCOPE, World, shared_provider

SOURCE = PermitFormSource()


@pytest.fixture
def pw(new_db: Callable[[], DbTarget]) -> Iterator[World]:
    target = new_db()
    create_schema(target)
    with use_provider(shared_provider()):
        yield World(target)


def entry(pw: World, code: str, scope: str = SCOPE) -> Any:
    with open_uow(pw.db, readonly=True) as uow:
        return SOURCE.message_entry(uow.conn(), scope, code)


def test_the_request_form_that_lists_message_is_a_raise_of_its_kind(pw: World) -> None:
    assert entry(pw, "ptw-hot-work-request") == {"mode": "raise", "kind": "hot_work"}


def test_a_request_form_that_is_web_only_opens_nothing_by_message(pw: World) -> None:
    for code in ("ptw-confined-space-request", "ptw-general-request", "ptw-loto-request"):
        assert entry(pw, code) is None, code


def test_the_shared_sign_on_and_hand_back_are_stages(pw: World) -> None:
    assert entry(pw, "ptw-sign-on") == {"mode": "stage", "stage": "sign_on"}
    assert entry(pw, "ptw-hand-back") == {"mode": "stage", "stage": "hand_back"}


def test_an_issue_form_is_the_webs_and_an_unknown_code_is_none(pw: World) -> None:
    assert entry(pw, "ptw-hot-work-checks") == {"mode": "web", "stage": "issue"}
    assert entry(pw, "ptw-nothing") is None and entry(pw, "") is None
    assert entry(pw, "daily-prestart") is None


def test_a_scope_that_is_not_a_project_has_no_kind(pw: World) -> None:
    assert entry(pw, "ptw-hot-work-request", scope="company") is None


def claims(pw: World, code: str, scope: str = SCOPE) -> bool:
    with open_uow(pw.db, readonly=True) as uow:
        return SOURCE.claims_form(uow.conn(), scope, code)


def test_every_stage_form_of_a_kind_is_claimed_web_only_ones_too(pw: World) -> None:
    for code in (
        "ptw-general-request",
        "ptw-general-checks",
        "ptw-sign-on",
        "ptw-hand-back",
    ):
        assert claims(pw, code), code
    assert not claims(pw, "daily-prestart") and not claims(pw, "")
    assert not claims(pw, "ptw-sign-on", scope="company")
