"""``POST /web/p/{project}/records/{record_id}/attach-view`` (ADR-0033 decision 3; P2-MOD3 T4e).

The route runs ``AttachView`` on the record of the page shown: its ``xref`` is replaced by the
place the fragment names and a viewpoint is saved. The record id is the path's, never the body's.
The world is ``req_world`` (requisitions, an open one by ``uma``, one of another IWP, and a
requisition of a restricted IWP that ``bob`` and ``amy`` do not read, ``boss`` and ``ctl`` do); the
models are made here, and a model made restricted is one a plain reader lacks the class for.

A hidden record, a missing record and a record of another project answer alike (the one 404 page,
byte for byte, the same ledger); a hidden model and a missing model answer alike; the agent behind
the cookie is 401; a post without the CSRF token is 403; a GET is the 404 catch-all.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from sqlalchemy import text
from tl_core import confidentiality as cf
from tl_core.auth.module_roles import require_command_access
from tl_core.modules import ConfidentialSource
from tl_mod_models.module import COMMANDS
from tl_mod_models.names import MODEL
from tl_mod_models.names import VIEWPOINT as VIEWPOINT_TYPE

P = "/web/p/P123"
SCOPE = "project:P123"
OWN = "http://127.0.0.1"
LOCATOR = "https://files.example.com/plant/unit-1.ifc"
NEVER = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"  # an id nothing has, as long as a real one
READERS = ("boss", "ctl", "bob", "amy", "bot")
PEOPLE = ("boss", "ctl", "bob", "amy")
CLEARED = ("boss", "ctl")  # who read the restricted IWP and the requisition raised for it
IGNORED_HEADERS = {"date", "set-cookie"}
MODEL_CLASS_TABLE = "mod3_model_class"
SPEC = {c.model.__name__: c for c in COMMANDS}
VIEW_TITLE = "Hall view of the planted marker"
VIEW_JSON = json.dumps({"title": VIEW_TITLE, "body": {}})


def url(record_id: str, project: str = "P123") -> str:
    return f"/web/p/{project}/records/{record_id}/attach-view"


def call(world: Any, who: str, name: str, scope: str = SCOPE, **fields: Any) -> Any:
    """A command as ``who``: the access word first, then the handler as the actor's viewer."""
    spec = SPEC[name]
    cmd = spec.model(actor=f"user:{who}", source="test", scope=scope, **fields)
    with world.backend(False) as uow:
        conn = uow.conn()
        require_command_access(conn, cmd)
        with cf.use_viewer(cf.viewer_for_actor(conn, cmd.actor)):
            return spec.handler(uow, cmd)


def frag(model: str, scope: str) -> str:
    """The fragment of a model (its external revision, floating) at one of its scopes."""
    return f"tlf:1/m/{model}@~?s={scope}"


def same(a: Any, b: Any) -> None:
    """Status, every header but ``Date`` and ``Set-Cookie``, and the body, equal."""
    assert a.status_code == b.status_code
    heads_a = {k: v for k, v in a.headers.items() if k not in IGNORED_HEADERS}
    heads_b = {k: v for k, v in b.headers.items() if k not in IGNORED_HEADERS}
    assert heads_a == heads_b, "the headers differ"
    assert a.content == b.content, "the bodies differ"


def swapped(response: Any, *words: str) -> bytes:
    body = response.content
    for word in words:
        body = body.replace(word.encode(), b"@")
    return body


