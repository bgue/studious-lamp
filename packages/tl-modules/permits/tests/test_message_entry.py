"""``PermitFormSource.message_entry``: what ``FILL <form code>`` opens in a project (S7).

The request form of a kind in force that lists ``message`` is a raise; the shared sign-on and
hand-back forms are stages; an issue form is the web's; anything else, a scope that is not a
project and a kind not in force are ``None``. Nothing about a person or a record is read."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core.ledger import NewEvent
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_mod_assign.walk_world import count_statements
from tl_mod_permits.form_source import PermitFormSource, unfinished_states
from tl_mod_permits.names import PERMIT
from tl_schema.packages import PackageDoc
from tl_testkit.permits.permit_world import (
    ACME,
    ALL_TICKS,
    SCOPE,
    SHIPPED,
    FixedRegistry,
    World,
    kinds_provider,
    roof_provider,
    shared_provider,
    variant,
)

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


# --- what claims a code: the packages in force and the pins of unfinished permits ----------------


def renamed(version: str, code: str) -> PackageDoc:
    """The acme pack as ``version``, its kind's request form named ``code``."""
    forms = {"request": code, "issue": "ptw-roof-access-checks"}
    return variant(ACME, version=version, kinds={"roof_access": {"forms": forms}})


def acme(pin: str) -> DirectorySchemaProvider:
    """The shipped pack in force; acme 1.1.0 and 1.2.0 registered, ``SCOPE`` pins ``pin``."""
    provider = kinds_provider(SHIPPED)
    docs = [renamed("1.1.0", "ptw-roof-one"), renamed("1.2.0", "ptw-roof-two")]
    provider.attach_registry(FixedRegistry(docs, {SCOPE: {"co.acme.permits": pin}}))
    return provider


def test_a_pack_claims_in_the_project_that_has_it_in_force_only(pw: World) -> None:
    with use_provider(roof_provider()):
        assert claims(pw, "ptw-roof-access-request")
        assert not claims(pw, "ptw-roof-access-request", scope="project:P999")


@pytest.mark.parametrize(("pin", "other"), [("1.1.0", "ptw-roof-two"), ("1.2.0", "ptw-roof-one")])
def test_a_version_the_project_never_adopted_claims_nothing(
    pw: World, pin: str, other: str
) -> None:
    with use_provider(acme(pin)):
        assert not claims(pw, other)


def raised_on(world: World, version: str) -> str:
    """A ``roof_access`` permit requested while ``SCOPE`` pins ``version``."""
    world.provider = acme(version)
    return world.request(permit_kind="roof_access")


def test_a_pin_moved_down_keeps_the_code_of_a_live_permit(world: World) -> None:
    permit = raised_on(world, "1.2.0")
    with use_provider(acme("1.1.0")):
        assert claims(world, "ptw-roof-two") and claims(world, "ptw-roof-one")
        assert not claims(world, "ptw-roof-two", scope="project:P999")
        world.call("sue", "RejectPermit", permit=permit, reason="no")
        assert not claims(world, "ptw-roof-two") and claims(world, "ptw-roof-one")


def test_the_unfinished_states_are_those_a_stage_command_is_still_ahead_of() -> None:
    assert unfinished_states(SCOPE) == {"Requested", "Approved", "Active", "Suspended", "Lapsed"}


@pytest.mark.parametrize(
    ("steps", "live"),
    [
        ((), True),
        (("approve",), True),
        (("approve", "issue"), True),
        (("approve", "issue", "suspend"), True),
        (("approve", "issue", "hand_back"), False),
        (("approve", "issue", "hand_back", "close"), False),
        (("reject",), False),
        (("cancel",), False),
    ],
)
def test_a_permit_claims_its_pinned_codes_until_it_is_finished(
    world: World, steps: tuple[str, ...], live: bool
) -> None:
    permit = raised_on(world, "1.2.0")
    ticks = ALL_TICKS["roof_access"]
    acts: dict[str, tuple[str, str, dict[str, Any]]] = {
        "approve": ("sue", "ApprovePermit", {}),
        "reject": ("sue", "RejectPermit", {"reason": "no"}),
        "cancel": ("sue", "CancelPermit", {"reason": "no"}),
        "issue": ("pam", "IssuePermit", {"precautions": ticks}),
        "suspend": ("pam", "SuspendPermit", {"reason": "wind"}),
        "hand_back": ("rob", "HandBackPermit", {"handback_note": "done"}),
        "close": ("pam", "ClosePermit", {}),
    }
    for step in steps:
        who, name, fields = acts[step]
        world.call(who, name, permit=permit, **fields)
    with use_provider(acme("1.1.0")):
        assert claims(world, "ptw-roof-two") is live


def claims_as(world: World, who: str, code: str) -> tuple[bool, int]:
    """The claim as ``who`` reads it, and the statements it ran on the connection."""
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        with cf.use_viewer(cf.viewer_for_actor(conn, f"user:{who}")):
            with count_statements(conn) as seen:
                found = SOURCE.claims_form(conn, SCOPE, code)
    return found, len(seen)


def test_a_permit_hidden_from_the_caller_claims_what_no_permit_claims(world: World) -> None:
    world.provider = acme("1.2.0")
    secret = world.hidden_record()
    with use_provider(acme("1.1.0")):
        none_yet = claims_as(world, "uma", "ptw-roof-two")
    world.request(who="dora", permit_kind="roof_access", for_record_id=secret)
    with use_provider(acme("1.1.0")):
        assert claims_as(world, "uma", "ptw-roof-two") == none_yet == (False, 1)
        assert claims_as(world, "dora", "ptw-roof-two") == (True, 1)
        for who in ("uma", "dora"):  # the version in force is claimed for everyone
            assert claims_as(world, who, "ptw-roof-one") == (True, 1)


def test_a_voided_permit_claims_nothing(world: World) -> None:
    permit = raised_on(world, "1.2.0")
    with open_uow(world.db) as uow:
        uow.append(
            stream_id=permit,
            stream_type=PERMIT,
            scope=SCOPE,
            expected_version=world.version(permit),
            events=[NewEvent(event_type="Record.Voided", payload={"reason": "entered twice"})],
            actor="user:sue",
            source="test",
            correlation_id="corr-void",
        )
    with use_provider(acme("1.1.0")):
        assert not claims(world, "ptw-roof-two")
