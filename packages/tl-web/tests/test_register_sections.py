"""A record's computed tables on the web record page and panel (P2-REGISTER T05). A hook placed in
``tl_mod_scaffold`` stands for a module's, on the scaffold register."""

from __future__ import annotations

import sys
import types
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_adapters.backend import open_backend
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_api.app import create_app
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_core.kit.reads import KitSection
from tl_core.modules import load_modules, use_modules
from tl_testkit.scaffold.scaffold_world import PASSWORD, World

OWN = "http://127.0.0.1"
NAME = "tl_mod_scaffold.fake_sections"
TABLE = KitSection("x", "Computed table", "A note.", ("Step",), (("Fit-up <b>",),))


@pytest.fixture
def site(
    new_db: Callable[[], DbTarget], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, str, str]]:
    target = new_db()
    create_schema(target)
    world = World(target)
    world.people()
    made = world.register()
    with open_uow(target, readonly=True) as uow:
        found = uow.conn().exec_driver_sql(f"SELECT key FROM cur_core_record WHERE id = '{made}'")
        key = str(found.scalar_one())
    fake = types.ModuleType(NAME)
    fake.hook = lambda conn, scope, row: [TABLE]  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, NAME, fake)
    factory = open_backend(target)
    tokens = tmp_path / "tokens.json"
    settings = ApiSettings(db_path=target, tokens_path=tokens)  # type: ignore[arg-type]
    app = create_app(factory, settings=settings, tokens=TokenStore(tokens))
    client = TestClient(app, base_url=OWN, follow_redirects=False)
    answer = client.post(
        "/web/sign-in",
        data={"username": "uma", "password": PASSWORD},
        headers={"Origin": OWN},
    )
    client.headers["Cookie"] = answer.headers["set-cookie"].split(";")[0]
    yield client, made, key
    factory.close()


def pages(site: tuple[TestClient, str, str]) -> list[str]:
    client, made, key = site
    found: list[Any] = []
    for path in (f"records/{made}", f"registers/scaffolds/panel/{key}"):
        page = client.get(f"/web/p/P123/{path}")
        assert page.status_code == 200, path
        found.append(page.text)
    return found


def test_the_table_is_drawn_on_the_page_and_its_text_is_escaped(
    site: tuple[TestClient, str, str],
) -> None:
    hooked = [
        replace(s, detail_sections={"scaffold.Scaffold": f"{NAME}:hook"})
        if s.name == "scaffold"
        else s
        for s in load_modules()
    ]
    with use_modules(hooked):
        record, panel = pages(site)
    assert "Computed table" in record and "A note." in record
    assert "Fit-up &lt;b&gt;" in record and "Fit-up <b>" not in record
    assert "Computed table" not in panel and "Fit-up" not in panel  # the panel asks for none


def test_a_module_without_the_hook_is_drawn_as_before(site: tuple[TestClient, str, str]) -> None:
    for page in pages(site):
        assert "Computed table" not in page
