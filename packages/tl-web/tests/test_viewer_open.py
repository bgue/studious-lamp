"""``POST /web/p/{project}/viewer/open``: the open packet and its signed addresses (P2-MOD2 S4).

Off-test (c) of ADR-0033 decision 10 closes here: with the pane off, for any reason, the call is the
one refusal. A world with a stored model on a public document, one on a restricted document, an
external model, a retired one and one of another project. Helpers of ``test_pane.py`` are loaded by
path (pytest runs in importlib mode).
"""

from __future__ import annotations

import importlib.util
import json
import logging
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from jsonschema import Draft202012Validator
from tl_api.auth import Forbidden
from tl_api.routes import viewer_bytes as vb
from tl_core import confidentiality as cf
from tl_core.auth import accounts, module_roles
from tl_core.auth.module_roles import normalise_word, require_command_access
from tl_core.auth.password import prepare_password
from tl_core.settings import set_setting, value_of
from tl_core.viewer.bytes_token import derive_key, token_id, verify_token
from tl_mod_documents.testing import DocumentsWorld
from tl_mod_models.module import COMMANDS
from tl_mod_models.names import VIEW
from tl_mod_models.resolve import REFUSAL_TEXT
from tl_web import csrf
from tl_web.app import mount
from tl_web.csrf import WebConfigError

_spec = importlib.util.spec_from_file_location(
    "pane_helpers", Path(__file__).with_name("test_pane.py")
)
assert _spec is not None and _spec.loader is not None
_h = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_h)
configure, put, lock = _h.configure, _h.put, _h.lock

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "docs").is_dir())
SCHEMA = json.loads(
    (ROOT / "docs/reference/viewer-contract/bridge-messages.schema.json").read_text(
        encoding="utf-8"
    )
)
OPEN = Draft202012Validator(
    {"$schema": SCHEMA["$schema"], "$defs": SCHEMA["$defs"], "$ref": "#/$defs/body_open"}
)
PROJECT = "P123"
SCOPE = f"project:{PROJECT}"
OWN = "http://127.0.0.1"
BASE = "https://tl.example.org"
LOCATOR = "https://files.example.com/plant/unit-1.ifc"
DATA = b"stored model bytes " * 100
SECRET_DATA = b"restricted model bytes"
NEVER = "01J9Z6Q4W3X2Y1V0T9S8R7Q6P9"
SPEC = {c.model.__name__: c for c in COMMANDS}
PANE = "ui.web.viewer_pane"
PUBLIC = {"url": BASE}  # what the stand-in for ``api.public_base_url`` answers
URL = f"/web/p/{PROJECT}/viewer/open"


def call(world: Any, who: str, name: str, scope: str = SCOPE, **fields: Any) -> Any:
    spec = SPEC[name]
    cmd = spec.model(actor=f"user:{who}", source="test", scope=scope, **fields)
    with world.backend(False) as uow:
        conn = uow.conn()
        require_command_access(conn, cmd)
        with cf.use_viewer(cf.viewer_for_actor(conn, cmd.actor)):
            return spec.handler(uow, cmd)


def frag(model: str, kind: str = "m", rev: str = "~") -> str:
    return f"tlf:1/{kind}/{model}@{rev}"


class Models:
    """What the tests open: ids of models, and the file of each stored one."""

    open: str
    secret: str
    external: str
    retired: str
    other_project: str
    file_open: str
    file_secret: str


