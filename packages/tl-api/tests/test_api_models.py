"""The Models read routes (P2-VP2-T10): the list of a project's models and one model with its
revisions and scopes.

The ledger is built by the Models test world (``tl_testkit.models.world``, imported the way
``test_api_qr.py`` imports its world). Readers: a person with no clearance (``uma``), a document
controller (``dora``), a company admin (``ada``) and the agent token ``bot``. The agent is decided
by the word ``models.view`` before any read (P2-MOD2 S5). A hidden, unknown, other-project or
malformed model answers the same 404; no body carries a total, a count or a next page.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from tl_core import confidentiality as cf
from tl_core.auth import accounts, module_roles, sessions
from tl_mod_models import views
from tl_mod_models.notice import EXTERNAL_NOTICE
from tl_testkit.api.harness import Harness
from tl_testkit.models import world as mw

PASSWORD = "correct horse battery"
PROJECT = "P123"
SCOPE = f"project:{PROJECT}"
LIST = "/models"
NOT_FOUND_CODE = "record_not_found"
FORBIDDEN_STATUS = 403


class Seeded:
    """The ids and tokens the tests read by."""

    def __init__(self, h: Harness, world: Any) -> None:
        self.h = h
        self.world = world
        self.ids: dict[str, str] = {}
        self.tokens: dict[str, str] = {}


class Rig:
    def __init__(self, seeded: Seeded) -> None:
        self.s = seeded
        self.h = seeded.h

    def client(self, who: str | None) -> Any:
        client = self.h.client_for(None)
        if who is not None:
            client.headers.update({"Authorization": f"Bearer {self.s.tokens[who]}"})
        return client

    def get(self, who: str | None, path: str, **params: Any) -> Any:
        return self.client(who).get(path, params=params)

    def list(self, who: str | None, **params: Any) -> Any:
        return self.get(who, LIST, project=PROJECT, **params)

    def detail(self, who: str | None, model_id: str, project: str = PROJECT) -> Any:
        return self.get(who, f"{LIST}/{model_id}", project=project)

    def ids_of(self, who: str, **params: Any) -> list[str]:
        response = self.list(who, **params)
        assert response.status_code == 200, response.text
        return [row["id"] for row in response.json()]


def seed(h: Harness) -> Seeded:
    target = h.target or h.db
    world = mw.World(target)
    s = Seeded(h, world)
    ids = s.ids
    ids["open"] = world.stored("dora", doc=world.open_doc, title="Open pump model")
    ids["secret"] = world.stored("dora", doc=world.secret_doc, title="Secret plant model")
    ids["external"] = world.register("dora", "External unit")
    world.call("dora", "AddModelRevision", model_id=ids["external"], locator=mw.ELSEWHERE)
    ids["retired"] = world.register("dora", "Old unit")
    world.call("rob", "RetireModel", model_id=ids["retired"], reason="superseded")
    ids["other"] = str(
        world.call(
            "dora",
            "RegisterModel",
            scope=mw.OTHER_SCOPE,
            title="Elsewhere",
            storage="external",
            locator=mw.LOCATOR,
        ).stream_id
    )
    # a scope of the external model that names the restricted document: hidden from uma
    ids["hidden_scope"] = str(
        world.call(
            "dora",
            "AddScope",
            model_id=ids["external"],
            title="Hidden sheet",
            storage="stored",
            document_id=world.secret_doc,
        ).stream_id
    )
    ids["open_scope"] = str(
        world.call(
            "dora",
            "AddScope",
            model_id=ids["external"],
            title="Open sheet",
            storage="external",
            locator=mw.ELSEWHERE,
        ).stream_id
    )

    bot_id = world.scalar("SELECT account_id FROM cur_account WHERE username = :u", u="bot")
    with h.backend(False) as uow:
        _, bot_token = accounts.issue_agent_token(
            uow,
            account_id=str(bot_id),
            label="models",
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
def rig(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Rig]:
    h = Harness.build(tmp_path_factory.mktemp("api-models"))
    try:
        yield Rig(seed(h))
    finally:
        h.close()


def _visible_to(rig: Rig, who: str, **kwargs: Any) -> list[str]:
    """What the views give this reader (the same viewer the route sets from the principal)."""
    with rig.h.backend(True) as uow:
        conn = uow.conn()
        viewer = cf.viewer_for_actor(conn, f"user:{who}")
        return [r.id for r in views.list_models(conn, SCOPE, viewer=viewer, **kwargs)]


# --- the routes and their readers ----------------------------------------------------------------


def test_the_two_routes_are_registered_once(rig: Rig) -> None:
    doc = rig.h.app.openapi()
    assert doc["paths"][LIST]["get"]["operationId"] == "models_list"
    assert doc["paths"][f"{LIST}/{{model_id}}"]["get"]["operationId"] == "models_get"
    ops = [
        op["operationId"]
        for path in doc["paths"].values()
        for op in path.values()
        if isinstance(op, dict) and "operationId" in op
    ]
    assert ops.count("models_list") == 1 and ops.count("models_get") == 1


def test_an_agent_holding_the_word_reads_as_the_lowest_clearance(rig: Rig) -> None:
    """P2-MOD2 S5 (owner principle 2026-12-11): the route action is an agent action and the word
    ``models.view`` decides; an agent reads what a person with no clearance reads."""
    ids = rig.s.ids
    listed = rig.ids_of("bot")
    assert set(listed) == set(rig.ids_of("uma")) and ids["secret"] not in listed
    assert rig.detail("bot", ids["open"]).status_code == 200
    hidden, missing = rig.detail("bot", ids["secret"]), rig.detail("bot", "NO-SUCH-ID")
    assert hidden.status_code == missing.status_code == 404
    assert hidden.json() == missing.json() and hidden.json()["error"] == NOT_FOUND_CODE


def test_an_agent_without_the_word_is_refused_before_any_read(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("a view ran for an agent without the word")

    real = module_roles._derived  # pyright: ignore[reportPrivateUsage]

    def derived(table: Any, holder: Any, module: str) -> frozenset[str]:
        return frozenset() if holder.actor == "agent:bot" else real(table, holder, module)

    monkeypatch.setattr(module_roles, "_derived", derived)
    monkeypatch.setattr(views, "list_models", refuse)
    monkeypatch.setattr(views, "get_model", refuse)
    assert rig.list("bot").status_code == FORBIDDEN_STATUS
    assert rig.detail("bot", rig.s.ids["open"]).status_code == FORBIDDEN_STATUS
    monkeypatch.undo()
    assert rig.list("bot").status_code == 200


@pytest.mark.parametrize("who", ["uma", "dora", "ada"])
def test_each_reader_gets_what_the_views_give_that_viewer(rig: Rig, who: str) -> None:
    assert rig.ids_of(who) == _visible_to(rig, who)


def test_a_person_with_no_clearance_never_sees_the_restricted_model(rig: Rig) -> None:
    ids = rig.s.ids
    assert set(rig.ids_of("uma")) == {ids["open"], ids["external"], ids["retired"]}
    assert set(rig.ids_of("dora")) == {ids["open"], ids["secret"], ids["external"], ids["retired"]}


def test_the_other_project_is_not_listed(rig: Rig) -> None:
    for who in ("uma", "dora", "ada"):
        assert rig.s.ids["other"] not in rig.ids_of(who)


# --- hidden equals missing -----------------------------------------------------------------------


def test_a_hidden_model_answers_as_a_missing_one_byte_for_byte(rig: Rig) -> None:
    hidden = rig.detail("uma", rig.s.ids["secret"])
    unknown = rig.detail("uma", "MOD-NOT-A-MODEL")
    other = rig.detail("uma", rig.s.ids["other"])
    malformed = rig.detail("uma", "not an id!")
    for response in (hidden, unknown, other, malformed):
        assert response.status_code == 404
        assert response.json()["error"] == NOT_FOUND_CODE
    assert hidden.content == unknown.content == other.content == malformed.content
    assert hidden.headers == unknown.headers == other.headers == malformed.headers
    assert rig.s.ids["secret"] not in hidden.text


def test_a_hidden_after_is_the_same_empty_page_as_an_unknown_one(rig: Rig) -> None:
    hidden_after = rig.ids_of("uma", after=rig.s.ids["secret"])
    unknown_after = rig.ids_of("uma", after="MOD-NOT-A-MODEL")
    assert hidden_after == unknown_after == []


def test_the_list_never_names_a_hidden_model(rig: Rig) -> None:
    response = rig.list("uma")
    assert rig.s.ids["secret"] not in response.text


# --- paging, filters and shape -------------------------------------------------------------------


def test_the_filter_runs_before_the_limit(rig: Rig) -> None:
    page = rig.ids_of("uma", limit=1)
    assert len(page) == 1 and page[0] != rig.s.ids["secret"]


def test_keyset_paging_walks_every_visible_model_once(rig: Rig) -> None:
    walked: list[str] = []
    after: str | None = None
    while True:
        params: dict[str, Any] = {"limit": 1}
        if after is not None:
            params["after"] = after
        page = rig.ids_of("dora", **params)
        if not page:
            break
        walked.extend(page)
        after = page[-1]
    assert sorted(walked) == sorted(rig.ids_of("dora", limit=200))
    assert len(walked) == len(set(walked))


def test_status_and_storage_narrow_the_list(rig: Rig) -> None:
    ids = rig.s.ids
    assert rig.ids_of("dora", status="retired") == [ids["retired"]]
    assert set(rig.ids_of("dora", storage="external")) == {ids["external"], ids["retired"]}
    assert set(rig.ids_of("dora", storage="stored")) == {ids["open"], ids["secret"]}


def test_no_body_carries_a_total_a_count_or_a_next_page(rig: Rig) -> None:
    listed = rig.list("dora")
    assert isinstance(listed.json(), list)
    detail = rig.detail("dora", rig.s.ids["external"]).json()
    assert set(detail) == {"model", "revisions", "scopes"}
    for row in [*listed.json(), detail["model"]]:
        assert not {"total", "count", "next"} & set(row)


# --- the notice and the detail -------------------------------------------------------------------


def test_the_external_model_carries_the_notice_and_a_stored_one_does_not(rig: Rig) -> None:
    ids = rig.s.ids
    rows = {row["id"]: row for row in rig.list("dora").json()}
    assert rows[ids["external"]]["notice"] == EXTERNAL_NOTICE
    assert rows[ids["open"]]["notice"] is None
    detail = rig.detail("dora", ids["external"]).json()
    assert detail["model"]["notice"] == EXTERNAL_NOTICE
    assert all(rev["notice"] == EXTERNAL_NOTICE for rev in detail["revisions"])
    assert len(detail["revisions"]) == 2


def test_the_detail_lists_scopes_only_as_the_viewer_may_read_them(rig: Rig) -> None:
    ids = rig.s.ids
    uma_scopes = {sc["id"] for sc in rig.detail("uma", ids["external"]).json()["scopes"]}
    dora_scopes = {sc["id"] for sc in rig.detail("dora", ids["external"]).json()["scopes"]}
    assert uma_scopes == {ids["open_scope"]}
    assert dora_scopes == {ids["open_scope"], ids["hidden_scope"]}


def test_a_visible_detail_is_the_model_its_revisions_and_its_scopes(rig: Rig) -> None:
    response = rig.detail("uma", rig.s.ids["open"])
    assert response.status_code == 200
    body = response.json()
    assert body["model"]["id"] == rig.s.ids["open"]
    assert body["model"]["notice"] is None
    assert body["revisions"] == [] and body["scopes"] == []
