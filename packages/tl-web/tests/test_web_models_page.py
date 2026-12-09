"""The web's Models list page (P2-VP2-T11): ``GET /web/p/{project}/models``.

The ledger is the Models module's world (``tl-modules/models/tests/models_world.py``, loaded by
path as ``test_web_reads_models.py`` loads it). The page is checked through the Harness app, which
serves ``/web``; a reader is signed in with ``POST /web/sign-in`` (``Origin`` is the test origin).
"""

from __future__ import annotations

import importlib
import importlib.util
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_core.auth import accounts, sessions
from tl_mod_models.notice import EXTERNAL_NOTICE
from tl_testkit.api.harness import Harness
from tl_web import routers

ROOT = Path(__file__).resolve().parents[3]
WORLD_FILE = ROOT / "packages" / "tl-modules" / "models" / "tests" / "models_world.py"
OWN = "http://127.0.0.1"  # the test origin (conftest.OWN)
PROJECT = "P123"
PAGE = f"/web/p/{PROJECT}/models"
NOT_FOUND = 404
UNAUTHORIZED = 401


def load_world() -> ModuleType:
    """The Models module's ``models_world`` helper, loaded by path (it is not a package)."""
    spec = importlib.util.spec_from_file_location("models_world_web_page", WORLD_FILE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mw = load_world()


@dataclass
class Seeded:
    h: Harness
    ids: dict[str, str] = field(default_factory=dict[str, str])
    tokens: dict[str, str] = field(default_factory=dict[str, str])

    def client(self, who: str | None = None) -> TestClient:
        client = TestClient(self.h.app, base_url=OWN, follow_redirects=False)
        if who is not None:
            client.headers["Cookie"] = f"tl_session={self.tokens[who]}"
        return client

    def page(self, who: str | None, path: str = PAGE) -> Any:
        return self.client(who).get(path)


def seed(h: Harness) -> Seeded:
    world = mw.World(h.target or h.db)
    s = Seeded(h)
    ids = s.ids
    ids["open"] = world.stored("dora", doc=world.open_doc, title="Open pump model")
    ids["secret"] = world.stored("dora", doc=world.secret_doc, title="Secret plant model")
    ids["external"] = world.register("dora", "External unit")
    world.call("dora", "AddModelRevision", model_id=ids["external"], locator=mw.ELSEWHERE)
    ids["retired"] = world.register("dora", "Old unit")
    world.call("rob", "RetireModel", model_id=ids["retired"], reason="superseded")
    # a scope of the external model that names the restricted document: hidden from uma
    world.call(
        "dora",
        "AddScope",
        model_id=ids["external"],
        title="Hidden sheet",
        storage="stored",
        document_id=world.secret_doc,
    )
    bot_id = world.scalar("SELECT account_id FROM cur_account WHERE username = :u", u="bot")
    with h.backend(False) as uow:
        _, bot_token = accounts.issue_agent_token(
            uow,
            account_id=str(bot_id),
            label="models-web-page",
            expires_at=datetime.now(UTC) + timedelta(days=1),
            by="svc:test",
        )
    s.tokens = {
        name: sessions.sign_in(h.backend, username=name, password=mw.PASSWORD)[1]
        for name in ("ada", "uma", "dora")
    }
    s.tokens["bot"] = bot_token
    return s


@pytest.fixture(scope="module")
def models(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Seeded]:
    h = Harness.build(tmp_path_factory.mktemp("web-models-page"))
    try:
        yield seed(h)
    finally:
        h.close()


def test_the_page_is_mounted_once() -> None:
    paths = [getattr(r, "path", "") for router in routers.page_routers() for r in router.routes]
    assert paths.count("/web/p/{project}/models") == 1


def test_signed_in_through_the_form_the_page_answers(models: Seeded) -> None:
    client = models.client()
    sent = client.post(
        "/web/sign-in", data={"username": "uma", "password": mw.PASSWORD}, headers={"Origin": OWN}
    )
    assert sent.status_code == 303
    token = sent.headers.get("set-cookie", "").split(";")[0].partition("=")[2]
    assert token
    page = client.get(PAGE, headers={"Cookie": f"tl_session={token}"})
    assert page.status_code == 200 and "<h1>Models</h1>" in page.text


def test_uma_sees_the_open_and_external_models_not_the_restricted_one(
    models: Seeded,
) -> None:
    body = models.page("uma").text
    assert "Open pump model" in body and "External unit" in body and "Old unit" in body
    for hidden in ("Secret plant model", "Hidden sheet", "Secret"):
        assert hidden not in body
    assert b"Secret plant model" not in models.page("uma").content


def test_ada_sees_every_model(models: Seeded) -> None:
    body = models.page("ada").text
    for title in ("Open pump model", "Secret plant model", "External unit", "Old unit"):
        assert title in body


def test_the_external_row_carries_the_notice_and_a_stored_row_does_not(
    models: Seeded, htmlkit: ModuleType
) -> None:
    doc = htmlkit.parse(models.page("uma").text)
    rows = {doc.cells(tr)[0]: tr for tr in doc.table_rows()}
    external = rows["External unit"].find("span", class_="tl-note")
    assert external is not None and external.text() == EXTERNAL_NOTICE
    assert rows["Open pump model"].find("span", class_="tl-note") is None
    assert doc.cells(rows["External unit"])[1].startswith("External")
    assert doc.cells(rows["Open pump model"])[1:3] == ["Stored", "Active"]
    assert doc.cells(rows["Old unit"])[2] == "Retired"


def test_the_filters_narrow_and_a_bad_value_means_absent(models: Seeded) -> None:
    retired = models.page("uma", f"{PAGE}?status=retired").text
    assert "Old unit" in retired and "Open pump model" not in retired
    stored = models.page("uma", f"{PAGE}?storage=stored").text
    assert "Open pump model" in stored and "External unit" not in stored
    external = models.page("uma", f"{PAGE}?storage=external").text
    assert "External unit" in external and "Open pump model" not in external
    plain = models.page("uma").content
    assert models.page("uma", f"{PAGE}?status=bogus").content == plain
    assert models.page("uma", f"{PAGE}?storage=bogus&status=bogus").content == plain
    assert models.page("uma", f"{PAGE}?storage=bogus&status=retired").content == (
        models.page("uma", f"{PAGE}?status=retired").content
    )


def test_no_rows_says_no_models(models: Seeded) -> None:
    body = models.page("uma", "/web/p/P777/models").text
    assert '<p class="tl-note">No models.</p>' in body
    assert "<table" not in body


def test_an_unknown_project_is_the_same_page_as_another_and_as_a_project_with_no_models(
    models: Seeded,
) -> None:
    unknown = models.page("uma", "/web/p/P777/models").content
    other = models.page("uma", "/web/p/P778/models").content
    known_empty = models.page("uma", "/web/p/P999/models").content  # the world's other project
    assert unknown == other == known_empty


def test_a_malformed_project_is_the_generic_404_page(models: Seeded) -> None:
    bad = models.page("uma", "/web/p/-bad/models")
    assert bad.status_code == NOT_FOUND
    assert bad.content == models.page("uma", "/web/no-such-page-here").content


def test_the_agent_token_behind_the_cookie_is_the_existing_401(models: Seeded) -> None:
    assert models.page("bot").status_code == UNAUTHORIZED


def test_signed_out_is_the_sign_in_bounce(models: Seeded) -> None:
    out = models.page(None)
    assert out.status_code == 303 and out.headers["location"] == "/web/sign-in"


def test_no_id_locator_or_person_name_appears_in_the_body(models: Seeded) -> None:
    body = models.page("ada").text
    for value in [*models.ids.values(), mw.ELSEWHERE, mw.LOCATOR, "dora", "rob", "uma", "ada"]:
        assert value not in body, value


def test_the_list_is_capped_and_says_so(models: Seeded, monkeypatch: pytest.MonkeyPatch) -> None:
    pages = importlib.import_module("tl_web.pages.models")
    monkeypatch.setattr(pages, "LIMIT", 2)
    body = models.page("ada").text
    assert body.count("<tr><td>") == 2
    assert '<p class="tl-note">Showing the first 200 models.</p>' in body