@pytest.fixture(scope="module")
def models(world: Any, monkeypatch_module: pytest.MonkeyPatch) -> Models:
    found = Models()
    # ``api.public_base_url`` is a platform default only (no layer takes it): stand in for it
    real = value_of
    monkeypatch_module.setattr(
        vb,
        "value_of",
        lambda conn, key, **kw: (
            PUBLIC["url"] if key == vb.KEY_PUBLIC_BASE_URL else real(conn, key, **kw)
        ),
    )
    dw = DocumentsWorld(world.target, world.root / "docs")
    files: dict[str, str] = {}
    docs: dict[str, str] = {}
    with cf.system_view():
        dw.register("MOD-0001")
        dw.register("MOD-0002", confidentiality="restricted")
        for number, data in (("MOD-0001", DATA), ("MOD-0002", SECRET_DATA)):
            dw.create_revision(number)
            dw.attach(number, "A", data=data)
            dw.issue(number, "A")
            rev = dw.revision(number, "A")
            row = dw.rows("SELECT file_id FROM cur_files WHERE record_id = :r", r=rev.id)
            files[number] = str(row[0]["file_id"])
            docs[number] = dw.document(number).id
    found.file_open, found.file_secret = files["MOD-0001"], files["MOD-0002"]
    for attr, title, extra in (
        ("open", "Open stored", {"storage": "stored", "document_id": docs["MOD-0001"]}),
        (
            "secret",
            "Secret stored",
            {"storage": "stored", "document_id": docs["MOD-0002"]},
        ),
        ("external", "External", {"storage": "external", "locator": LOCATOR}),
        ("retired", "Retired", {"storage": "external", "locator": LOCATOR}),
    ):
        made = call(world, "ctl", "RegisterModel", title=title, **extra)
        setattr(found, attr, str(made.stream_id))
    call(world, "boss", "RetireModel", model_id=found.retired, reason="old")
    found.other_project = str(
        call(
            world, "ctl", "RegisterModel", scope="project:P999",
            title="Elsewhere", storage="external", locator=LOCATOR,
        ).stream_id
    )  # fmt: skip
    with world.backend(False) as uow:
        accounts.create_account(
            uow, username="sim1", display_name="Sim", kind="sim", roles=["user"],
            password=prepare_password("correct horse battery", username="sim1"), by="svc:test",
        )  # fmt: skip
    return found


class Session:
    def __init__(self, world: Any, k: Any, app: Any, name: str) -> None:
        _, self.token = world.sign_in(name)
        assert self.token, name
        self.client = world.client(self.token, app=app)
        self.headers = {"Origin": OWN, "X-CSRF-Token": k.expected_csrf(self.token)}

    def open(self, fragment: str | None, project: str = PROJECT, **more: str) -> Any:
        data = {} if fragment is None else {"fragment": fragment}
        return self.client.post(
            f"/web/p/{project}/viewer/open", data=data, headers={**self.headers, **more}
        )


@pytest.fixture
def on(world: Any, k: Any, models: Models) -> Any:
    """A signed-in session factory on a fresh app with the pane on (and a fresh counter)."""
    app = configure(world)

    def make(name: str = "bob") -> Session:
        return Session(world, k, app, name)

    make.app = app  # type: ignore[attr-defined]
    return make


def whole(response: Any) -> tuple[int, bytes, dict[str, str]]:
    return response.status_code, response.content, dict(response.headers)


# --- the packet ------------------------------------------------------------------------------


def test_a_stored_model_opens_as_a_valid_packet_whose_address_the_bytes_route_serves(
    world: Any, models: Models, on: Any
) -> None:
    session = on("bob")
    answer = session.open(frag(models.open))
    assert answer.status_code == 200
    assert answer.headers["cache-control"] == "no-store"
    packet = answer.json()
    assert list(OPEN.iter_errors(packet)) == []
    assert packet["fragment"] == frag(models.open)
    assert packet["capabilities"] == [] and packet["ttl_seconds"] == 300
    (source,) = packet["sources"]
    assert source["mode"] == "signed" and source["url"].startswith(f"{BASE}/viewer-bytes/")
    path = source["url"][len(BASE) :]
    bytes_answer = world.client(None, app=on.app).get(path)  # no cookie: the bytes route's own door
    assert bytes_answer.status_code == 200 and bytes_answer.content == DATA
    claims = verify_token(on.app.state.viewer_bytes_key, path.rpartition("/")[2], now=_now())
    assert claims is not None and claims.project == PROJECT and claims.file_id == models.file_open
    assert claims.account == world.principal("bob").account_id  # the signed-in account, not a name
    assert claims.expires_at - _now() <= 300


def _now() -> int:
    import time

    return int(time.time())


