"""``ClientInterface.locations`` on the three clients (P2-MOD2 T02a).

The embedded client, the HTTP client and the fake share one interface. The embedded client and
the HTTP client read one ledger (the API harness, SQLite) and must answer the same, the same error
for a hidden record and an unknown id, and the same refusal for a person without the access word.
The principal the embedded client builds (``_principal_for``, D30) must give back the holder of
its actor.
"""

from __future__ import annotations

import inspect
from collections.abc import Iterator
from dataclasses import dataclass, fields

import pytest
from tl_adapters.db import open_uow
from tl_api.client import ApiClient
from tl_api.routes.locations import LocationHitBody, LocationsBody, OpenLinkBody
from tl_core.auth import module_roles, sessions
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import Holder, holder_for_actor, holder_for_principal
from tl_core.locators import FakeLocator, ModelHit, use_locators
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import Command
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.records import create_module_record
from tl_testkit.api.harness import Harness
from tl_testkit.models import world as mw
from tl_testkit.models.world import FIXTURES, World
from tl_testkit.subjects import fill_subjects
from tl_testkit.tui.fakes import FakeClient
from tl_tui.client import ClientInterface
from tl_tui.embedded import EmbeddedClient, _principal_for  # pyright: ignore[reportPrivateUsage]
from tl_tui.remote import RemoteClient

MISSING = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"


@dataclass
class Ledger:
    harness: Harness
    world: World
    record: str  # the holder record the two model hits hang on


def raise_record(world: World, key: str) -> str:
    with open_uow(world.db) as uow:
        made = create_module_record(
            uow,
            Command(actor="user:dora", source="test", scope=mw.SCOPE),
            record_type="quality.PunchItem",
            title=key,
            key=key,
        )
        fill_subjects(uow.conn(), [made.stream_id])
    return made.stream_id


@pytest.fixture(autouse=True)
def schemas() -> Iterator[None]:
    with use_provider(DirectorySchemaProvider(FIXTURES)):
        yield


@pytest.fixture
def ledger(harness: Harness, monkeypatch: pytest.MonkeyPatch) -> Iterator[Ledger]:
    """A ledger with the five accounts of the S7 rig, a holder record and two model hits."""
    world = World(harness.target or harness.db)
    open_model = world.stored(title="Open stored")
    external = world.register(title="External")
    record = raise_record(world, "R-HOLDER")
    hits = [
        ModelHit(world.open_doc, open_model, f"tlf:1/m/{open_model}@~", "Open", None, "t"),
        ModelHit(external, external, f"tlf:1/m/{external}@~", "Outside", None, "t"),
    ]
    monkeypatch.setenv("TL_LOCATOR", "fake")
    fake = FakeLocator.from_hits({record: hits}, index_as_of="2026-12-01")
    with use_locators({"fake": lambda conn: fake}):
        yield Ledger(harness, world, record)


def embedded(ledger: Ledger, name: str) -> EmbeddedClient:
    return EmbeddedClient(ledger.harness.backend, actor=f"user:{name}")


def over_http(ledger: Ledger, name: str) -> ApiClient:
    _, token = sessions.sign_in(ledger.harness.backend, username=name, password=mw.PASSWORD)
    return ApiClient("http://testserver", token, http=ledger.harness.client_for(None))


@pytest.mark.parametrize("actor", ["user:uma", "user:ada", "user:kim"])
def test_the_principal_gives_back_the_holder_of_the_actor(ledger: Ledger, actor: str) -> None:
    """A real account and a dev actor with no account. The account id of a holder with none is
    ``""`` in the principal and ``None`` in the holder: both mean no live account
    (``module_roles._account_is_live``), so that one field is compared as its empty form."""
    with ledger.harness.backend(True) as uow:
        conn = uow.conn()
        holder = holder_for_actor(conn, actor)
        principal = _principal_for(conn, actor)
    rebuilt = holder_for_principal(principal)
    for field in fields(Holder):
        if field.name == "account_id":
            assert (rebuilt.account_id or "") == (holder.account_id or "")
        else:
            assert getattr(rebuilt, field.name) == getattr(holder, field.name), field.name


