"""``ClientInterface.referrers`` on the three clients (P2-MOD3 S4, part 2).

The embedded client and the HTTP client read one ledger (the API harness) and must answer the same
rows, raise the same ``FragmentMalformed`` (a syntax failure), ``FragmentNotAvailable`` (every
other refusal) and ``BadCursor`` (a bad cursor). The fake answers what it was loaded with. No TUI
screen calls the method yet.
"""

from __future__ import annotations

import inspect
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from tl_adapters.db import open_uow
from tl_api.client import ApiClient
from tl_api.routes.locations import (
    FragmentMalformed,
    FragmentNotAvailable,
    ReferrerRowBody,
    ReferrersBody,
)
from tl_core import confidentiality as cf
from tl_core.auth import sessions
from tl_core.auth.errors import ForbiddenError
from tl_core.locators import BadCursor, LocatorUnavailable
from tl_core.locators.fragment import REFUSAL_TEXT
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import Command
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.services.records import create_module_record
from tl_core.settings import resolver, service, set_setting
from tl_core.viewer import pane
from tl_mod_documents.testing import DocumentsWorld
from tl_mod_models.referrers import derive_cursor_key
from tl_testkit.api.harness import Harness
from tl_testkit.models import world as mw
from tl_testkit.models.world import FIXTURES, SCOPE, World
from tl_testkit.subjects import fill_subjects
from tl_testkit.tui.fakes import FakeClient
from tl_tui.client import ClientInterface
from tl_tui.embedded import EmbeddedClient
from tl_tui.remote import RemoteClient

PROJECT = "P123"
MISSING = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
KEY = derive_cursor_key(b"s" * 32)
PRODUCT = "https://app.example.com"


@dataclass
class Ledger:
    harness: Harness
    world: World
    fragment: str
    record: str


@pytest.fixture(autouse=True)
def schemas() -> Iterator[None]:
    with use_provider(DirectorySchemaProvider(FIXTURES)):
        yield


@pytest.fixture(autouse=True)
def product(monkeypatch: pytest.MonkeyPatch) -> None:
    real = resolver.value_of
    monkeypatch.setattr(
        pane,
        "value_of",
        lambda conn, key, **kw: PRODUCT if key == pane.KEY_PRODUCT else real(conn, key, **kw),
    )
    resolve = resolver.resolve
    monkeypatch.setattr(
        service,
        "resolve",
        lambda conn, key, **kw: (
            type("R", (), {"value": PRODUCT, "locked": False})()
            if key == pane.KEY_PRODUCT
            else resolve(conn, key, **kw)
        ),
    )


def put(world: World, key: str, value: object, layer: str) -> None:
    with open_uow(world.db) as uow:
        set_setting(
            uow, key=key, layer=layer, value=value, actor="system:test", source="test",
            reason="test", accept_risk=True,
        )  # fmt: skip


@pytest.fixture
def ledger(harness: Harness, tmp_path: Path) -> Iterator[Ledger]:
    world = World(harness.target or harness.db)
    dw = DocumentsWorld(world.db, tmp_path / "objects")
    with cf.system_view():
        dw.create_revision("DOC-0001")
        dw.attach("DOC-0001", "A")
        dw.issue("DOC-0001", "A")
    model = world.stored(title="Plant")
    with open_uow(world.db) as uow:
        made = create_module_record(
            uow,
            Command(actor="user:dora", source="test", scope=SCOPE),
            record_type="quality.PunchItem",
            title="K-1",
            key="K-1",
        )
        fill_subjects(uow.conn(), [made.stream_id])
    with open_uow(world.db) as uow, cf.use_viewer(cf.Viewer("user:dora", 1, "user:dora")):
        handle_set_pset_values(
            uow,
            SetPsetValues(
                actor="user:dora", source="test", scope=SCOPE, stream_id=made.stream_id,
                expected_version=made.version, pset="xref", layer="standard",
                values={"kind": "model", "document_id": model, "location_text": "Level 2",
                        "fragment": f"tlf:1/m/{model}@~?e=2O2Fr$t4X7Zf8NOew3FLOH"},
            ),
        )  # fmt: skip
    put(world, "viewer.origin", "https://viewer.example.org", "company")
    put(world, "viewer.pane.allowed", True, "company")
    put(world, "viewer.pane.enabled", True, f"project:{PROJECT}")
    put(world, "viewer.navigation.enabled", True, f"project:{PROJECT}")
    for name in ("uma", "dora"):
        put(world, "ui.web.viewer_pane", True, f"user:{name}")
        put(world, "ui.web.viewer_navigation", True, f"user:{name}")
    harness.app.state.referrers_cursor_key = KEY
    yield Ledger(harness, world, f"tlf:1/m/{model}@~?e=2O2Fr$t4X7Zf8NOew3FLOH", made.stream_id)


def embedded(ledger: Ledger, name: str, key: bytes | None = KEY) -> EmbeddedClient:
    return EmbeddedClient(ledger.harness.backend, actor=f"user:{name}", referrers_key=key)