class Mod3:
    """What the tests open: the web world, the model makers, the ledger and record readers."""

    def __init__(self, rw: Any) -> None:
        self.rw = rw
        self.world = rw.world
        self.sessions: dict[str, Any] = {}

    def web(self, name: str) -> Any:
        if name not in self.sessions:
            self.sessions[name] = self.world.web(name)
        return self.sessions[name]

    def post(self, name: str, record_id: str, data: dict[str, str], **headers: str) -> Any:
        web = self.web(name)
        return web.client.post(url(record_id), data=data, headers=web.headers(**headers))

    def model(self, title: str, restricted: bool = False) -> str:
        made = call(
            self.world, "ctl", "RegisterModel", title=title, storage="external", locator=LOCATOR
        )
        model = str(made.stream_id)
        cls = "restricted" if restricted else "internal"
        with self.world.backend(False) as uow:
            uow.conn().execute(
                text(f"INSERT INTO {MODEL_CLASS_TABLE} (id, cls) VALUES (:i, :c)"),
                {"i": model, "c": cls},
            )
        return model

    def place(self, title: str = "Plant Hall", restricted: bool = False) -> tuple[str, str]:
        """``(model id, fragment)`` of a new model at a scope of it called ``Level 2``."""
        model = self.model(title, restricted)
        made = call(
            self.world, "ctl", "AddScope", model_id=model, title="Level 2",
            storage="external", locator=LOCATOR, link_id=None,
        )  # fmt: skip
        return model, frag(model, str(made.stream_id))

    def xref(self, record_id: str) -> dict[str, Any] | None:
        row = self.world.corr.rows(
            "SELECT psets_json FROM cur_core_record WHERE id = :i", i=record_id
        )[0]
        found = json.loads(row["psets_json"] or "{}")
        value = found.get("xref") if isinstance(found, dict) else None
        return value if isinstance(value, dict) else None

    def viewpoints(self) -> int:
        return int(
            self.world.corr.scalar(
                "SELECT count(*) FROM cur_core_record WHERE type = :t", t=VIEWPOINT_TYPE
            )
        )

    def events(self) -> int:
        return int(self.world.events())

    def last(self) -> dict[str, Any]:
        return self.world.corr.rows("SELECT * FROM events ORDER BY seq DESC LIMIT 1")[0]


@pytest.fixture
def mod3(req_world: Any, monkeypatch: pytest.MonkeyPatch) -> Mod3:
    """The requisition world and a class source for models (a model made restricted is read by a
    cleared reader only: ``ada``, ``ctl`` and ``boss`` read it, ``uma`` and ``bob`` do not)."""
    with req_world.world.backend(False) as uow:
        uow.conn().execute(
            text(f"CREATE TABLE {MODEL_CLASS_TABLE} (id TEXT PRIMARY KEY, cls TEXT)")
        )
    source = ConfidentialSource(
        record_types=frozenset({MODEL}),
        table=MODEL_CLASS_TABLE, id_column="id", class_column="cls",
    )  # fmt: skip
    original = cf.confidential_sources  # pyright: ignore[reportPrivateImportUsage]
    monkeypatch.setattr(cf, "confidential_sources", lambda: [*original(), source])
    return Mod3(req_world)


def test_the_xref_is_replaced_one_viewpoint_is_saved_and_a_second_record_is_untouched(
    mod3: Mod3,
) -> None:
    rw = mod3.rw
    open_id, other_id = rw.req_id["open"], rw.req_id["approved"]
    _, old = mod3.place("Old hall")
    model, new = mod3.place("Plant Hall")
    # both records carry an xref of the old place (the command, as the reader of each)
    call(mod3.world, "uma", "AttachView", record_id=open_id, fragment=old)
    call(mod3.world, "ctl", "AttachView", record_id=other_id, fragment=old)
    kept = mod3.xref(other_id)
    assert kept is not None and kept["fragment"] == old
    first = mod3.xref(open_id)
    assert first is not None and first["fragment"] == old and mod3.viewpoints() == 0
    before = mod3.events()
    # the body names another record, an actor and a scope: none of them counts
    data = {"fragment": new, "viewpoint": VIEW_JSON, "idempotency_key": "k-attach",
            "record_id": other_id, "actor": "user:bob", "scope": "company"}  # fmt: skip
    response = mod3.post("uma", open_id, data)
    assert response.status_code == 200, response.text
    assert "View attached" in response.text and response.headers["HX-Refresh"] == "true"
    xref = mod3.xref(open_id)
    assert xref is not None
    assert xref["fragment"] == new and xref["document_id"] == model
    assert xref["location_text"] == "Plant Hall, Level 2" and xref["viewpoint_id"]
    assert "scope_id" in xref and xref["kind"] == "model"
    assert mod3.viewpoints() == 1
    assert mod3.xref(other_id) == kept  # the second record is untouched
    assert mod3.events() > before
    made = mod3.last()
    assert made["actor"] == "user:uma" and made["scope"] == SCOPE


