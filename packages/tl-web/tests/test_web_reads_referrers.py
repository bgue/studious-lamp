"""``WebReadClient.referrers`` (P2-MOD3 T9b1): the fourth client of the reverse read.

The client answers what ``GET /projects/{project}/locations/records`` answers for the same viewer,
with the same refusals (``FragmentNotAvailable`` for the route's 404, ``FragmentMalformed`` for its
422). The world is the Models test world (``tl_testkit.models.world``), as in
``packages/tl-api/tests/test_api_referrers.py``, which this file copies for its setup. Navigation is
turned on for the people, and the cursor key is set both on the app (the route) and on the client
(``referrers_key``). Readers: ``ada`` (admin; the ticket's ``boss`` is not in this world), ``uma``
(no clearance), ``dora`` (document controller) and the agent ``bot``.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_api.routes.locations import FragmentMalformed, FragmentNotAvailable
from tl_core import confidentiality as cf
from tl_core.auth import accounts, module_roles, sessions
from tl_core.auth.errors import ForbiddenError
from tl_core.locators import LocatorUnavailable
from tl_core.locators.contract import BadCursor
from tl_core.locators.fragment import REFUSAL_TEXT
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import Command
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.services.records import create_module_record
from tl_core.settings import resolver, service, set_setting
from tl_core.viewer import pane
from tl_mod_correspondence.testing import CorrWorld
from tl_mod_documents.testing import DocumentsWorld
from tl_mod_models.names import REFERRERS_NONE
from tl_mod_models.referrers import derive_cursor_key
from tl_mod_models.referrers import referrers as models_referrers
from tl_testkit.api.harness import Harness
from tl_testkit.models import world as mw
from tl_testkit.models.world import FIXTURES, SCOPE
from tl_testkit.subjects import fill_subjects
from tl_web.reads import WebReadClient

PROJECT = "P123"
PATH = f"/projects/{PROJECT}/locations/records"
PRODUCT = "https://app.example.com"
VIEWER_ORIGIN = "https://viewer.example.org"
MISSING = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
G1 = "2O2Fr$t4X7Zf8NOew3FLOH"
KEY = derive_cursor_key(b"s" * 32)
REFUSED_BODY = {"error": "fragment_not_available", "message": REFUSAL_TEXT}
MALFORMED_BODY = {"error": "fragment_malformed", "message": REFUSAL_TEXT}


@pytest.fixture(autouse=True)
def schemas() -> Iterator[None]:
    with use_provider(DirectorySchemaProvider(FIXTURES)):
        yield


@pytest.fixture(autouse=True)
def product(monkeypatch: pytest.MonkeyPatch) -> None:
    """``api.public_base_url`` is a platform default only: stand in for it, as the pane tests do."""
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
            SimpleNamespace(value=PRODUCT) if key == pane.KEY_PRODUCT else resolve(conn, key, **kw)
        ),
    )


def put(world: mw.World, key: str, value: Any, layer: str) -> None:
    with open_uow(world.db) as uow:
        set_setting(
            uow, key=key, layer=layer, value=value, actor="system:test", source="test",
            reason="test", accept_risk=True,
        )  # fmt: skip


def put_xref(world: mw.World, record: tuple[str, int], **values: Any) -> str:
    stream_id, version = record
    with (
        open_uow(world.db) as uow,
        cf.use_viewer(cf.Viewer(actor="user:dora", level=1, account="user:dora")),
    ):
        handle_set_pset_values(
            uow,
            SetPsetValues(
                actor="user:dora", source="test", scope=SCOPE, stream_id=stream_id,
                expected_version=version, pset="xref", layer="standard", values=values,
            ),
        )  # fmt: skip
    return stream_id


def raise_record(world: mw.World, key: str, record_type: str) -> tuple[str, int]:
    with open_uow(world.db) as uow:
        made = create_module_record(
            uow,
            Command(actor="user:dora", source="test", scope=SCOPE),
            record_type=record_type,
            title=key,
            key=key,
        )
        fill_subjects(uow.conn(), [made.stream_id])
    return made.stream_id, made.version


def navigation_on(world: mw.World, people: tuple[str, ...] = ("uma", "dora", "ada")) -> None:
    put(world, "viewer.origin", VIEWER_ORIGIN, "company")
    put(world, "viewer.pane.allowed", True, "company")
    put(world, "viewer.pane.enabled", True, f"project:{PROJECT}")
    put(world, "viewer.navigation.enabled", True, f"project:{PROJECT}")
    for name in people:
        put(world, "ui.web.viewer_pane", True, f"user:{name}")
        put(world, "ui.web.viewer_navigation", True, f"user:{name}")


@dataclass
class Rig:
    h: Harness
    world: mw.World
    tokens: dict[str, str]
    model: str
    scope: str  # the id of the model's scope (the L2 scope), not the project scope
    empty: str
    secret: str
    open_punch: str
    open_insp: str
    hidden_rfi: str

    @property
    def here(self) -> str:
        return f"tlf:1/m/{self.model}@~?s={self.scope}"

    def api(self, who: str, fragment: str | None = None, **params: Any) -> Any:
        client = self.h.client_for(None)
        client.headers.update({"Authorization": f"Bearer {self.tokens[who]}"})
        want = {"fragment": fragment if fragment is not None else self.here, **params}
        return client.get(PATH, params=want)

    def reads(self, who: str, *, key: bytes | None = KEY) -> WebReadClient:
        """A ``WebReadClient`` built as a request builds it: inside the viewer of ``who``."""
        ctx = self.h.app.state.ctx
        principal = ctx.resolver.resolve(self.tokens[who])
        assert principal is not None, who
        with cf.use_viewer(cf.viewer_for(principal)):
            return WebReadClient(ctx, principal, referrers_key=key)


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Rig]:
    root = tmp_path / "referrers-web"
    root.mkdir()
    h = Harness.build(root)
    try:
        world = mw.World(h.target or h.db)
        dw = DocumentsWorld(world.db, tmp_path / "objects")
        with cf.system_view():
            for number in ("DOC-0001", "DOC-0002"):
                dw.create_revision(number)
                dw.attach(number, "A")
                dw.issue(number, "A")
        model = world.stored(title="Plant")
        empty = world.register(title="Empty")
        secret = world.stored("dora", world.secret_doc, "Secret")
        scope = str(
            world.call(
                "dora", "AddScope", model_id=model, title="L2", storage="stored",
                document_id=world.open_doc,
            ).stream_id
        )  # fmt: skip
        punch = put_xref(
            world, raise_record(world, "K-1", "quality.PunchItem"),
            kind="model", document_id=model, scope_id=scope, location_text="Level 2",
        )  # fmt: skip
        insp = put_xref(
            world, raise_record(world, "K-2", "quality.Inspection"),
            kind="model", document_id=model, scope_id=scope,
        )  # fmt: skip
        corr = CorrWorld(world.db)
        raised = corr.raise_technical()
        made = corr.set_class(raised.stream_id, "restricted")
        rfi = put_xref(
            world, (raised.stream_id, made.version), kind="model", document_id=model,
            scope_id=scope,
        )  # fmt: skip
        navigation_on(world)
        bot_id = world.scalar("SELECT account_id FROM cur_account WHERE username = :u", u="bot")
        with h.backend(False) as uow:
            _, bot_token = accounts.issue_agent_token(
                uow,
                account_id=str(bot_id),
                label="referrers-web",
                expires_at=datetime.now(UTC) + timedelta(days=1),
                by="svc:test",
            )
        tokens = {
            name: sessions.sign_in(h.backend, username=name, password=mw.PASSWORD)[1]
            for name in ("ada", "uma", "dora")
        }
        tokens["bot"] = bot_token
        h.app.state.referrers_cursor_key = KEY  # what ``tl_web.app.mount`` does
        yield Rig(h, world, tokens, model, scope, empty, secret, punch, insp, rfi)
    finally:
        with suppress(AttributeError, KeyError):
            del h.app.state.referrers_cursor_key
        h.close()


def without_word(monkeypatch: pytest.MonkeyPatch, *actors: str) -> None:
    """These accounts hold no module word they could derive from their account roles."""
    real = module_roles._derived  # pyright: ignore[reportPrivateUsage]

    def derived(table: Any, holder: Any, module: str) -> frozenset[str]:
        return frozenset() if holder.actor in actors else real(table, holder, module)

    monkeypatch.setattr(module_roles, "_derived", derived)


def refusal(read: Any, *args: Any) -> tuple[type[BaseException], str]:
    with pytest.raises(Exception) as caught:
        read(*args)
    return type(caught.value), str(caught.value)


# --- navigation on, key set: the client's body is the route's body ---------------------------


@pytest.mark.parametrize("who", ["ada", "uma", "dora"])
def test_the_body_equals_the_json_route_for_a_model_with_records(rig: Rig, who: str) -> None:
    body = rig.reads(who).referrers(PROJECT, rig.here)
    sent = rig.api(who)
    assert sent.status_code == 200, sent.text
    assert body.model_dump(mode="json") == sent.json()
    assert {r.record_id for r in body.rows} >= {rig.open_punch, rig.open_insp}
    assert body.next_cursor is None and body.message is None


def test_a_model_with_no_record_answers_the_one_empty_text(rig: Rig) -> None:
    fragment = f"tlf:1/m/{rig.empty}@~?e={G1}"
    body = rig.reads("ada").referrers(PROJECT, fragment)
    sent = rig.api("ada", fragment)
    assert sent.status_code == 200, sent.text
    assert body.model_dump(mode="json") == sent.json()
    assert body.rows == [] and body.message == REFERRERS_NONE


# --- the refusals: navigation off, the agent, hidden, missing, another project, malformed ------


def test_navigation_off_and_the_agent_are_the_one_refusal_of_the_route(rig: Rig) -> None:
    for name in ("uma", "dora", "ada"):
        put(rig.world, "ui.web.viewer_navigation", False, f"user:{name}")
    for who in ("uma", "dora", "ada", "bot"):
        with pytest.raises(FragmentNotAvailable) as caught:
            rig.reads(who).referrers(PROJECT, rig.here)
        assert type(caught.value) is FragmentNotAvailable
        sent = rig.api(who)
        assert sent.status_code == 404 and sent.json() == REFUSED_BODY, who


def test_hidden_missing_and_another_project_raise_the_same_and_the_route_404s(rig: Rig) -> None:
    fragments = {
        "hidden": f"tlf:1/m/{rig.secret}@~?e={G1}",
        "missing": f"tlf:1/m/{MISSING}@~?e={G1}",
    }
    reader = rig.reads("uma")
    seen = {name: refusal(reader.referrers, PROJECT, f) for name, f in fragments.items()}
    assert seen["hidden"] == seen["missing"]
    assert seen["hidden"][0] is FragmentNotAvailable
    for fragment in fragments.values():
        sent = rig.api("uma", fragment)
        assert sent.status_code == 404 and sent.json() == REFUSED_BODY
    # a model of another project: the reader asks for a project the model is not on
    other = refusal(rig.reads("ada").referrers, "P999", rig.here)
    assert other[0] is FragmentNotAvailable, other
    client = rig.h.client_for(None)
    client.headers.update({"Authorization": f"Bearer {rig.tokens['ada']}"})
    sent = client.get("/projects/P999/locations/records", params={"fragment": rig.here})
    assert sent.status_code == 404 and sent.json() == REFUSED_BODY


def test_a_garbage_fragment_raises_fragment_malformed_and_the_route_422s(rig: Rig) -> None:
    with pytest.raises(FragmentMalformed) as caught:
        rig.reads("uma").referrers(PROJECT, "garbage")
    assert isinstance(caught.value, FragmentNotAvailable)
    for who in ("uma", "ada", "bot"):
        sent = rig.api(who, "garbage")
        assert sent.status_code == 422 and sent.json() == MALFORMED_BODY, who


# --- the key, the word, the cursor -----------------------------------------------------------


def test_no_key_is_locator_unavailable_and_nothing_is_read_first(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[Any] = []

    def counting(*args: Any, **kwargs: Any) -> Any:
        calls.append(args)
        return models_referrers(*args, **kwargs)

    monkeypatch.setattr("tl_api.routes.locations.referrers", counting)
    for fragment in (rig.here, "garbage"):
        with pytest.raises(LocatorUnavailable):
            rig.reads("uma", key=None).referrers(PROJECT, fragment)
    assert calls == []


def test_a_reader_without_the_models_view_word_is_forbidden(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert rig.reads("uma").referrers(PROJECT, rig.here).rows
    without_word(monkeypatch, "user:uma")
    with pytest.raises(ForbiddenError):
        rig.reads("uma").referrers(PROJECT, rig.here)


def test_a_cursor_from_page_one_opens_page_two_and_a_changed_fragment_is_bad(rig: Rig) -> None:
    template = rig.open_punch
    with open_uow(rig.world.db) as uow:
        conn = uow.conn()
        row = dict(
            conn.execute(text("SELECT * FROM cur_core_record WHERE id = :i"), {"i": template})
            .mappings()
            .one()
        )
        base = row["created_at"]
        base = base if isinstance(base, datetime) else datetime.fromisoformat(str(base))
        columns = ", ".join(c for c in row if c not in ("id", "key", "created_at"))
        conn.execute(
            text(
                f"INSERT INTO cur_core_record (id, key, created_at, {columns}) "  # noqa: S608
                f"SELECT :id, :key, :created, {columns} FROM cur_core_record WHERE id = :tpl"
            ),
            [
                {
                    "id": f"01JF{n:022d}",
                    "key": f"F-{n:05d}",
                    "created": (base + timedelta(hours=1, seconds=n)).isoformat(),
                    "tpl": template,
                }
                for n in range(60)
            ],
        )
        fill_subjects(conn, [f"01JF{n:022d}" for n in range(60)])
    reader = rig.reads("uma")
    first = reader.referrers(PROJECT, rig.here)
    assert len(first.rows) == 50 and first.next_cursor is not None
    second = reader.referrers(PROJECT, rig.here, first.next_cursor)
    assert second.next_cursor is None
    assert rig.api("uma", cursor=first.next_cursor).status_code == 200
    other_fragment = f"tlf:1/m/{rig.model}@~?e={G1}"
    with pytest.raises(BadCursor):
        reader.referrers(PROJECT, other_fragment, first.next_cursor)
    assert rig.api("uma", other_fragment, cursor=first.next_cursor).status_code == 400