def over_http(ledger: Ledger, name: str) -> ApiClient:
    _, token = sessions.sign_in(ledger.harness.backend, username=name, password=mw.PASSWORD)
    return ApiClient("http://testserver", token, http=ledger.harness.client_for(None))


def test_the_embedded_and_the_http_client_answer_the_same_rows(ledger: Ledger) -> None:
    for name in ("uma", "dora"):
        answer = embedded(ledger, name).referrers(PROJECT, ledger.fragment)
        assert answer == over_http(ledger, name).referrers(PROJECT, ledger.fragment)
        assert [r.record_id for r in answer.rows] == [ledger.record], name
    row = answer.rows[0]
    assert (row.type, row.number, row.location_text) == ("quality.PunchItem", "K-1", "Level 2")
    assert row.link == f"/web/p/{PROJECT}/records/{ledger.record}"
    assert answer.next_cursor is None and answer.message is None


def test_no_row_is_the_fixed_text_on_both(ledger: Ledger) -> None:
    other = f"tlf:1/m/{ledger.fragment.split('/')[2].split('@')[0]}@~?e=3cUsTcYjX0$8qIEPc8T7Eh"
    a = embedded(ledger, "uma").referrers(PROJECT, other)
    b = over_http(ledger, "uma").referrers(PROJECT, other)
    assert a == b and a.rows == [] and a.message == "No records you can see mention this place."


@pytest.mark.parametrize("name", ["uma", "dora"])
def test_the_one_refusal_is_one_error_on_both(ledger: Ledger, name: str) -> None:
    for client in (embedded(ledger, name), over_http(ledger, name)):
        with pytest.raises(FragmentMalformed) as malformed:  # the grammar refuses it: 422
            client.referrers(PROJECT, "garbage")
        with pytest.raises(FragmentNotAvailable) as refused:  # every other refusal: 404
            client.referrers(PROJECT, f"tlf:1/m/{MISSING}@~?e=2O2Fr$t4X7Zf8NOew3FLOH")
        assert type(refused.value) is FragmentNotAvailable
        assert str(malformed.value) == str(refused.value) == REFUSAL_TEXT  # one text


def test_a_bad_cursor_and_a_missing_key_are_the_same_errors_on_both(ledger: Ledger) -> None:
    for client in (embedded(ledger, "uma"), over_http(ledger, "uma")):
        with pytest.raises(BadCursor):
            client.referrers(PROJECT, ledger.fragment, "A" * 83)
    with pytest.raises(LocatorUnavailable):
        embedded(ledger, "uma", key=None).referrers(PROJECT, ledger.fragment)
    del ledger.harness.app.state.referrers_cursor_key
    with pytest.raises(LocatorUnavailable):
        over_http(ledger, "uma").referrers(PROJECT, ledger.fragment)


def test_a_person_without_the_word_is_forbidden_by_both(
    ledger: Ledger, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tl_core.auth import module_roles
    from tl_core.auth.module_roles import Holder

    real = module_roles._derived  # pyright: ignore[reportPrivateUsage]

    def derived(table: object, holder: Holder, module: str) -> frozenset[str]:
        if holder.actor == "user:uma":
            return frozenset()
        return real(table, holder, module)  # pyright: ignore[reportArgumentType]

    monkeypatch.setattr(module_roles, "_derived", derived)
    with pytest.raises(ForbiddenError):
        embedded(ledger, "uma").referrers(PROJECT, ledger.fragment)
    with pytest.raises(ForbiddenError):
        over_http(ledger, "uma").referrers(PROJECT, ledger.fragment)


def test_the_http_client_serves_referrers_with_the_interface_signature(harness: Harness) -> None:
    remote = RemoteClient(harness.api())
    expected = inspect.signature(ClientInterface.referrers)
    got = inspect.signature(remote.referrers)
    assert [(p.name, p.default) for p in got.parameters.values()] == [
        (p.name, p.default) for p in expected.parameters.values() if p.name != "self"
    ]
    assert list(expected.parameters) == ["self", "project", "fragment", "cursor"]
    assert inspect.signature(FakeClient.referrers) == expected
    assert inspect.signature(EmbeddedClient.referrers) == expected


def test_the_fake_answers_what_it_was_loaded_with_and_refuses_the_rest() -> None:
    fake = FakeClient()
    row = ReferrerRowBody(
        record_id="R1", type="quality.PunchItem", number="K-1", title="T", location_text="L",
        link="/web/p/P1/records/R1",
    )  # fmt: skip
    page = ReferrersBody(rows=[row], next_cursor="c", message=None)
    fake.load_referrers("P1", "tlf:1/m/X@~?e=Y", page)
    assert fake.referrers("P1", "tlf:1/m/X@~?e=Y") == page
    assert fake.calls == ["referrers"]
    with pytest.raises(FragmentNotAvailable):
        fake.referrers("P1", "tlf:1/m/other@~?e=Y")
    with pytest.raises(FragmentNotAvailable):
        fake.referrers("P2", "tlf:1/m/X@~?e=Y")