def test_an_external_model_hands_its_locator_over_unchanged(models: Models, on: Any) -> None:
    packet = on("bob").open(frag(models.external)).json()
    assert list(OPEN.iter_errors(packet)) == []
    assert packet["sources"] == [{"url": LOCATOR, "mode": "external"}]
    assert "ttl_seconds" not in packet


def test_the_ttl_row_sets_the_lifetime_and_the_address_is_read_at_use(
    world: Any, models: Models, on: Any
) -> None:
    session = on("bob")
    with world.backend(False) as uow:
        set_setting(
            uow, key="viewer.bytes_ttl_seconds", layer="company", value=600,
            actor="system:test", source="test", reason="t",
        )  # fmt: skip
    try:
        packet = session.open(frag(models.open)).json()
    finally:
        with world.backend(False) as uow:
            from tl_core.settings import reset_setting

            reset_setting(
                uow, key="viewer.bytes_ttl_seconds", layer="company",
                actor="system:test", source="test", reason="t",
            )  # fmt: skip
    assert packet["ttl_seconds"] == 600


def _set_cap(world: Any, value: int | None) -> None:
    """Write ``viewer.bytes_max_size`` at the company layer, or reset it (``value`` None)."""
    from tl_core.settings import reset_setting

    with world.backend(False) as uow:
        if value is None:
            reset_setting(
                uow, key="viewer.bytes_max_size", layer="company",
                actor="system:test", source="test", reason="t",
            )  # fmt: skip
        else:
            set_setting(
                uow, key="viewer.bytes_max_size", layer="company", value=value,
                actor="system:test", source="test", reason="t",
            )  # fmt: skip


def test_a_cap_equal_to_the_file_size_keeps_the_file_and_its_address_is_served(
    world: Any, models: Models, on: Any
) -> None:
    session = on("bob")
    _set_cap(world, len(DATA))
    try:
        packet = session.open(frag(models.open)).json()
    finally:
        _set_cap(world, None)
    (source,) = packet["sources"]
    path = source["url"][len(BASE) :]
    bytes_answer = world.client(None, app=on.app).get(path)  # the cap is inclusive
    assert bytes_answer.status_code == 200 and bytes_answer.content == DATA


def test_a_cap_under_the_file_size_refuses_as_an_unknown_fragment_and_issues_no_token(
    world: Any, models: Models, on: Any, caplog: pytest.LogCaptureFixture
) -> None:
    session = on("bob")
    unknown = "https://example.com/not-a-fragment"
    expected = whole(session.open(unknown))
    _set_cap(world, len(DATA) - 1)
    try:
        with caplog.at_level(logging.INFO):
            answer = session.open(frag(models.open))
    finally:
        _set_cap(world, None)
    assert whole(answer) == expected
    assert answer.status_code == 404 and answer.text == REFUSAL_TEXT
    assert not [r for r in caplog.records if "viewer open:" in r.getMessage()]


def test_an_external_model_keeps_its_locator_under_a_cap_of_one(
    world: Any, models: Models, on: Any
) -> None:
    session = on("bob")
    _set_cap(world, 1)
    try:
        packet = session.open(frag(models.external)).json()
    finally:
        _set_cap(world, None)
    assert packet["sources"] == [{"url": LOCATOR, "mode": "external"}]


def test_navigation_adds_the_one_capability_word_and_only_then(
    world: Any, models: Models, on: Any
) -> None:
    session = on("bob")
    assert session.open(frag(models.external)).json()["capabilities"] == []
    put(world, "viewer.navigation.enabled", f"project:{PROJECT}", True)
    put(world, "ui.web.viewer_navigation", "user:bob", True)
    try:
        assert session.open(frag(models.external)).json()["capabilities"] == ["navigate"]
    finally:
        put(world, "ui.web.viewer_navigation", "user:bob", False)


def test_a_call_writes_nothing(world: Any, models: Models, on: Any) -> None:
    session = on("bob")
    before = world.events()
    session.open(frag(models.open))
    session.open(frag(models.secret))
    session.open("junk")
    assert world.events() == before


# --- one refusal -----------------------------------------------------------------------------


