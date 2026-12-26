"""``GET /records/{record_id}/locations``: the route, its one read function and its errors
(P2-MOD2 S7).

The world is the one of the ``locations_for`` tests: a stored model on a public document, one on a
restricted document, an external model, a stored drawing with a PDF and an external drawing, all
hits of one holder record served by a scripted locator. Readers: a person with no clearance
(``uma``), a document controller (``dora``), a company admin (``ada``), the agent token ``bot`` and
the system viewer (``read_locations`` called directly). The order of the checks is pinned: the
record, then the word ``models.view`` on the record's project, then the read. Nothing is written.
The tests run on every adapter (the parity ``db``).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_api.errors import ERROR_TABLE, body_for, exception_for
from tl_api.routes import locations as route
from tl_api.routes.locations import (
    LocationHitBody,
    LocationsBody,
    OpenLinkBody,
    read_locations,
)
from tl_core import confidentiality as cf
from tl_core.auth import accounts, module_roles, sessions
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.types import Principal, Role
from tl_core.locators import (
    BadCursor,
    DrawingHit,
    FakeLocator,
    Hit,
    LocatorConfigError,
    LocatorUnavailable,
    ModelHit,
    use_locators,
)
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services import queries
from tl_core.services.commands import Command
from tl_core.services.errors import RecordNotFoundError
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.services.records import create_module_record
from tl_core.settings import resolver, service, set_setting
from tl_core.viewer import pane
from tl_mod_documents.testing import DocumentsWorld
from tl_mod_models import locations as models_locations
from tl_mod_models import tools
from tl_mod_models.notice import EXTERNAL_NOTICE
from tl_testkit.api.harness import Harness
from tl_testkit.models import world as mw
from tl_testkit.models.world import FIXTURES, OTHER_SCOPE, SCOPE, World, without_xref_guard
from tl_testkit.subjects import fill_subjects

MISSING = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
PRODUCT = "https://app.example.com"
VIEWER_ORIGIN = "https://viewer.example.org"
REGION = ("0.1", "0.2", "0.5", "0.6")
READERS = ("uma", "dora", "ada", "bot")
MAY_READ_RESTRICTED = {"dora", "ada", "system"}
FORBIDDEN = 403
NOT_FOUND = 404


@pytest.fixture
def harness(parity_harness: Harness) -> Harness:
    """These tests run on every adapter (`just test-parity`): the ledger is the parity `db`."""
    return parity_harness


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


@dataclass
class Rig:
    h: Harness
    world: World
    tokens: dict[str, str]
    record: str  # the holder record the five hits hang on
    other: str  # a public record of the second project
    open_model: str
    secret_model: str
    external: str
    ext_drawing: str
    file_id: str
    hits: dict[str, Hit]

    def get(self, who: str | None, record: str, **params: Any) -> Any:
        client = self.h.client_for(None)
        if who is not None:
            client.headers.update({"Authorization": f"Bearer {self.tokens[who]}"})
        return client.get(f"/records/{record}/locations", params=params)

    def principal(self, name: str) -> Principal:
        account = self.world.scalar(
            "SELECT account_id FROM cur_account WHERE username = :u", u=name
        )
        kind = "agent" if name == "bot" else "person"
        roles: list[Role] = ["admin"] if name == "ada" else ["user"]
        return Principal(
            actor=f"{'agent' if kind == 'agent' else 'user'}:{name}",
            account_id=str(account), kind=kind, roles=roles, via="password",
        )  # fmt: skip

    def change(self) -> tuple[int, int]:
        return self.world.count(), self.world.count("cur_core_record")


def raise_record(world: World, key: str, scope: str = SCOPE) -> tuple[str, int]:
    with open_uow(world.db) as uow:
        made = create_module_record(
            uow,
            Command(actor="user:dora", source="test", scope=scope),
            record_type="quality.PunchItem",
            title=key,
            key=key,
        )
        fill_subjects(uow.conn(), [made.stream_id])
    return made.stream_id, made.version


def put_stale_xref(world: World, record: tuple[str, int], **values: Any) -> str:
    """A value the write guard refuses, written where the guard is not installed."""
    stream_id, version = record
    with without_xref_guard(), open_uow(world.db) as uow:
        handle_set_pset_values(
            uow,
            SetPsetValues(
                actor="user:dora", source="test", scope=SCOPE, stream_id=stream_id,
                expected_version=version, pset="xref", layer="standard", values=values,
            ),
        )  # fmt: skip
    return stream_id


def put(world: World, key: str, value: Any, layer: str) -> None:
    with open_uow(world.db) as uow:
        set_setting(
            uow, key=key, layer=layer, value=value, actor="system:test", source="test",
            reason="test", accept_risk=True,
        )  # fmt: skip


@pytest.fixture
def rig(harness: Harness, tmp_path: Path) -> Iterator[Rig]:
    world = World(harness.target or harness.db)
    dw = DocumentsWorld(world.db, tmp_path / "objects")
    with cf.system_view():
        dw.create_revision("DOC-0001")
        dw.attach("DOC-0001", "A")
        dw.issue("DOC-0001", "A")
        revision = dw.revision("DOC-0001", "A").id
        file_id = str(
            dw.rows("SELECT file_id FROM cur_files WHERE record_id = :r", r=revision)[0]["file_id"]
        )
    open_model = world.stored(title="Open stored")
    secret_model = world.stored(doc=world.secret_doc, title="Secret stored")
    external = world.register(title="External")
    ext_drawing = world.register(title="External drawing set")
    record = raise_record(world, "R-HOLDER")[0]
    other = raise_record(world, "R-OTHER", OTHER_SCOPE)[0]
    drawing = f"tlf:1/d/{world.open_doc}@{revision}?p=2&r={','.join(REGION)}"
    hits: dict[str, Hit] = {
        "open": ModelHit(world.open_doc, open_model, f"tlf:1/m/{open_model}@~", "Open", None, "t"),
        "secret": ModelHit(
            world.secret_doc, secret_model, f"tlf:1/m/{secret_model}@~", "Secret", None, "t"
        ),
        "external": ModelHit(external, external, f"tlf:1/m/{external}@~", "Outside", None, "t"),
        "pdf": DrawingHit(world.open_doc, drawing, "Sheet", None, "t"),
        "ext_drawing": DrawingHit(ext_drawing, f"tlf:1/d/{ext_drawing}@~?p=1", "Set", None, "t"),
    }
    bot_id = world.scalar("SELECT account_id FROM cur_account WHERE username = :u", u="bot")
    with harness.backend(False) as uow:
        _, bot_token = accounts.issue_agent_token(
            uow,
            account_id=str(bot_id),
            label="locations",
            expires_at=datetime.now(UTC) + timedelta(days=1),
            by="svc:test",
        )
    tokens = {
        name: sessions.sign_in(harness.backend, username=name, password=mw.PASSWORD)[1]
        for name in ("ada", "uma", "dora")
    }
    tokens["bot"] = bot_token
    yield Rig(
        harness, world, tokens, record, other, open_model, secret_model, external, ext_drawing,
        file_id, hits,
    )  # fmt: skip


@pytest.fixture
def scripted(rig: Rig, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """``TL_LOCATOR=fake`` over the five hits of the holder record."""
    monkeypatch.setenv("TL_LOCATOR", "fake")
    fake = FakeLocator.from_hits({rig.record: list(rig.hits.values())}, index_as_of="2026-12-01")
    with use_locators({"fake": lambda conn: fake}):
        yield


def labels(response: Any) -> set[str]:
    return {h["label"] for h in response.json()["hits"]}


def by_label(response: Any) -> dict[str, dict[str, Any]]:
    return {h["label"]: h for h in response.json()["hits"]}


def without_word(monkeypatch: pytest.MonkeyPatch, *actors: str) -> None:
    """These accounts hold no module word they could derive from their account roles."""
    real = module_roles._derived  # pyright: ignore[reportPrivateUsage]

    def derived(table: Any, holder: Any, module: str) -> frozenset[str]:
        return frozenset() if holder.actor in actors else real(table, holder, module)

    monkeypatch.setattr(module_roles, "_derived", derived)


# --- five readers ----------------------------------------------------------------------------


@pytest.mark.parametrize("who", READERS)
def test_each_reader_gets_exactly_the_hits_they_may_read(
    rig: Rig, scripted: None, who: str
) -> None:
    response = rig.get(who, rig.record)
    assert response.status_code == 200, response.text
    wanted = {"Open", "Outside", "Sheet", "Set"} | (
        {"Secret"} if who in MAY_READ_RESTRICTED else set()
    )
    assert labels(response) == wanted
    body = response.json()
    assert body["offered"] is True and body["index_as_of"] == "2026-12-01"
    assert body["next_cursor"] is None
    hits = by_label(response)
    assert hits["Outside"]["notice"] == EXTERNAL_NOTICE and hits["Set"]["notice"] == EXTERNAL_NOTICE
    assert hits["Open"]["notice"] is None and hits["Sheet"]["notice"] is None
    assert hits["Sheet"]["open"] == {
        "kind": "pdf",
        "url": f"/web/p/P123/files/{rig.file_id}/view?page=2&box=0.1,0.2,0.5,0.6",
    }
    assert hits["Open"]["open"]["kind"] == "none"  # the pane is off
    assert hits["Open"] == {
        "kind": "model", "fragment": f"tlf:1/m/{rig.open_model}@~", "label": "Open",
        "confidence": None, "matched_on": "t", "notice": None,
        "open": {"kind": "none", "url": None},
    }  # fmt: skip


def test_the_system_viewer_reads_every_hit_through_the_same_function(
    rig: Rig, scripted: None
) -> None:
    with cf.system_view(), rig.h.backend(True) as uow:
        body = read_locations(uow, rig.principal("ada"), rig.record, (), 20, None)
    assert {h.label for h in body.hits} == {"Open", "Secret", "Outside", "Sheet", "Set"}
    assert isinstance(body, LocationsBody)
    assert all(
        isinstance(h, LocationHitBody) and isinstance(h.open, OpenLinkBody) for h in body.hits
    )
    assert rig.get("ada", rig.record).json() == body.model_dump(mode="json")


def test_an_agent_has_no_pane_link_and_a_person_has(rig: Rig, scripted: None) -> None:
    put(rig.world, "viewer.origin", VIEWER_ORIGIN, "company")
    put(rig.world, "viewer.pane.allowed", True, "company")
    put(rig.world, "viewer.pane.enabled", True, "project:P123")
    person = by_label(rig.get("uma", rig.record))
    agent = by_label(rig.get("bot", rig.record))
    assert {person[n]["open"]["kind"] for n in ("Open", "Outside", "Set")} == {"pane"}
    assert {agent[n]["open"]["kind"] for n in ("Open", "Outside", "Set")} == {"none"}
    assert person["Sheet"]["open"]["kind"] == agent["Sheet"]["open"]["kind"] == "pdf"


def test_the_function_is_given_the_person_of_a_person_and_none_for_an_agent(
    rig: Rig, scripted: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[tuple[str, Any, bool]] = []
    real = models_locations.locations_for

    def spy(uow: Any, viewer: Any, person: Any, *rest: Any) -> Any:
        asked.append((viewer.actor, person, viewer.system))
        return real(uow, viewer, person, *rest)

    monkeypatch.setattr("tl_api.routes.locations.locations_for", spy)
    for who in ("uma", "dora", "ada", "bot"):
        assert rig.get(who, rig.record).status_code == 200
    assert asked == [
        ("user:uma", "user:uma", False),
        ("user:dora", "user:dora", False),
        ("user:ada", "user:ada", False),
        ("agent:bot", None, False),
    ]


def test_an_agent_needs_the_word_for_a_200(
    rig: Rig, scripted: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert rig.get("bot", rig.record).status_code == 200
    without_word(monkeypatch, "agent:bot")
    refused = rig.get("bot", rig.record)
    assert refused.status_code == FORBIDDEN and refused.json()["error"] == "forbidden"
    assert refused.json()["message"] == (
        "models.view needs the read access word for models on project:P123"
    )
    monkeypatch.undo()
    assert rig.get("bot", rig.record).status_code == 200


def test_kinds_narrow_the_answer_and_empty_means_both(rig: Rig, scripted: None) -> None:
    assert labels(rig.get("uma", rig.record, kinds="model")) == {"Open", "Outside"}
    assert labels(rig.get("uma", rig.record, kinds="drawing")) == {"Sheet", "Set"}
    both = rig.get("uma", rig.record, kinds=["model", "drawing"])
    assert labels(both) == labels(rig.get("uma", rig.record))
    assert rig.get("uma", rig.record, kinds="plan").status_code == 422


def test_limit_pages_with_a_cursor_and_no_count(rig: Rig, scripted: None) -> None:
    first = rig.get("dora", rig.record, limit=2).json()
    assert len(first["hits"]) == 2 and first["next_cursor"] is not None
    seen = [h["label"] for h in first["hits"]]
    cursor = first["next_cursor"]
    while cursor is not None:
        page = rig.get("dora", rig.record, limit=2, cursor=cursor).json()
        seen += [h["label"] for h in page["hits"]]
        cursor = page["next_cursor"]
    assert sorted(seen) == ["Open", "Outside", "Secret", "Set", "Sheet"]
    for key in ("total", "count", "has_more"):
        assert key not in first


# --- the twin: hidden is missing --------------------------------------------------------------


def whole(response: Any) -> tuple[int, tuple[Any, ...], bytes]:
    """Status, the headers that matter, and the body bytes."""
    keep = ("content-type", "content-length", "retry-after", "www-authenticate", "cache-control")
    return (
        response.status_code,
        tuple(sorted((k, v) for k, v in response.headers.items() if k in keep)),
        response.content,
    )


@pytest.mark.parametrize("who", ["uma", "bot"])
def test_no_xref_a_hidden_model_a_missing_model_and_all_hidden_are_one_answer(
    rig: Rig, who: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TL_LOCATOR", "xref")
    plain = raise_record(rig.world, "K-PLAIN")[0]
    hidden = put_stale_xref(
        rig.world, raise_record(rig.world, "K-H"), kind="model", document_id=rig.secret_model
    )
    missing = put_stale_xref(
        rig.world, raise_record(rig.world, "K-M"), kind="model", document_id=MISSING
    )
    drawing = put_stale_xref(
        rig.world,
        raise_record(rig.world, "K-D"),
        kind="drawing",
        document_id=rig.world.secret_doc,
        page=1,
    )
    answers = [whole(rig.get(who, r)) for r in (plain, hidden, missing, drawing)]
    assert answers[0][0] == 200
    assert json.loads(answers[0][2]) == {
        "hits": [], "next_cursor": None, "index_as_of": None, "offered": True,
    }  # fmt: skip
    assert answers[1] == answers[2] == answers[3] == answers[0]
    # the control: the reader who may read the model sees the hit
    shown = rig.get("dora", hidden)
    assert [h["kind"] for h in shown.json()["hits"]] == ["model"]


@pytest.mark.parametrize("who", ["uma", "bot", "nobody"])
def test_a_hidden_record_and_a_missing_id_answer_one_404_for_every_reader(
    rig: Rig, scripted: None, who: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    if who == "nobody":  # a reader who lacks the word is told no more than one who has it
        without_word(monkeypatch, "user:uma")
        who = "uma"
    answers = []
    for record in (rig.world.secret_doc, MISSING):
        response = rig.get(who, record)
        assert response.status_code == NOT_FOUND
        answers.append(
            (
                response.status_code,
                tuple(sorted(response.headers.items())),
                response.content.replace(record.encode(), b"<id>"),
            )
        )
    assert answers[0][0] == answers[1][0]
    assert answers[0][2] == answers[1][2] and b"record_not_found" in answers[0][2]
    assert [h for h in answers[0][1] if h[0] != "content-length"] == [
        h for h in answers[1][1] if h[0] != "content-length"
    ]
    # the control: it exists, and a reader who may read it gets the answer
    assert rig.get("dora", rig.world.secret_doc).status_code == 200


# --- the order of checks ----------------------------------------------------------------------


def test_without_the_word_a_hidden_record_is_404_and_a_visible_one_403(
    rig: Rig, scripted: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    without_word(monkeypatch, "user:uma")
    assert rig.get("uma", rig.world.secret_doc).status_code == NOT_FOUND
    assert rig.get("uma", MISSING).status_code == NOT_FOUND
    visible = rig.get("uma", rig.record)
    assert visible.status_code == FORBIDDEN and visible.json()["error"] == "forbidden"
    monkeypatch.undo()  # with the word granted the visible one is 200
    assert rig.get("uma", rig.record).status_code == 200


def test_a_refused_reader_causes_no_read(
    rig: Rig, scripted: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("a read ran for a reader without the word")

    without_word(monkeypatch, "user:uma")
    monkeypatch.setattr("tl_api.routes.locations.locations_for", refuse)
    assert rig.get("uma", rig.record).status_code == FORBIDDEN


def test_the_record_is_read_before_the_word_is_asked(
    rig: Rig, scripted: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    order: list[str] = []
    real_record, real_word = queries.get_record_by_id, module_roles.require_word

    def record(*args: Any, **kwargs: Any) -> Any:
        order.append("record")
        return real_record(*args, **kwargs)

    def word(*args: Any, **kwargs: Any) -> Any:
        order.append("word")
        return real_word(*args, **kwargs)

    monkeypatch.setattr(queries, "get_record_by_id", record)
    monkeypatch.setattr("tl_api.routes.locations.require_word", word)
    assert rig.get("uma", rig.record).status_code == 200
    assert order == ["record", "word"]
    order.clear()
    assert rig.get("uma", MISSING).status_code == NOT_FOUND
    assert order == ["record"]  # a missing record never reaches the word


def test_the_word_is_asked_for_the_project_of_the_records_scope(
    rig: Rig, scripted: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``uma`` holds a grant on P123 only: the record of P999 is refused (asked there)."""
    without_word(monkeypatch, "user:uma")
    uma = rig.world.scalar("SELECT account_id FROM cur_account WHERE username = :u", u="uma")
    with open_uow(rig.world.db) as uow:
        grant_module_role(
            uow,
            GrantModuleRole(
                actor="user:ada", source="test", account_id=str(uma), project=SCOPE,
                module="models", role="viewer", reason="test",
            ),
        )  # fmt: skip
    assert rig.get("uma", rig.record).status_code == 200
    refused = rig.get("uma", rig.other)
    assert refused.status_code == FORBIDDEN
    assert refused.json()["message"].endswith("on project:P999")
    with open_uow(rig.world.db) as uow:
        grant_module_role(
            uow,
            GrantModuleRole(
                actor="user:ada", source="test", account_id=str(uma), project=OTHER_SCOPE,
                module="models", role="viewer", reason="test",
            ),
        )  # fmt: skip
    assert rig.get("uma", rig.other).status_code == 200


