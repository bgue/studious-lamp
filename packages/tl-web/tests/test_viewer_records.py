"""``POST /web/p/{project}/viewer/records`` (P2-MOD3 T9b2): the list the bridge swaps in.

ADR-0033 decision 9 (web mirror) and section 12: navigation off for any reason answers the one
refusal and never calls the read; the list holds only fixed texts and server-built links; a
record the reader may not read is absent from that reader's list. The world helpers are copies of
``test_viewer_open.py`` and ``test_pane.py`` (no test module is imported here). A place is a model
fragment with a scope (``?s=``): the grammar refuses a fragment with neither a scope nor an element.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from unittest.mock import patch

import pytest
from tl_core import confidentiality as cf
from tl_core.auth.module_roles import require_command_access
from tl_core.services.psets import SetPsetValues, handle_set_pset_values
from tl_core.settings import lock_setting, reset_setting, set_setting
from tl_core.settings.checks import WRITE_CHECKS
from tl_mod_correspondence.testing import CorrWorld
from tl_mod_documents.testing import DocumentsWorld
from tl_mod_models.module import COMMANDS
from tl_mod_models.resolve import REFUSAL_TEXT
from tl_web.reads import WebReadClient

PROJECT = "P123"
SCOPE = f"project:{PROJECT}"
OWN = "http://127.0.0.1"
ORIGIN = "https://viewer.example.org"
NEVER = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
LOCATOR = "https://files.example.com/plant/unit-1.ifc"
URL = f"/web/p/{PROJECT}/viewer/records"
NONE_TEXT = "No records you can see mention this place."
MORE = "<p>More records exist than are shown.</p>"
NAV = "ui.web.viewer_navigation"
PANE = "ui.web.viewer_pane"
NAMES = ("bob", "ctl", "boss", "amy")
KEYS = (
    ("viewer.origin", "company"),
    ("viewer.entry_path", "company"),
    ("viewer.pane.allowed", "company"),
    ("viewer.pane.enabled", f"project:{PROJECT}"),
    ("viewer.navigation.enabled", f"project:{PROJECT}"),
)
SPEC = {c.model.__name__: c for c in COMMANDS}


def clear_personal(uow: Any) -> None:
    for key in (PANE, NAV):
        lock_setting(
            uow, key=key, locked=False, bounds=None, actor="system:test", source="test", reason="t"
        )
        for layer in ("company", f"project:{PROJECT}", *(f"user:{n}" for n in NAMES)):
            reset_setting(uow, key=key, layer=layer, actor="system:test", source="test", reason="t")


def configure(world: Any, *, allowed: bool | None = True) -> Any:
    """Reset the viewer settings, write the given ones and mount a new app (a fresh counter)."""
    with patch.dict(WRITE_CHECKS, clear=True), world.backend(False) as uow:
        clear_personal(uow)
        for key, layer in KEYS:
            reset_setting(
                uow, key=key, layer=layer, actor="system:test", source="test", reason="t",
                accept_risk=True,
            )  # fmt: skip
        for key, layer, value in (
            ("viewer.origin", "company", ORIGIN),
            ("viewer.pane.allowed", "company", allowed),
            ("viewer.pane.enabled", f"project:{PROJECT}", True),
        ):
            if value is not None:
                set_setting(
                    uow, key=key, layer=layer, value=value, actor="system:test", source="test",
                    reason="t", accept_risk=True,
                )  # fmt: skip
    return world.make_app()


def put(world: Any, key: str, layer: str, value: Any) -> None:
    with world.backend(False) as uow:
        set_setting(
            uow, key=key, layer=layer, value=value, actor="system:test", source="test", reason="t"
        )


def lock(world: Any, key: str) -> None:
    with world.backend(False) as uow:
        lock_setting(
            uow, key=key, locked=True, bounds=None, actor="system:test", source="test", reason="t"
        )


def call(world: Any, who: str, name: str, scope: str = SCOPE, **fields: Any) -> Any:
    spec = SPEC[name]
    cmd = spec.model(actor=f"user:{who}", source="test", scope=scope, **fields)
    with world.backend(False) as uow:
        conn = uow.conn()
        require_command_access(conn, cmd)
        with cf.use_viewer(cf.viewer_for_actor(conn, cmd.actor)):
            return spec.handler(uow, cmd)


def place(world: Any, title: str, document: str, scope: str = SCOPE) -> tuple[str, str]:
    """A stored model on ``document`` with one part: (the model id, its fragment with the part)."""
    model = str(
        call(
            world, "ctl", "RegisterModel", scope=scope, title=title, storage="stored",
            document_id=document,
        ).stream_id
    )  # fmt: skip
    part = call(
        world,
        "ctl",
        "AddScope",
        scope=scope,
        model_id=model,
        title="Level 2",
        storage="stored",
        document_id=document,
    )
    return model, f"tlf:1/m/{model}@~?s={part.stream_id}"


def xref(world: Any, stream_id: str, version: int, model: str, part: str) -> None:
    """Put an ``xref`` pset on a record that says it sits at ``model`` in scope ``part``."""
    with (
        world.backend(False) as uow,
        cf.use_viewer(cf.Viewer(actor="user:ctl", level=1, account="user:ctl")),
    ):
        handle_set_pset_values(
            uow,
            SetPsetValues(
                actor="user:ctl", source="test", scope=SCOPE, stream_id=stream_id,
                expected_version=version, pset="xref", layer="standard",
                values={
                    "kind": "model", "document_id": model, "scope_id": part,
                    "location_text": "Level 2",
                },  # fmt: skip
            ),
        )  # fmt: skip


@dataclass
class Places:
    """The places the tests ask about, and the records that sit at the open one."""

    document: str  # the internal document the open, empty and crowded places are stored on
    open: str  # a place with one public and one restricted record
    secret: str  # a place on a restricted document (hidden from bob and amy)
    other: str  # a place of another project
    empty: str  # a place with no record
    public_key: str
    restricted_key: str


@pytest.fixture(scope="module")
def places(world: Any) -> Places:
    dw = DocumentsWorld(world.target, world.root / "docs")
    documents: dict[str, str] = {}
    with cf.system_view():
        for number, confidentiality in (("MOD-0001", "internal"), ("MOD-0002", "restricted")):
            dw.register(number, confidentiality=confidentiality)
            dw.create_revision(number)
            dw.attach(number, "A", data=b"model bytes")
            dw.issue(number, "A")
            documents[number] = dw.document(number).id
    open_model, open_at = place(world, "Open", documents["MOD-0001"])
    _, secret = place(world, "Secret", documents["MOD-0002"])
    other_model = str(
        call(
            world, "ctl", "RegisterModel", scope="project:P999", title="Elsewhere",
            storage="external", locator=LOCATOR,
        ).stream_id
    )  # fmt: skip
    other_part = call(
        world,
        "ctl",
        "AddScope",
        scope="project:P999",
        model_id=other_model,
        title="Level 2",
        storage="external",
        locator=LOCATOR,
    )
    other = f"tlf:1/m/{other_model}@~?s={other_part.stream_id}"
    _, empty = place(world, "Empty", documents["MOD-0001"])
    part = open_at.rpartition("?s=")[2]
    corr = CorrWorld(world.target)
    public = corr.raise_technical()
    xref(world, public.stream_id, public.version, open_model, part)
    restricted = corr.raise_technical()
    made = corr.set_class(restricted.stream_id, "restricted")
    xref(world, restricted.stream_id, made.version, open_model, part)
    return Places(
        document=documents["MOD-0001"],
        open=open_at,
        secret=secret,
        other=other,
        empty=empty,
        public_key=str(public.key),
        restricted_key=str(restricted.key),
    )


class Session:
    def __init__(self, world: Any, k: Any, app: Any, name: str) -> None:
        _, self.token = world.sign_in(name)
        assert self.token, name
        self.client = world.client(self.token, app=app)
        self.headers = {"Origin": OWN, "X-CSRF-Token": k.expected_csrf(self.token)}

    def records(self, fragment: str | None, project: str = PROJECT) -> Any:
        data = {} if fragment is None else {"fragment": fragment}
        return self.client.post(f"/web/p/{project}/viewer/records", data=data, headers=self.headers)


def whole(response: Any) -> tuple[int, bytes, dict[str, str]]:
    return response.status_code, response.content, dict(response.headers)


@pytest.fixture
def on(world: Any, k: Any, places: Places) -> Any:
    """A signed-in session factory on a fresh app; the project's navigation is on."""
    app = configure(world)
    put(world, "viewer.navigation.enabled", f"project:{PROJECT}", True)

    def make(name: str = "bob") -> Session:
        put(world, PANE, f"user:{name}", True)
        put(world, NAV, f"user:{name}", True)
        return Session(world, k, app, name)

    make.app = app  # type: ignore[attr-defined]
    return make