def refusal_inputs(models: Models) -> dict[str, str | None]:
    return {
        "hidden": frag(models.secret),
        "missing": frag(NEVER),
        "unknown text": "https://example.com/not-a-fragment",
        "malformed": "tlf:1/m/" + "x" * 30 + "@~",
        "empty": "",
        "no field": None,
        "other project": frag(models.other_project),
        "stored drawing": frag(models.open, "d"),
        "retired": frag(models.retired),
        "unknown revision": frag(models.open, rev=NEVER),
        "huge": "tlf:1/m/" + "A" * 5000,
    }


def test_every_refusal_is_one_answer_byte_for_byte(world: Any, models: Models, on: Any) -> None:
    session = on("bob")
    answers = {name: session.open(text) for name, text in refusal_inputs(models).items()}
    for name, answer in answers.items():
        assert answer.status_code == 404 and answer.text == REFUSAL_TEXT, name
    shapes = {name: whole(answer) for name, answer in answers.items()}
    assert len({repr(v) for v in shapes.values()}) == 1, [
        n for n, v in shapes.items() if v != shapes["hidden"]
    ]


@pytest.mark.parametrize("state", ["default", "personal", "lock", "allowed"])
def test_off_test_c_the_pane_off_for_any_reason_is_the_one_refusal(
    world: Any, k: Any, models: Models, state: str
) -> None:
    hidden = whole(Session(world, k, configure(world), "bob").open(frag(models.secret)))
    good = frag(models.open)
    on_answer = Session(world, k, configure(world), "bob").open(good)
    assert on_answer.status_code == 200  # the control: the same call opens when the pane is on
    if state == "default":
        app = configure(world, allowed=None, enabled=None)
    elif state == "allowed":
        app = configure(world, allowed=False, enabled=None)
    else:
        app = configure(world)
        if state == "personal":
            put(world, PANE, "user:bob", False)
        else:
            put(world, PANE, "company", False)
            lock(world, PANE)
    off = Session(world, k, app, "bob").open(good)
    assert whole(off) == hidden, state
    assert off.text == REFUSAL_TEXT


def test_the_project_flag_off_and_another_project_are_the_one_refusal(
    world: Any, k: Any, models: Models
) -> None:
    hidden = whole(Session(world, k, configure(world), "bob").open(frag(models.secret)))
    app = configure(world, enabled=False, other=True)
    session = Session(world, k, app, "bob")
    assert whole(session.open(frag(models.open))) == hidden
    assert whole(session.open(frag(models.open), project="OTHER")) == hidden  # pane on there
    assert whole(session.open(frag(models.open), project="no such")) == hidden


def test_csrf_missing_or_wrong_is_the_csrf_refusal_and_nothing_is_counted(
    world: Any, k: Any, models: Models, on: Any
) -> None:
    session = on("bob")
    for headers in ({}, {"X-CSRF-Token": "wrong"}):
        out = session.client.post(
            URL, data={"fragment": frag(models.open)}, headers={"Origin": OWN, **headers}
        )
        assert out.status_code == 403 and out.json()["error"] == "csrf_refused"
    assert getattr(on.app.state, "viewer_opens", None) is None  # the check ran before the count
    foreign = session.client.post(
        URL,
        data={"fragment": frag(models.open)},
        headers={**session.headers, "Origin": "https://evil.example"},
    )
    assert foreign.status_code == 403


def test_an_agent_token_is_the_middleware_401(world: Any, k: Any, models: Models, on: Any) -> None:
    bot = world.client(world.agent_token, app=on.app)
    headers = {"Origin": OWN, "X-CSRF-Token": k.expected_csrf(world.agent_token)}
    out = bot.post(URL, data={"fragment": frag(models.open)}, headers=headers)
    assert out.status_code == 401
    assert getattr(on.app.state, "viewer_opens", None) is None


def test_without_a_session_the_call_is_not_reached(world: Any, models: Models, on: Any) -> None:
    out = world.client(None, app=on.app).post(
        URL, data={"fragment": frag(models.open)}, headers={"Origin": OWN}
    )
    assert out.status_code in (303, 401)


# --- the count -------------------------------------------------------------------------------