def test_a_record_of_a_scope_that_is_not_a_project_is_refused_the_same_way(
    rig: Rig, scripted: None
) -> None:
    company = raise_record(rig.world, "R-COMPANY", "company")[0]
    for who in ("uma", "dora", "bot"):
        refused = rig.get(who, company)
        assert refused.status_code == FORBIDDEN and refused.json()["error"] == "forbidden", who
        assert "models.view needs the read access word" in refused.json()["message"]


# --- cursors, limits, kinds, and the locator that cannot answer ------------------------------


def test_a_bad_cursor_is_400_and_a_cursor_of_another_record_is_too(
    rig: Rig, scripted: None
) -> None:
    for bad in ("garbage", "o1", "A" * 40):
        response = rig.get("dora", rig.record, cursor=bad)
        assert response.status_code == 400, bad
        assert response.json() == {"error": "bad_cursor", "message": "bad cursor"}
    cursor = rig.get("dora", rig.record, limit=1).json()["next_cursor"]
    assert rig.get("dora", rig.record, limit=1, cursor=cursor).status_code == 200
    again = raise_record(rig.world, "R-SECOND")[0]
    assert rig.get("dora", again, limit=1, cursor=cursor).status_code == 400
    assert rig.get("dora", rig.record, cursor="x" * (route.CURSOR_MAX + 1)).status_code == 422