@pytest.mark.parametrize(
    ("data", "words"),
    [
        ({}, ["the place is required"]),
        ({"fragment": "   "}, ["the place is required"]),
        ({"fragment": "@FRAG@", "viewpoint": "{not json"}, ["the view could not be read"]),
        ({"fragment": "@FRAG@", "viewpoint": '{"title": 1, "body": 7}'},
         ["the view could not be read"]),
        ({"fragment": "@FRAG@", "snapshot_upload_id": "no good!"}, ["add the snapshot again"]),
    ],
)  # fmt: skip
def test_a_missing_place_a_bad_view_or_a_bad_snapshot_is_422_and_writes_nothing(
    mod3: Mod3, data: dict[str, str], words: list[str]
) -> None:
    _, place = mod3.place()
    data = {k: v.replace("@FRAG@", place) for k, v in data.items()}
    before = mod3.events()
    response = mod3.post("uma", mod3.rw.req_id["open"], data)
    assert response.status_code == 422
    for word in words:
        assert word in response.text
    assert place not in response.text  # nothing posted is echoed
    assert "no good!" not in response.text and "not json" not in response.text
    assert mod3.events() == before


@pytest.mark.parametrize("reader", PEOPLE)
def test_a_hidden_record_a_missing_record_and_another_project_answer_alike(
    mod3: Mod3, reader: str
) -> None:
    rw = mod3.rw
    _, place = mod3.place()
    hid = rw.req_id["hidden"]
    data = {"fragment": place, "viewpoint": VIEW_JSON, "idempotency_key": "k-walk"}
    web = mod3.web(reader)
    before = mod3.events()
    never = mod3.post(reader, NEVER, data)
    elsewhere = web.client.post(url(rw.req_id["open"], "OTHER"), data=data, headers=web.headers())
    assert never.status_code == elsewhere.status_code == 404
    assert mod3.events() == before
    marks = [rw.marks["hidden"], rw.req["hidden"], hid, rw.iwp_key["hidden"], place, VIEW_TITLE]
    if reader in CLEARED:
        # the control: a reader who may read the hidden record is past the gate and meets the
        # command's own refusal (an external model on a record that is not internal), not the
        # 404 page; the refusal writes nothing
        shown = mod3.post(reader, hid, data)
        assert shown.status_code == 422 and "stricter than this record" in shown.text
        assert shown.content != never.content
        assert mod3.events() == before and mod3.xref(hid) is None
    else:
        hidden = mod3.post(reader, hid, data)
        assert hidden.status_code == 404
        # the path is the only thing that tells the answers apart, and the page does not echo it
        same(hidden, never)
        same(hidden, elsewhere)
        assert mod3.events() == before and mod3.viewpoints() == 0
        assert mod3.xref(hid) is None
        for answer in (hidden, never, elsewhere):
            for word in marks:
                assert word.encode() not in answer.content, f"{reader}: {word}"
    for answer in (never, elsewhere):
        for word in marks[3:]:
            assert word.encode() not in answer.content


def test_the_agent_behind_the_cookie_is_401_and_writes_nothing(mod3: Mod3) -> None:
    rw = mod3.rw
    _, place = mod3.place()
    data = {"fragment": place, "viewpoint": VIEW_JSON}
    before = mod3.events()
    asked = [
        mod3.post("bot", rw.req_id["open"], data),
        mod3.post("bot", rw.req_id["hidden"], data),
        mod3.post("bot", NEVER, data),
    ]
    assert [a.status_code for a in asked] == [401] * 3
    assert len({swapped(a, rw.req_id["open"], rw.req_id["hidden"], NEVER) for a in asked}) == 1
    for answer in asked:
        for word in (rw.marks["hidden"], rw.req["hidden"], place, VIEW_TITLE):
            assert word.encode() not in answer.content
    assert mod3.events() == before


