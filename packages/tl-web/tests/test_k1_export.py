"""The export mode and word of a register on the web (P2-KIT-K1): no link, and the one 404 page
on the route. ``uma`` is a plain user, ``sue`` holds the controller's words, ``vera`` views only.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_adapters.backend import open_backend
from tl_adapters.db import create_schema
from tl_api.app import create_app
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_core.modules import load_modules, use_modules
from tl_testkit.scaffold.scaffold_world import PASSWORD, World

OWN = "http://127.0.0.1"
LOG = "/web/p/P123/registers/scaffolds"
EXPORT = f"{LOG}/export"
UNKNOWN = "/web/p/P123/registers/nothing/export"
WORD = "scaffold.tag.green"
PEOPLE = ("sue", "uma", "vera")


@dataclass
class Site:
    app: Any
    world: World

    def person(self, name: str) -> TestClient:
        client = TestClient(self.app, base_url=OWN, follow_redirects=False)
        answer = client.post(
            "/web/sign-in",
            data={"username": name, "password": PASSWORD},
            headers={"Origin": OWN},
        )
        client.headers["Cookie"] = answer.headers["set-cookie"].split(";")[0]
        return client


@pytest.fixture
def site(tmp_path: Path) -> Iterator[Site]:
    db = tmp_path / "kit.db"
    create_schema(db)
    world = World(db)
    world.people()
    world.register()
    factory = open_backend(db)
    tokens = tmp_path / "tokens.json"
    app = create_app(
        factory, settings=ApiSettings(db_path=db, tokens_path=tokens), tokens=TokenStore(tokens)
    )
    try:
        yield Site(app, world)
    finally:
        factory.close()


@contextmanager
def scaffold_register(**changes: Any) -> Iterator[None]:
    specs = []
    for spec in load_modules():
        if spec.name == "scaffold":
            assert spec.kit is not None
            first, *rest = spec.kit.records
            spec = replace(spec, kit=replace(spec.kit, records=(replace(first, **changes), *rest)))
        specs.append(spec)
    with use_modules(specs):
        yield


@pytest.mark.parametrize("mode", ["cli", "none"])
@pytest.mark.parametrize("who", PEOPLE)
def test_an_export_that_is_off_has_no_link_and_no_route(site: Site, mode: str, who: str) -> None:
    client = site.person(who)
    assert "Export CSV" in client.get(LOG).text
    with scaffold_register(export=mode):
        page = client.get(LOG)
        assert page.status_code == 200
        assert "Export" not in page.text and "/export" not in page.text
        for query in ("", "?format=jsonl", "?format=xml", "?list=due"):
            got, unknown = client.get(EXPORT + query), client.get(UNKNOWN + query)
            assert got.status_code == unknown.status_code == 404
            assert got.text == unknown.text


@pytest.mark.parametrize("who", PEOPLE)
def test_the_export_links_show_to_a_holder_of_the_export_word(site: Site, who: str) -> None:
    client = site.person(who)
    with scaffold_register(export_word=WORD):
        page = client.get(LOG)
        answer = client.get(EXPORT)
    assert page.status_code == 200
    if who == "sue":
        assert "Export CSV" in page.text and "Export JSONL" in page.text
        assert answer.status_code == 200 and answer.text.startswith("key,")
    else:
        assert "/export" not in page.text
        assert answer.status_code == 404