def test_the_cursor_ceiling_is_the_tools_ceiling() -> None:
    assert route.CURSOR_MAX == tools.CURSOR_MAX


@pytest.mark.parametrize("limit", [0, 51, -1])
def test_a_limit_out_of_bounds_is_422(rig: Rig, scripted: None, limit: int) -> None:
    response = rig.get("uma", rig.record, limit=limit)
    assert response.status_code == 422 and response.json()["error"] == "validation_error"
    assert rig.get("uma", rig.record, limit=50).status_code == 200
    assert rig.get("uma", rig.record, limit=1).status_code == 200


class Failing:
    """A locator that fails with a message no client may read."""

    def locate(self, *args: Any, **kwargs: Any) -> Any:
        raise LocatorUnavailable(7)


def test_a_locator_that_cannot_answer_is_503_with_retry_after_and_no_cause(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TL_LOCATOR", "boom")
    with use_locators({"boom": lambda conn: Failing()}):
        response = rig.get("uma", rig.record)
    assert response.status_code == 503
    assert response.headers["Retry-After"] == "7"
    assert response.json() == {"error": "locator_unavailable", "message": "locator unavailable"}


def test_a_locator_that_is_set_up_wrongly_is_the_same_503_with_thirty_seconds(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TL_LOCATOR", "nosuch")
    unknown = rig.get("uma", rig.record)
    assert unknown.status_code == 503 and unknown.headers["Retry-After"] == "30"
    assert unknown.json() == {"error": "locator_unavailable", "message": "locator unavailable"}
    monkeypatch.setenv("TL_LOCATOR", "bad")

    def build(conn: Any) -> Any:
        raise RuntimeError("secret detail")

    with use_locators({"bad": build}):
        broken = rig.get("uma", rig.record)
    assert whole(broken) == whole(unknown)
    assert "secret" not in broken.text


@pytest.mark.parametrize("value", [None, "", "none"])
def test_no_locator_is_a_200_with_offered_false_and_no_hits(
    rig: Rig, monkeypatch: pytest.MonkeyPatch, value: str | None
) -> None:
    if value is None:
        monkeypatch.delenv("TL_LOCATOR", raising=False)
    else:
        monkeypatch.setenv("TL_LOCATOR", value)
    response = rig.get("uma", rig.record)
    assert response.status_code == 200
    assert response.json() == {
        "hits": [],
        "next_cursor": None,
        "index_as_of": None,
        "offered": False,
    }


def test_an_unsigned_caller_is_refused_and_the_route_writes_nothing(
    rig: Rig, scripted: None
) -> None:
    before = rig.change()
    assert rig.get(None, rig.record).status_code == 401
    for who in READERS:
        rig.get(who, rig.record)
        rig.get(who, rig.world.secret_doc)
        rig.get(who, rig.record, cursor="garbage")
    assert rig.change() == before


# --- the contract: no count, the table, the client -------------------------------------------


def test_no_body_has_a_total_a_count_or_a_has_more(rig: Rig) -> None:
    schemas = rig.h.app.openapi()["components"]["schemas"]
    names = ("LocationsBody", "LocationHitBody", "OpenLinkBody")
    assert all(n in schemas for n in names)
    for name in names:
        fields = set(schemas[name]["properties"])
        assert not {f for f in fields if f in ("total", "count", "has_more") or "total" in f}, name
    assert set(schemas["LocationsBody"]["properties"]) == {
        "hits", "next_cursor", "index_as_of", "offered",
    }  # fmt: skip
    assert set(schemas["LocationHitBody"]["properties"]) == {
        "kind", "fragment", "label", "confidence", "matched_on", "notice", "open",
    }  # fmt: skip
    path = rig.h.app.openapi()["paths"]["/records/{record_id}/locations"]["get"]
    assert path["operationId"] == "get_record_locations"
    params = {p["name"]: p for p in path["parameters"]}
    assert set(params) == {"record_id", "kinds", "limit", "cursor"}
    assert params["cursor"]["schema"]["anyOf"][0]["maxLength"] == route.CURSOR_MAX


def test_the_two_rows_and_the_client_rebuild() -> None:
    rows = {s.exc: (s.error, s.status) for s in ERROR_TABLE}
    assert rows[BadCursor] == ("bad_cursor", 400)
    assert rows[LocatorUnavailable] == ("locator_unavailable", 503)
    assert LocatorConfigError not in rows  # the function turns it into the one 503 above
    for original in (BadCursor(), LocatorUnavailable(9)):
        mapped = body_for(original)
        assert mapped is not None
        status, body = mapped
        rebuilt = exception_for(status, body.model_dump(mode="json", exclude_none=True))
        assert type(rebuilt) is type(original)
        assert str(rebuilt) == str(original)
    assert isinstance(exception_for(400, {"error": "bad_cursor", "message": "x"}), BadCursor)
    assert isinstance(
        exception_for(503, {"error": "locator_unavailable", "message": "x"}), LocatorUnavailable
    )


def test_read_locations_raises_what_the_function_raises(rig: Rig, scripted: None) -> None:
    with rig.h.backend(True) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), "user:uma")):
            with pytest.raises(RecordNotFoundError, match="no record"):
                read_locations(uow, rig.principal("uma"), MISSING, (), 20, None)
            with pytest.raises(BadCursor):
                read_locations(uow, rig.principal("uma"), rig.record, (), 20, "garbage")