def test_every_call_is_counted_refused_ones_too_and_never_refunded(
    world: Any, models: Models, on: Any
) -> None:
    session = on("bob")
    for _ in range(60):
        assert session.open("not a fragment").status_code == 404
    over = session.open("not a fragment")
    assert over.status_code == 429 and int(over.headers["retry-after"]) >= 1
    good = session.open(frag(models.open))  # a good fragment past the limit is the same 429
    assert good.status_code == 429 and good.content == over.content
    assert good.headers["cache-control"] == "no-store"
    other = on("ctl")  # another session: its own budget
    assert other.open(frag(models.open)).status_code == 200


def test_good_calls_count_as_much_as_refused_ones(world: Any, models: Models, on: Any) -> None:
    session = on("bob")
    for i in range(60):
        session.open(frag(models.external) if i % 2 else "junk")
    assert session.open(frag(models.external)).status_code == 429


def test_the_address_limit_is_240_and_the_session_limit_60() -> None:
    from tl_web import viewer_open

    assert (viewer_open.OPEN_LIMIT_SESSION, viewer_open.OPEN_LIMIT_ADDRESS) == (60, 240)


# --- five readers ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("who", "may"),
    [("bob", False), ("ctl", True), ("boss", True), ("amy", False)],
)
def test_a_restricted_stored_model_opens_only_for_the_readers_who_may_read_it(
    world: Any, k: Any, models: Models, on: Any, who: str, may: bool
) -> None:
    session = on(who)
    answer = session.open(frag(models.secret))
    if may:
        assert answer.status_code == 200
        (source,) = answer.json()["sources"]
        path = source["url"][len(BASE) :]
        assert world.client(None, app=on.app).get(path).content == SECRET_DATA
    else:
        missing = session.open(frag(NEVER))
        assert whole(answer) == whole(missing)
    # the public stored model opens for everyone who is a person
    assert on(who).open(frag(models.open)).status_code == 200