def test_an_actor_with_no_account_round_trips_to_no_live_account(
    ledger: Ledger, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With the dev-file rule off, an account-less person holds no account id (``None``); the
    principal's empty id must give back that same holder (no live account)."""
    monkeypatch.setattr(module_roles, "dev_ledger", lambda conn: False)
    actor = "user:kim"
    with ledger.harness.backend(True) as uow:
        conn = uow.conn()
        holder = holder_for_actor(conn, actor)
        principal = _principal_for(conn, actor)
    assert holder.account_id is None
    rebuilt = holder_for_principal(principal)
    assert (rebuilt.account_id or "") == ""
    assert (rebuilt.actor, rebuilt.kind, rebuilt.account_roles) == (
        holder.actor,
        holder.kind,
        holder.account_roles,
    )


def test_the_embedded_and_the_http_client_answer_the_same(ledger: Ledger) -> None:
    answer = embedded(ledger, "uma").locations(ledger.record)
    assert answer == over_http(ledger, "uma").locations(ledger.record)
    assert answer.hits, "the control: uma reads the open model"


def test_a_hidden_record_and_an_unknown_id_raise_the_same_error_on_both(ledger: Ledger) -> None:
    secret = ledger.world.secret_doc  # restricted: uma may not read it
    for client in (embedded(ledger, "uma"), over_http(ledger, "uma")):
        for record in (secret, MISSING):
            with pytest.raises(RecordNotFoundError) as refused:
                client.locations(record)
            assert str(refused.value) == f"no record {record!r}"
    dora = embedded(ledger, "dora").locations(secret)  # the control: a reader who may read it
    assert dora.hits == []


def test_a_person_without_the_word_is_forbidden_by_both(
    ledger: Ledger, monkeypatch: pytest.MonkeyPatch
) -> None:
    """uma holds ``models.view`` through her role; here she holds no word (the S7 rig's idiom)."""
    real = module_roles._derived  # pyright: ignore[reportPrivateUsage]

    def derived(table: object, holder: Holder, module: str) -> frozenset[str]:
        if holder.actor == "user:uma":
            return frozenset()
        return real(table, holder, module)  # pyright: ignore[reportArgumentType]

    monkeypatch.setattr(module_roles, "_derived", derived)
    with pytest.raises(ForbiddenError):
        embedded(ledger, "uma").locations(ledger.record)
    with pytest.raises(ForbiddenError):
        over_http(ledger, "uma").locations(ledger.record)


def test_the_http_client_serves_locations_with_the_interface_signature(
    harness: Harness,
) -> None:
    remote = RemoteClient(harness.api())
    expected = inspect.signature(ClientInterface.locations)
    got = inspect.signature(remote.locations)
    assert [(p.name, p.default) for p in got.parameters.values()] == [
        (p.name, p.default) for p in expected.parameters.values() if p.name != "self"
    ]


def body(*hits: LocationHitBody, cursor: str | None = None) -> LocationsBody:
    return LocationsBody(
        hits=list(hits), next_cursor=cursor, index_as_of="2026-12-01", offered=True
    )


def hit(kind: str, label: str) -> LocationHitBody:
    return LocationHitBody(
        kind=kind,  # pyright: ignore[reportArgumentType]
        fragment=f"tlf:1/{kind[0]}/{label}",
        label=label,
        confidence=None,
        matched_on="t",
        notice=None,
        open=OpenLinkBody(kind="none"),
    )


def test_the_fake_answers_the_loaded_body_and_filters_by_kind() -> None:
    fake = FakeClient()
    page = body(hit("model", "Model A"), hit("drawing", "Sheet 1"), cursor="next")
    fake.load_locations("R-1", page)
    assert fake.locations("R-1") == page
    assert fake.calls[-1] == "locations"
    only = fake.locations("R-1", kinds=["drawing"])
    assert [h.label for h in only.hits] == ["Sheet 1"]
    assert only.next_cursor == "next" and only.offered is True


def test_the_fake_answers_an_empty_page_for_a_known_record_with_nothing_loaded() -> None:
    fake = FakeClient()
    fake.add_stored_record("R-2", "K-2", "core.Record", "Two")
    assert fake.locations("R-2") == LocationsBody(
        hits=[], next_cursor=None, index_as_of=None, offered=False
    )


def test_the_fake_raises_one_error_for_hidden_and_unknown_records() -> None:
    fake = FakeClient()
    fake.load_locations("R-3", body(hit("model", "Model B")))
    fake.hide_locations("R-3")
    for record in ("R-3", "R-UNKNOWN"):
        with pytest.raises(RecordNotFoundError) as refused:
            fake.locations(record)
        assert str(refused.value) == f"no record {record!r}"
    assert fake.calls.count("locations") == 2
