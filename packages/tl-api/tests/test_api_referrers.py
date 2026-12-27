"""``GET /projects/{project}/locations/records``: the reverse read over HTTP (P2-MOD3 S4, part 2).

The world: a stored model on a public document (it has a current revision), two public records
(a punch item and an inspection) and one restricted RFI that say they sit in it. Readers: a person
with no clearance (``uma``), a document controller (``dora``), a company admin (``ada``), the agent
token ``bot`` and the system viewer (``read_referrers`` called directly). The order of the checks is
pinned: the guard, the word ``models.view``, the cursor key, then the read. Nothing is written. The
cursor key is the one ``tl_web.app.mount`` puts on ``app.state``; here the test sets it. Runs on
every adapter (the parity ``db``).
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
from tl_api.routes import locations as route
from tl_api.routes.locations import (
    FragmentMalformed,
    FragmentNotAvailable,
    ReferrersBody,
    read_referrers,
)
from tl_core import confidentiality as cf
from tl_core.auth import accounts, module_roles, sessions
from tl_core.auth.types import Principal, Role
from tl_core.locators import LocatorUnavailable
from tl_core.locators.fragment import MAX_LENGTH as FRAGMENT_MAX
from tl_core.locators.fragment import REFUSAL_TEXT
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.commands import Command
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.services.records import create_module_record
from tl_core.settings import resolver, service, set_setting
from tl_core.viewer import pane
from tl_mod_correspondence.testing import CorrWorld
from tl_mod_documents.testing import DocumentsWorld
from tl_mod_models.names import REFERRERS_CAPPED, REFERRERS_NONE
from tl_mod_models.referrers import derive_cursor_key, referrers
from tl_testkit.api.harness import Harness
from tl_testkit.models import world as mw
from tl_testkit.models.world import FIXTURES, SCOPE, World
from tl_testkit.subjects import fill_subjects

PROJECT = "P123"
PATH = f"/projects/{PROJECT}/locations/records"
PRODUCT = "https://app.example.com"
VIEWER_ORIGIN = "https://viewer.example.org"
MISSING = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
G1 = "2O2Fr$t4X7Zf8NOew3FLOH"
KEY = derive_cursor_key(b"s" * 32)
READERS = ("uma", "dora", "ada", "bot")
SEES_RESTRICTED = {"dora", "ada"}
REFUSED_BODY = {"error": "fragment_not_available", "message": REFUSAL_TEXT}
MALFORMED_BODY = {"error": "fragment_malformed", "message": REFUSAL_TEXT}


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
    model: str
    scope: str
    open_punch: str
    open_insp: str
    hidden_rfi: str

    def get(self, who: str | None, fragment: str | None = None, **params: Any) -> Any:
        client = self.h.client_for(None)
        if who is not None:
            client.headers.update({"Authorization": f"Bearer {self.tokens[who]}"})
        want = {"fragment": fragment if fragment is not None else self.here, **params}
        return client.get(PATH, params=want)

    @property
    def here(self) -> str:
        return f"tlf:1/m/{self.model}@~?s={self.scope}"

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

    def writes(self) -> tuple[int, int]:
        return self.world.count(), self.world.count("cur_core_record")


def put(world: World, key: str, value: Any, layer: str) -> None:
    with open_uow(world.db) as uow:
        set_setting(
            uow, key=key, layer=layer, value=value, actor="system:test", source="test",
            reason="test", accept_risk=True,
        )  # fmt: skip


def put_xref(world: World, record: tuple[str, int], **values: Any) -> str:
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


def raise_record(world: World, key: str, record_type: str) -> tuple[str, int]:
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


def navigation_on(world: World, people: tuple[str, ...] = ("uma", "dora", "ada")) -> None:
    put(world, "viewer.origin", VIEWER_ORIGIN, "company")
    put(world, "viewer.pane.allowed", True, "company")
    put(world, "viewer.pane.enabled", True, f"project:{PROJECT}")
    put(world, "viewer.navigation.enabled", True, f"project:{PROJECT}")
    for name in people:
        put(world, "ui.web.viewer_pane", True, f"user:{name}")
        put(world, "ui.web.viewer_navigation", True, f"user:{name}")


@pytest.fixture
def rig(harness: Harness, tmp_path: Path) -> Iterator[Rig]:
    world = World(harness.target or harness.db)
    dw = DocumentsWorld(world.db, tmp_path / "objects")
    with cf.system_view():
        for number in ("DOC-0001", "DOC-0002"):
            dw.create_revision(number)
            dw.attach(number, "A")
            dw.issue(number, "A")
    model = world.stored(title="Plant")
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
        world, (raised.stream_id, made.version), kind="model", document_id=model, scope_id=scope
    )
    navigation_on(world)
    bot_id = world.scalar("SELECT account_id FROM cur_account WHERE username = :u", u="bot")
    with harness.backend(False) as uow:
        _, bot_token = accounts.issue_agent_token(
            uow,
            account_id=str(bot_id),
            label="referrers",
            expires_at=datetime.now(UTC) + timedelta(days=1),
            by="svc:test",
        )
    tokens = {
        name: sessions.sign_in(harness.backend, username=name, password=mw.PASSWORD)[1]
        for name in ("ada", "uma", "dora")
    }
    tokens["bot"] = bot_token
    harness.app.state.referrers_cursor_key = KEY  # what ``tl_web.app.mount`` does
    yield Rig(harness, world, tokens, model, scope, punch, insp, rfi)
    with suppress(AttributeError, KeyError):  # a test may have taken it away
        del harness.app.state.referrers_cursor_key


def without_word(monkeypatch: pytest.MonkeyPatch, *actors: str) -> None:
    """These accounts hold no module word they could derive from their account roles."""
    real = module_roles._derived  # pyright: ignore[reportPrivateUsage]

    def derived(table: Any, holder: Any, module: str) -> frozenset[str]:
        return frozenset() if holder.actor in actors else real(table, holder, module)

    monkeypatch.setattr(module_roles, "_derived", derived)


def ids(response: Any) -> list[str]:
    return [r["record_id"] for r in response.json()["rows"]]


def shape(response: Any) -> tuple[int, Any, dict[str, str]]:
    """Status, body and headers (the ones that say anything: not the date, not the length)."""
    return response.status_code, response.json(), dict(response.headers)


# --- five readers ----------------------------------------------------------------------------


@pytest.mark.parametrize("who", READERS)
def test_each_reader_gets_exactly_the_rows_they_may_read(rig: Rig, who: str) -> None:
    response = rig.get(who)
    if who == "bot":  # an agent is no one: navigation is off, so the one refusal
        assert shape(response)[:2] == (404, REFUSED_BODY)
        return
    assert response.status_code == 200, response.text
    wanted = {rig.open_punch, rig.open_insp} | (
        {rig.hidden_rfi} if who in SEES_RESTRICTED else set()
    )
    assert set(ids(response)) == wanted and len(ids(response)) == len(wanted)
    body = response.json()
    assert set(body) == {"rows", "next_cursor", "message"}
    assert body["next_cursor"] is None and body["message"] is None
    first = next(r for r in body["rows"] if r["record_id"] == rig.open_punch)
    assert first == {
        "record_id": rig.open_punch,
        "type": "quality.PunchItem",
        "number": "K-1",
        "title": "K-1",
        "location_text": "Level 2",
        "link": f"/web/p/{PROJECT}/records/{rig.open_punch}",
    }


def test_the_system_viewer_reads_every_row_through_the_same_function(rig: Rig) -> None:
    with cf.system_view(), rig.h.backend(True) as uow:
        body = read_referrers(uow, rig.principal("ada"), PROJECT, rig.here, None, KEY)
    assert isinstance(body, ReferrersBody)
    assert {r.record_id for r in body.rows} == {rig.open_punch, rig.open_insp, rig.hidden_rfi}
    assert rig.get("ada").json() == body.model_dump(mode="json")


def test_the_function_is_given_the_person_of_a_person_and_none_for_an_agent(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[tuple[str, Any]] = []
    real = referrers

    def spy(uow: Any, viewer: Any, project: str, person: Any, *rest: Any, **kw: Any) -> Any:
        asked.append((viewer.actor, person))
        return real(uow, viewer, project, person, *rest, **kw)

    monkeypatch.setattr("tl_api.routes.locations.referrers", spy)
    for who in READERS:
        rig.get(who)
    assert asked == [
        ("user:uma", "user:uma"),
        ("user:dora", "user:dora"),
        ("user:ada", "user:ada"),
        ("agent:bot", None),
    ]


@pytest.mark.parametrize("who", READERS)
def test_navigation_off_is_the_one_refusal_for_every_reader(rig: Rig, who: str) -> None:
    for name in ("uma", "dora", "ada"):
        put(rig.world, "ui.web.viewer_navigation", False, f"user:{name}")
    response = rig.get(who)
    assert shape(response)[:2] == (404, REFUSED_BODY)


def test_the_refusals_are_equal_in_status_body_and_headers(rig: Rig) -> None:
    """ADR-0033 decision 1: every refusal but a syntax failure is the one 404. Hidden model, missing
    model, a scope that is not the model's, too many ids, a drawing fragment, no ``s`` and no
    ``e``, navigation off (dora) and an agent: byte-equal."""
    secret = rig.world.stored("dora", rig.world.secret_doc, "Secret")
    too_many = ".".join(f"2{i:021d}" for i in range(21))
    fragments = [
        f"tlf:1/m/{secret}@~?e={G1}",  # hidden from uma
        f"tlf:1/m/{MISSING}@~?e={G1}",  # missing
        f"tlf:1/m/{rig.model}@~",  # neither s nor e
        f"tlf:1/m/{rig.model}@~?s={MISSING}",
        f"tlf:1/m/{rig.model}@~?e={too_many}",
        f"tlf:1/d/{rig.model}@~?p=1",
    ]
    seen = [shape(rig.get("uma", f)) for f in fragments]
    put(rig.world, "ui.web.viewer_navigation", False, "user:dora")
    seen.append(shape(rig.get("dora")))  # navigation off for one person
    seen.append(shape(rig.get("bot")))  # an agent
    assert seen[0][:2] == (404, REFUSED_BODY)
    assert all(s == seen[0] for s in seen), [s for s in seen if s != seen[0]]


def test_the_hidden_model_and_the_missing_one_are_byte_equal(rig: Rig) -> None:
    secret = rig.world.stored("dora", rig.world.secret_doc, "Secret")
    hidden = rig.get("uma", f"tlf:1/m/{secret}@~?e={G1}")
    missing = rig.get("uma", f"tlf:1/m/{MISSING}@~?e={G1}")
    assert hidden.status_code == missing.status_code == 404
    assert hidden.content == missing.content and dict(hidden.headers) == dict(missing.headers)
    assert hidden.json() == REFUSED_BODY


def test_a_fragment_the_grammar_refuses_is_422_fragment_malformed(rig: Rig) -> None:
    """The syntax check uses the string alone: the same 422 for every reader, hidden or not."""
    for fragment in ("garbage", "", f"tlf:1/m/{MISSING}", f"tlf:1/m/{rig.model}@~?e={G1}%41"):
        seen = [shape(rig.get(who, fragment)) for who in READERS]
        assert seen[0][:2] == (422, MALFORMED_BODY), fragment
        assert all(s == seen[0] for s in seen), fragment


def test_no_row_is_a_200_with_the_fixed_text_and_a_hidden_only_model_reads_the_same(
    rig: Rig,
) -> None:
    empty = rig.world.register(title="Empty")
    only_hidden = rig.world.stored(title="Hidden only")
    corr = CorrWorld(rig.world.db)
    raised = corr.raise_technical("Another")
    made = corr.set_class(raised.stream_id, "restricted")
    put_xref(
        rig.world, (raised.stream_id, made.version), kind="model", document_id=only_hidden,
        fragment=f"tlf:1/m/{only_hidden}@~?e={G1}",
    )  # fmt: skip
    a = rig.get("uma", f"tlf:1/m/{empty}@~?e={G1}")
    b = rig.get("uma", f"tlf:1/m/{only_hidden}@~?e={G1}")
    assert a.status_code == b.status_code == 200
    assert a.json() == b.json() == {"rows": [], "next_cursor": None, "message": REFERRERS_NONE}
    assert rig.get("dora", f"tlf:1/m/{only_hidden}@~?e={G1}").json()["rows"] != []


# --- order of checks -------------------------------------------------------------------------


def test_a_person_without_the_word_is_forbidden_before_anything_is_read(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert rig.get("uma").status_code == 200
    without_word(monkeypatch, "user:uma")
    for fragment in (rig.here, "garbage", f"tlf:1/m/{MISSING}@~?e={G1}"):
        refused = rig.get("uma", fragment)
        assert refused.status_code == 403 and refused.json()["error"] == "forbidden"


def test_an_agent_needs_the_word_for_the_refusal_and_gets_it_with(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert rig.get("bot").status_code == 404
    without_word(monkeypatch, "agent:bot")
    assert rig.get("bot").status_code == 403


def test_without_a_cursor_key_the_answer_is_503_after_the_word_and_before_the_read(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    del rig.h.app.state.referrers_cursor_key  # the web is not mounted
    answers = [
        shape(rig.get("uma", f)) for f in (rig.here, "garbage", f"tlf:1/m/{MISSING}@~?e={G1}")
    ]  # the key is asked before the fragment, so a malformed one is 503 too
    assert answers[0][0] == 503 and answers[0][1]["error"] == "locator_unavailable"
    assert answers[0][2].get("retry-after") == str(route.CONFIG_RETRY_AFTER)
    assert all(a == answers[0] for a in answers)  # nothing about the data
    without_word(monkeypatch, "user:uma")
    assert rig.get("uma").status_code == 403  # the word is asked first


def test_the_function_raises_what_the_route_turns_into_answers(rig: Rig) -> None:
    with rig.h.backend(True) as uow, cf.use_viewer(cf.Viewer("user:uma", 0, "user:uma")):
        with pytest.raises(FragmentMalformed):
            read_referrers(uow, rig.principal("uma"), PROJECT, "garbage", None, KEY)
        with pytest.raises(FragmentNotAvailable) as plain:
            read_referrers(
                uow, rig.principal("uma"), PROJECT, f"tlf:1/m/{MISSING}@~?e={G1}", None, KEY
            )
        assert type(plain.value) is FragmentNotAvailable
        with pytest.raises(LocatorUnavailable):
            read_referrers(uow, rig.principal("uma"), PROJECT, rig.here, None, None)
        with pytest.raises(LocatorUnavailable):
            read_referrers(uow, rig.principal("uma"), PROJECT, rig.here, None, b"")


# --- the cursor ------------------------------------------------------------------------------


def test_a_bad_cursor_is_the_existing_400(rig: Rig) -> None:
    for cursor in ("garbage", "A" * 83, "x" * 4096):
        response = rig.get("uma", cursor=cursor)
        assert response.status_code == 400 and response.json()["error"] == "bad_cursor"
        assert response.json()["message"] == "bad cursor"
    assert rig.get("uma", cursor="x" * 4097).status_code == 422  # over CURSOR_MAX


def test_a_cursor_walks_the_pages_through_the_route(rig: Rig) -> None:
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
    first = rig.get("uma")
    assert len(ids(first)) == 50 and first.json()["next_cursor"] is not None
    second = rig.get("uma", cursor=first.json()["next_cursor"])
    assert second.status_code == 200 and second.json()["next_cursor"] is None
    walked = ids(first) + ids(second)
    assert len(walked) == len(set(walked)) == 62  # 60 forged, the punch item and the inspection
    assert rig.get("dora", cursor=first.json()["next_cursor"]).status_code == 400  # another reader
    assert (
        rig.get(
            "uma", f"tlf:1/m/{rig.model}@~?e={G1}", cursor=first.json()["next_cursor"]
        ).status_code
        == 400
    )  # another fragment


def test_the_cap_text_is_the_one_of_the_function() -> None:
    assert REFERRERS_CAPPED == "Only the newest 2 000 records on this model were searched."


# --- the route itself ----------------------------------------------------------------------------


def test_the_route_is_a_get_and_nothing_is_written(rig: Rig) -> None:
    before = rig.writes()
    assert rig.get("uma").status_code == 200
    client = rig.h.client_for(None)
    client.headers.update({"Authorization": f"Bearer {rig.tokens['uma']}"})
    assert client.post(PATH, json={"fragment": rig.here}).status_code == 405
    assert client.put(PATH, params={"fragment": rig.here}).status_code == 405
    assert client.delete(PATH, params={"fragment": rig.here}).status_code == 405
    assert rig.writes() == before


def test_no_token_is_401_and_a_limit_is_not_a_parameter(rig: Rig) -> None:
    assert rig.get(None).status_code == 401
    assert len(ids(rig.get("dora", limit=1))) == 3  # no ``limit``: 50 are fixed, the key is ignored


def test_the_fragment_is_required_and_bounded(rig: Rig) -> None:
    client = rig.h.client_for(None)
    client.headers.update({"Authorization": f"Bearer {rig.tokens['uma']}"})
    assert client.get(PATH).status_code == 422
    at_bound = rig.get("uma", "x" * FRAGMENT_MAX)  # at the bound: the grammar refuses it
    assert shape(at_bound)[:2] == (422, MALFORMED_BODY)
    assert rig.get("uma", "x" * (FRAGMENT_MAX + 1)).status_code == 422


def test_the_openapi_entry(rig: Rig) -> None:
    paths = rig.h.app.openapi()["paths"]
    entry = paths["/projects/{project}/locations/records"]
    assert set(entry) == {"get"}
    get = entry["get"]
    assert get["operationId"] == "get_referrers"
    parameters = {p["name"]: p for p in get["parameters"]}
    assert set(parameters) == {"project", "fragment", "cursor"}
    assert parameters["fragment"]["required"] is True
    assert parameters["fragment"]["schema"]["maxLength"] == FRAGMENT_MAX == 6000
    assert parameters["cursor"]["schema"]["anyOf"][0]["maxLength"] == route.CURSOR_MAX
    assert {"200", "404", "422"} <= set(get["responses"])
