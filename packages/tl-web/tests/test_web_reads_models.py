"""The web's Models reads (P2-VP2-T10b): ``WebReadClient.list_models`` and ``get_model`` give what
the JSON routes of T10 give the same reader, and a hidden model answers as a missing one.

The ledger is the Models test world (``tl_testkit.models.world``, imported as
``packages/tl-api/tests/test_api_models.py`` imports it). The web client is built
the way a request builds it: inside the reader's viewer, over the app's ``ApiContext``.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from pydantic_core import to_jsonable_python
from tl_api.errors import body_for
from tl_core import confidentiality as cf
from tl_core.auth import accounts, sessions
from tl_mod_models.notice import EXTERNAL_NOTICE
from tl_testkit.api.harness import Harness
from tl_testkit.models import world as mw
from tl_web.reads import UnsupportedRead, WebReadClient

PROJECT = "P123"
NOT_FOUND = 404
FORBIDDEN = 403


class Seeded:
    """The ids and tokens of the Models world, and the two ways to read it."""

    def __init__(self, h: Harness) -> None:
        self.h = h
        self.ids: dict[str, str] = {}
        self.tokens: dict[str, str] = {}

    def reads(self, who: str) -> WebReadClient:
        """A ``WebReadClient`` built as a request builds it: inside the viewer of ``who``."""
        ctx = self.h.app.state.ctx
        principal = ctx.resolver.resolve(self.tokens[who])
        assert principal is not None, who
        with cf.use_viewer(cf.viewer_for(principal)):
            return WebReadClient(ctx, principal)

    def route(self, who: str, path: str, **params: Any) -> Any:
        """The JSON route's answer to ``who`` (the bearer token of that reader)."""
        client = self.h.client_for(None)
        client.headers.update({"Authorization": f"Bearer {self.tokens[who]}"})
        return client.get(path, params=params)


def seed(h: Harness) -> Seeded:
    target = h.target or h.db
    world = mw.World(target)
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
            label="models-web",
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
    h = Harness.build(tmp_path_factory.mktemp("web-models"))
    try:
        yield seed(h)
    finally:
        h.close()


def as_json(value: Any) -> Any:
    return to_jsonable_python(value)


@pytest.mark.parametrize("who", ["uma", "dora", "ada"])
def test_list_models_equals_the_json_rows_for_each_reader(models: Seeded, who: str) -> None:
    sent = models.route(who, "/models", project=PROJECT)
    assert sent.status_code == 200, sent.text
    assert as_json(models.reads(who).list_models(PROJECT)) == sent.json()


@pytest.mark.parametrize("who", ["uma", "dora", "ada"])
def test_get_model_equals_the_json_detail_for_each_reader(models: Seeded, who: str) -> None:
    for name in ("open", "external", "retired"):
        model_id = models.ids[name]
        sent = models.route(who, f"/models/{model_id}", project=PROJECT)
        assert sent.status_code == 200, sent.text
        assert as_json(models.reads(who).get_model(PROJECT, model_id)) == sent.json()


def test_the_agent_token_reads_what_the_json_route_gives_it_and_no_more(models: Seeded) -> None:
    """P2-MOD2 S5: an agent holding ``models.view`` reads as the lowest clearance, on the route
    and in the web client alike (the same rows; the restricted model is absent)."""
    sent = models.route("bot", "/models", project=PROJECT)
    assert sent.status_code == 200, sent.text
    rows = as_json(models.reads("bot").list_models(PROJECT))
    assert rows == sent.json()
    assert models.ids["secret"] not in [row["id"] for row in rows]
    assert models.ids["open"] in [row["id"] for row in rows]


def test_a_hidden_model_is_absent_from_the_list(models: Seeded) -> None:
    listed = models.reads("uma").list_models(PROJECT)
    assert models.ids["secret"] not in [row.id for row in listed]
    assert models.ids["open"] in [row.id for row in listed]


def test_a_hidden_model_and_an_unknown_one_raise_the_same_error(models: Seeded) -> None:
    client = models.reads("uma")
    errors = []
    for model_id in (models.ids["secret"], "MOD-NOT-A-MODEL"):
        with pytest.raises(Exception) as caught:
            client.get_model(PROJECT, model_id)
        mapped = body_for(caught.value)
        assert mapped is not None and mapped[0] == NOT_FOUND
        errors.append((type(caught.value), str(caught.value).replace(model_id, "M")))
    assert errors[0] == errors[1]
    assert "no such model" in errors[0][1]
    sent = models.route("uma", f"/models/{models.ids['secret']}", project=PROJECT)
    assert sent.status_code == NOT_FOUND


def test_the_external_model_carries_the_notice(models: Seeded) -> None:
    client = models.reads("uma")
    rows = {row.id: row for row in client.list_models(PROJECT)}
    assert rows[models.ids["external"]].notice == EXTERNAL_NOTICE
    detail = client.get_model(PROJECT, models.ids["external"])
    assert detail.model.notice == EXTERNAL_NOTICE
    assert all(rev.notice == EXTERNAL_NOTICE for rev in detail.revisions)


def test_a_name_that_is_not_a_mirror_is_still_unsupported(models: Seeded) -> None:
    client = models.reads("uma")
    for name in ("list_model_scopes", "get_model_revisions"):
        with pytest.raises(UnsupportedRead):
            getattr(client, name)