def test_a_hidden_model_and_a_missing_model_answer_alike_and_write_nothing(mod3: Mod3) -> None:
    rw = mod3.rw
    hidden_model, hidden_place = mod3.place("Secret hall", restricted=True)
    missing_place = hidden_place.replace(hidden_model, NEVER)
    record = rw.req_id["open"]
    before, views = mod3.events(), mod3.viewpoints()
    answers = [
        mod3.post("uma", record, {"fragment": hidden_place, "viewpoint": VIEW_JSON}),
        mod3.post("uma", record, {"fragment": missing_place, "viewpoint": VIEW_JSON}),
        mod3.post("uma", record, {"fragment": "not a fragment", "viewpoint": VIEW_JSON}),
    ]
    assert answers[0].status_code >= 400
    assert {a.status_code for a in answers} == {answers[0].status_code}
    assert swapped(answers[0], hidden_place, hidden_model) == swapped(
        answers[1], missing_place, NEVER
    )
    assert (mod3.events(), mod3.viewpoints()) == (before, views)
    assert mod3.xref(record) is None
    for answer in answers:
        for word in (hidden_place, hidden_model, "Secret hall", VIEW_TITLE):
            assert word.encode() not in answer.content
    # the control: a cleared reader resolves the restricted model and meets the command's other
    # refusal (a model stricter than the record), a text the hidden one never shows; an open
    # model's place is attached to the same record
    seen = mod3.post("ctl", record, {"fragment": hidden_place})
    assert seen.status_code == 422 and "stricter than this record" in seen.text
    assert seen.content != answers[1].content and mod3.events() == before
    _, open_place = mod3.place("Open hall")
    ok = mod3.post("ctl", record, {"fragment": open_place})
    assert ok.status_code == 200 and mod3.events() > before


def test_a_repeated_key_writes_once_and_the_header_wins_over_the_field(mod3: Mod3) -> None:
    rw = mod3.rw
    _, place = mod3.place()
    record = rw.req_id["open"]
    before = mod3.events()
    first = mod3.post("uma", record, {"fragment": place, "idempotency_key": "f-1"}, **{
        "Idempotency-Key": "h-1"})  # fmt: skip
    after_first = mod3.events()
    second = mod3.post("uma", record, {"fragment": place, "idempotency_key": "f-2"}, **{
        "Idempotency-Key": "h-1"})  # fmt: skip
    assert first.status_code == 200 and second.status_code == 200
    assert after_first > before and mod3.events() == after_first
    # by the field alone
    _, other = mod3.place("Second hall")
    third = mod3.post("uma", record, {"fragment": other, "idempotency_key": "f-3"})
    after_third = mod3.events()
    fourth = mod3.post("uma", record, {"fragment": other, "idempotency_key": "f-3"})
    assert third.status_code == 200 and fourth.status_code == 200
    assert after_third > after_first and mod3.events() == after_third


def test_a_post_without_the_csrf_token_is_403_and_writes_nothing(mod3: Mod3) -> None:
    rw = mod3.rw
    _, place = mod3.place()
    data = {"fragment": place}
    web = mod3.web("uma")
    before = mod3.events()
    bare = web.client.post(url(rw.req_id["open"]), data=data, headers={"Origin": OWN})
    foreign = web.client.post(
        url(rw.req_id["open"]), data=data,
        headers={"Origin": "http://evil.example", "X-CSRF-Token": web.csrf},
    )  # fmt: skip
    assert bare.status_code == foreign.status_code == 403
    assert bare.json()["error"] == "csrf_refused"
    assert mod3.events() == before and mod3.xref(rw.req_id["open"]) is None
    # the same post with the token is the control
    assert mod3.post("uma", rw.req_id["open"], data).status_code == 200


def test_a_post_with_no_session_is_refused_and_writes_nothing(mod3: Mod3) -> None:
    rw = mod3.rw
    _, place = mod3.place()
    anon = mod3.world.client()
    before = mod3.events()
    answer = anon.post(url(rw.req_id["open"]), data={"fragment": place}, headers={"Origin": OWN})
    assert answer.status_code in (303, 401, 403)
    assert mod3.events() == before and mod3.xref(rw.req_id["open"]) is None


def test_a_get_of_the_path_is_the_404_catch_all(mod3: Mod3) -> None:
    rw = mod3.rw
    web = mod3.web("uma")
    path = url(rw.req_id["open"])
    got = web.client.get(path)
    unknown = web.client.get(f"{P}/records/{rw.req_id['open']}/no-such-thing")
    assert got.status_code == 404
    assert re.sub(rb"/no-such-thing|/attach-view", b"", got.content) == re.sub(
        rb"/no-such-thing|/attach-view", b"", unknown.content
    )
    assert got.status_code == unknown.status_code