# --- the list --------------------------------------------------------------------------------


def test_a_record_at_the_place_is_listed_with_its_number_and_a_server_link(
    places: Places, on: Any
) -> None:
    answer = on("ctl").records(places.open)
    assert answer.status_code == 200
    assert answer.headers["cache-control"] == "no-store"
    assert places.public_key in answer.text
    assert "Beam B12 clashes with line 47" in answer.text  # the title of the raised record
    assert 'href="/web/p/' in answer.text


def test_the_answer_holds_no_text_of_the_posted_fragment(places: Places, on: Any) -> None:
    answer = on("ctl").records(places.open)
    assert answer.status_code == 200
    assert places.open not in answer.text
    assert places.open.rpartition("?s=")[2] not in answer.text


def test_a_place_with_no_record_is_the_one_fixed_text(places: Places, on: Any) -> None:
    answer = on("ctl").records(places.empty)
    assert answer.status_code == 200
    assert NONE_TEXT in answer.text


def test_fifty_rows_and_the_more_sentence_with_no_cursor_in_the_body(
    world: Any, places: Places, on: Any
) -> None:
    model, crowded = place(world, "Crowded", places.document)
    part = crowded.rpartition("?s=")[2]
    corr = CorrWorld(world.target)
    for _ in range(51):
        raised = corr.raise_technical()
        xref(world, raised.stream_id, raised.version, model, part)
    answer = on("ctl").records(crowded)
    assert answer.status_code == 200
    assert answer.text.count("<li>") == 50
    assert MORE in answer.text
    assert "cursor" not in answer.text.lower()