def test_a_reader_without_the_models_view_word_gets_the_one_refusal_and_a_holder_opens(
    world: Any, models: Models, on: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Same word, same read (ADR-0023 as amended): the word ``models.view`` that ``GET /models``
    asks. A reader whose Models role resolves to none gets the refusal of a hidden or absent model,
    from ``viewer/open`` and, for a token issued before, from the bytes route."""
    session = on("bob")
    held = session.open(frag(models.open))
    assert held.status_code == 200
    path = held.json()["sources"][0]["url"][len(BASE) :]
    anon = world.client(None, app=on.app)
    assert anon.get(path).content == DATA
    nothing = whole(session.open(frag(NEVER)))
    real = module_roles.holds_word

    def revoked(conn: Any, holder: Any, **kwargs: Any) -> bool:
        return False if kwargs["module"] == "models" else real(conn, holder, **kwargs)

    monkeypatch.setattr(module_roles, "holds_word", revoked)
    for fragment in (frag(models.open), frag(models.external), frag(models.secret), frag(NEVER)):
        assert whole(session.open(fragment)) == nothing, fragment
    assert anon.get(path).status_code == 404  # the token issued before: read again, refused
    assert anon.get(path, headers={"Range": "bytes=0-4"}).content == b"not found"
    monkeypatch.setattr(module_roles, "holds_word", real)
    assert session.open(frag(models.open)).status_code == 200  # the reader with the word opens it
    assert anon.get(path).content == DATA


def test_a_legacy_hook_that_refuses_is_the_one_refusal_not_a_403(
    models: Models, on: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``create_app(authorize_hook=...)`` raises ``tl_api.auth.Forbidden``: the one refusal."""
    session = on("bob")
    nothing = whole(session.open(frag(NEVER)))

    def deny(actor: str, action: str, resource: str) -> None:
        raise Forbidden("no")

    monkeypatch.setattr(on.app.state.ctx, "authorize", deny)
    assert whole(session.open(frag(models.open))) == nothing


def test_the_models_view_word_is_asked_for_the_project_of_the_path(
    models: Models, on: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[tuple[str, str, str]] = []
    real = module_roles.holds_word

    def spy(conn: Any, holder: Any, **kwargs: Any) -> bool:
        asked.append((kwargs["scope"], kwargs["module"], kwargs["word"]))
        return real(conn, holder, **kwargs)

    monkeypatch.setattr(module_roles, "holds_word", spy)
    assert on("bob").open(frag(models.open)).status_code == 200
    assert set(asked) == {(SCOPE, "models", normalise_word(VIEW))}, asked


def test_a_simulator_account_has_no_pane_so_it_gets_the_one_refusal(
    models: Models, on: Any
) -> None:
    """The simulator is the only non-person with a web session: ``request_person`` is ``None``."""
    session = on("sim1")
    assert whole(session.open(frag(models.open))) == whole(session.open(frag(NEVER)))


# --- the address to sign for -----------------------------------------------------------------


def test_with_no_public_address_dev_uses_the_request_base_and_else_the_refusal(
    world: Any, k: Any, models: Models, on: Any
) -> None:
    PUBLIC["url"] = ""
    try:
        _, token = world.sign_in("bob")
        secure = world.client(token, base="https://tl.local", app=on.app)
        headers = {"Origin": "https://tl.local", "X-CSRF-Token": k.expected_csrf(token)}
        out = secure.post(URL, data={"fragment": frag(models.open)}, headers=headers)
        assert out.status_code == 200
        assert out.json()["sources"][0]["url"].startswith("https://tl.local/viewer-bytes/")
        with patch("tl_web.viewer_open.in_dev", return_value=False):
            refused = secure.post(URL, data={"fragment": frag(models.open)}, headers=headers)
            assert refused.status_code == 404 and refused.text == REFUSAL_TEXT
            external = secure.post(URL, data={"fragment": frag(models.external)}, headers=headers)
            assert external.status_code == 200  # nothing to sign for an external model
    finally:
        PUBLIC["url"] = BASE


def test_an_issue_is_logged_without_the_token(
    world: Any, models: Models, on: Any, caplog: pytest.LogCaptureFixture
) -> None:
    session = on("bob")
    with caplog.at_level(logging.INFO):
        packet = session.open(frag(models.open)).json()
    url = packet["sources"][0]["url"]
    token = url.rpartition("/")[2]
    lines = [r.getMessage() for r in caplog.records if r.name == "tl_web.viewer_open"]
    (line,) = lines
    for needle in (
        "actor=user:bob", f"project={PROJECT}", f"model={models.open}", f"file={models.file_open}",
        "expires=", f"token_id={token_id(token)}",
    ):  # fmt: skip
        assert needle in line, needle
    assert token not in "\n".join(
        r.getMessage() for r in caplog.records if not r.name.startswith("httpx")
    )


# --- the key ---------------------------------------------------------------------------------


def test_the_key_is_derived_once_at_mount_and_read_from_app_state_only(
    world: Any, k: Any, models: Models
) -> None:
    configure(world)
    with patch("tl_web.app.derive_key", wraps=derive_key) as spy:
        app = world.make_app()
        assert spy.call_count == 1
        session = Session(world, k, app, "bob")
        for _ in range(3):
            assert session.open(frag(models.open)).status_code == 200
        url = session.open(frag(models.open)).json()["sources"][0]["url"]
        assert world.client(None, app=app).get(url[len(BASE) :]).status_code == 200
        assert spy.call_count == 1  # no request derived a key again
    assert app.state.viewer_bytes_key == derive_key(app.state.web_secret)
    app.state.viewer_bytes_key = b"y" * 32  # the route reads app.state and nothing else
    assert world.client(None, app=app).get(url[len(BASE) :]).status_code == 404


def test_a_short_or_missing_web_secret_outside_dev_fails_the_start(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TL_ENV", "prod")
    monkeypatch.delenv("TL_WEB_SECRET", raising=False)
    app = FastAPI()
    with pytest.raises(WebConfigError):
        mount(app)
    monkeypatch.setenv("TL_WEB_SECRET", "short")
    with pytest.raises(WebConfigError):
        mount(app)
    assert not hasattr(app.state, "viewer_bytes_key")
    assert csrf.load_secret({"TL_WEB_SECRET": "z" * 32}) == b"z" * 32
