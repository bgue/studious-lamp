"""P2-KIT-S13 (F5): the create form of a register's command asks the register's own module for the
view word, not the text before the word's first dot."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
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

LOG = "/web/p/P123/registers/scaffolds"
FORM = "/web/p/P123/new/RegisterScaffold"
OWN = "http://127.0.0.1"


@pytest.fixture
def app(tmp_path: Any) -> Iterator[Any]:
    db = tmp_path / "kit.db"
    create_schema(db)
    World(db).people()
    factory = open_backend(db)
    tokens = tmp_path / "tokens.json"
    try:
        yield create_app(
            factory,
            settings=ApiSettings(db_path=db, tokens_path=tokens),
            tokens=TokenStore(tokens),
        )
    finally:
        factory.close()


def signed_in(app: Any, k: Any, name: str) -> tuple[TestClient, dict[str, str]]:
    client = TestClient(app, base_url=OWN, follow_redirects=False)
    answer = client.post(
        "/web/sign-in", data={"username": name, "password": PASSWORD}, headers={"Origin": OWN}
    )
    cookie = answer.headers["set-cookie"].split(";")[0]
    client.headers["Cookie"] = cookie
    return client, {"Origin": OWN, "X-CSRF-Token": k.expected_csrf(cookie.partition("=")[2])}


def with_view_word(word: str) -> list[Any]:
    """Scaffold with ``word`` as its register's view word."""
    found: list[Any] = []
    for spec in load_modules():
        if spec.name == "scaffold":
            assert spec.kit is not None
            first, *rest = spec.kit.records
            kit = replace(spec.kit, records=(replace(first, view_word=word), *rest))
            spec = replace(spec, kit=kit)
        found.append(spec)
    return found


@pytest.mark.parametrize("word", ["user", "scaffold.view"])
@pytest.mark.parametrize("who", ["vera", "uma"])
def test_the_form_and_the_page_answer_alike(app: Any, k: Any, who: str, word: str) -> None:
    person, headers = signed_in(app, k, who)
    with use_modules(with_view_word(word)):
        page = person.get(LOG)
        form = person.post(f"{FORM}/form", data={"variant": ""}, headers=headers)
    assert form.status_code == page.status_code, (who, word, page.status_code, form.status_code)