# --- one refusal, navigation off for any reason ----------------------------------------------


def _spy(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, ...]]:
    calls: list[tuple[Any, ...]] = []
    real = WebReadClient.referrers

    def counted(self: Any, *args: Any, **kwargs: Any) -> Any:
        calls.append(args)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(WebReadClient, "referrers", counted)
    return calls


@pytest.mark.parametrize("state", ["default", "personal", "locked", "project flag"])
def test_off_test_h_and_j_navigation_off_for_any_reason_is_the_one_refusal_and_no_read(
    world: Any, k: Any, places: Places, monkeypatch: pytest.MonkeyPatch, state: str
) -> None:
    calls = _spy(monkeypatch)
    hidden = whole(Session(world, k, configure(world), "bob").records(places.secret))
    app = configure(world)  # the project flag and bob's switch are unset: navigation is off
    if state != "default":
        put(world, "viewer.navigation.enabled", f"project:{PROJECT}", True)
        put(world, PANE, "user:bob", True)
        put(world, NAV, "user:bob", True)  # on, until the reason below turns it off
    if state == "personal":
        put(world, NAV, "user:bob", False)
    elif state == "locked":
        put(world, NAV, "company", False)
        lock(world, NAV)
    elif state == "project flag":
        put(world, "viewer.navigation.enabled", f"project:{PROJECT}", False)
    off = Session(world, k, app, "bob").records(places.open)
    assert whole(off) == hidden, state
    assert off.text == REFUSAL_TEXT
    assert calls == [], state  # the read function is never called


def test_the_pane_off_is_the_same_refusal_and_no_read(
    world: Any, k: Any, places: Places, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = _spy(monkeypatch)
    put(world, NAV, "user:bob", True)
    app = configure(world, allowed=False)
    off = Session(world, k, app, "bob").records(places.open)
    assert off.status_code == 404 and off.text == REFUSAL_TEXT
    assert calls == []


def test_navigation_on_is_the_control_and_the_read_is_called(
    world: Any, k: Any, places: Places, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = _spy(monkeypatch)
    app = configure(world)
    put(world, "viewer.navigation.enabled", f"project:{PROJECT}", True)
    put(world, PANE, "user:bob", True)
    put(world, NAV, "user:bob", True)
    assert Session(world, k, app, "bob").records(places.open).status_code == 200
    assert len(calls) == 1


# --- five readers ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("who", "may"), [("ctl", True), ("boss", True), ("bob", False), ("amy", False)]
)
def test_a_restricted_record_is_listed_only_for_the_readers_who_may_read_it(
    places: Places, on: Any, who: str, may: bool
) -> None:
    answer = on(who).records(places.open)
    assert answer.status_code == 200
    assert places.public_key in answer.text
    assert (places.restricted_key in answer.text) is may


def test_a_hidden_missing_other_project_or_garbage_place_is_the_same_refusal(
    places: Places, on: Any
) -> None:
    session = on("bob")
    cases = {
        "hidden": places.secret,
        "missing": f"tlf:1/m/{NEVER}@~?s={NEVER}",
        "other project": places.other,
        "garbage": "not a fragment",
        "empty": "",
        "no field": None,
    }
    answers = {name: whole(session.records(text)) for name, text in cases.items()}
    for name, shape in answers.items():
        assert shape[0] == 404 and shape[1] == REFUSAL_TEXT.encode(), name
    assert len({repr(v) for v in answers.values()}) == 1


def test_an_agent_token_is_the_middleware_401(world: Any, k: Any, places: Places, on: Any) -> None:
    bot = world.client(world.agent_token, app=on.app)
    headers = {"Origin": OWN, "X-CSRF-Token": k.expected_csrf(world.agent_token)}
    out = bot.post(URL, data={"fragment": places.open}, headers=headers)
    assert out.status_code == 401


# --- the count, the CSRF check and the path ---------------------------------------------------


def test_csrf_missing_or_wrong_is_the_csrf_refusal_and_nothing_is_counted(
    places: Places, on: Any
) -> None:
    session = on("bob")
    for headers in ({}, {"X-CSRF-Token": "wrong"}):
        out = session.client.post(
            URL, data={"fragment": places.open}, headers={"Origin": OWN, **headers}
        )
        assert out.status_code == 403 and out.json()["error"] == "csrf_refused"
    assert getattr(on.app.state, "viewer_records", None) is None  # the check ran before the count


def test_every_call_is_counted_and_an_over_limit_call_is_the_one_429(
    places: Places, on: Any
) -> None:
    session = on("bob")
    for _ in range(60):
        assert session.records("not a fragment").status_code == 404
    over = session.records(places.open)
    assert over.status_code == 429 and int(over.headers["retry-after"]) >= 1
    assert over.headers["cache-control"] == "no-store"


def test_a_get_of_the_path_is_the_404_catch_all(on: Any) -> None:
    assert on("bob").client.get(URL).status_code == 404
