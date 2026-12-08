"""tl-web test harness: a ledger with something of every class in it, five readers, sessions.

pytest runs in importlib mode (root pyproject), so a test module cannot import a sibling. Everything
the tests share is a fixture here: the ``World`` (ledger, file service, app, readers), the sign-in
client, the PDF upload and the ``htmlkit`` reader (``htmlkit.py`` is a file, loaded by the fixture
through ``importlib.util.spec_from_file_location``). Do not add ``__init__.py`` here.

The ledger is ``seed_hidden_world`` (project ``P123``: correspondence items of four classes, a
privileged and an open RFI, a commercial item, a restricted and an open document, files) plus a few
more RFIs the page tests need (awaiting, closed, draft, restricted, a planted-markup one, and one in
another project). ``MAY_READ`` is the table of the JSON walk in
``packages/tl-api/tests/test_confidentiality_walk.py`` (five readers); ``bob`` is the plain user,
``ctl`` the document controller, ``boss`` the admin, ``amy`` the person named on the privileged
items and ``bot`` the agent.

A world is built once per test module (``world``, read-only tests) or once per test
(``fresh_world``, tests that sign in, sign out, lock an account or run a command). It runs on
SQLite only. The adapter fixtures of the root ``conftest.py`` are usable (``build_world`` takes
any ``DbTarget``), but ``seed_hidden_world`` itself fails on Postgres in this environment before
any web code runs (``AttachFile needs the user access word``; the JSON walk of tl-api,
``test_confidentiality_walk[postgres]``, errors the same way), so no test here is marked
``parity`` (see the report).
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import hmac
import importlib.util
import io
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from tl_adapters.backend import open_backend
from tl_adapters.db import DbTarget, create_schema
from tl_adapters.objectstore.fs import FsObjectStore
from tl_api.app import create_app
from tl_api.ratelimit import SourceLimiter
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_core import confidentiality as cf
from tl_core.auth import accounts, sessions
from tl_core.auth.password import prepare_password
from tl_core.confidentiality import use_viewer, viewer_for
from tl_core.files.service import CompleteUpload, FileService, RegisterUpload
from tl_mod_correspondence.confseed import Hidden, seed_hidden_world
from tl_mod_correspondence.testing import CorrWorld
from tl_mod_requisitions.commands import RaiseRequisition
from tl_tui.action_ui import ENVELOPE, FormField
from tl_tui.create_ui import CreateUi
from tl_web import present
from tl_web.reads import WebReadClient

HERE = Path(__file__).resolve().parent
SECRET = "web-secret-for-tests-0123456789abcdef-0123456789"  # 47 bytes
PASSWORD = "correct horse battery"
OWN = "http://127.0.0.1"
PROJECT = "P123"
SCOPE = f"project:{PROJECT}"
NEVER = "01J000000000000000000000"  # an id nothing has
#: The policy of the spec (section 5), written out again so a change of the code shows here.
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "worker-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
    "form-action 'self'"
)
PLANTED = 'Plant <i>bold</i> & "quoted"'

#: name -> (roles, kind). ``bob`` is the plain user of the scripts' ``alice``.
ACCOUNTS: dict[str, tuple[list[Any], Any]] = {
    "bob": (["user"], "person"),
    "ctl": (["document_controller"], "person"),
    "boss": (["admin"], "person"),
    "amy": (["user"], "person"),
    "bot": (["user"], "agent"),
}
#: What each reader may read, by the kinds of ``seed_hidden_world`` (the table of the JSON walk in
#: ``packages/tl-api/tests/test_confidentiality_walk.py``). The admin is a controller: no agent
#: and no privilege. Only the accounts named on a privileged item read it. A class nobody knows is
#: read by nobody.
MAY_READ: dict[str, set[str]] = {
    "bob": {"open"},
    "ctl": {
        "open", "restricted", "privileged", "document", "file", "commercial", "secret_rfi",
    },
    "boss": {"open", "restricted", "document", "file", "commercial"},
    "amy": {"open", "privileged", "secret_rfi"},
    "bot": {"open"},
}  # fmt: skip
READERS = tuple(MAY_READ)


def iter_routes(routes: Any, prefix: str = "") -> Iterator[tuple[str, Any]]:
    """``(path, route)`` of every real route, through the wrappers of included routers.

    FastAPI 0.14x keeps an included router as one ``_IncludedRouter`` entry of ``app.routes``
    (``original_router``, ``include_context.prefix``); older versions listed the routes flat.
    """
    for route in routes:
        inner = getattr(route, "original_router", None)
        if inner is not None:
            yield from iter_routes(inner.routes, prefix + route.include_context.prefix)
        elif hasattr(route, "path"):
            yield prefix + route.path, route


def web_routes(app: Any, methods: set[str] | None = None) -> list[tuple[str, str]]:
    """``(method, path template)`` of every route under ``/web`` with a method of ``methods``
    (all of them when ``None``), sorted. The static mount has no methods and is left out."""
    found: set[tuple[str, str]] = set()
    for path, route in iter_routes(app.routes):
        verbs = getattr(route, "methods", None)
        if not path.startswith("/web") or not verbs:
            continue
        for method in verbs if methods is None else verbs & methods:
            found.add((method, path))
    return sorted(found)


def make_pdf(pages: int = 1, width: float = 300) -> bytes:
    """A small real PDF (pypdfium2), for the page-1 renderer and the viewer."""
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument.new()
    for _ in range(pages):
        document.new_page(width, 400)
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def expected_csrf(session_token: str, secret: str = SECRET) -> str:
    """base64url(HMAC-SHA256(secret, "csrf|" + sha256(session_token))), no padding (spec 5)."""
    message = b"csrf|" + hashlib.sha256(session_token.encode()).hexdigest().encode()
    mac = hmac.new(secret.encode(), message, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).rstrip(b"=").decode()


def cookie_attrs(raw: str) -> set[str]:
    return {part.strip() for part in raw.split(";")[1:]}


@dataclass
class Web:
    """A signed-in client: the cookie, the session token, and the CSRF token of that session."""

    client: TestClient
    token: str
    csrf: str

    def headers(self, **more: str) -> dict[str, str]:
        """The headers of an unsafe request: own Origin and the CSRF token."""
        return {"Origin": OWN, "X-CSRF-Token": self.csrf, **more}


@dataclass
class World:
    target: DbTarget
    root: Path
    backend: Any
    app: Any
    service: FileService
    store: FsObjectStore
    hidden: Hidden
    settings: ApiSettings
    ids: dict[str, str] = field(default_factory=dict)  # kind -> record id (hidden world and extras)
    numbers: dict[str, str] = field(default_factory=dict)  # kind -> number or key
    agent_token: str = ""
    answers: list[Any] = field(default_factory=list)  # every response a client of this world saw
    corr: Any = None
    _clients: list[TestClient] = field(default_factory=list)

    # --- clients ------------------------------------------------------------------------------

    def client(
        self,
        cookie: str | None = None,
        *,
        bearer: str | None = None,
        base: str = OWN,
        raises: bool = True,
        app: Any = None,
    ) -> TestClient:
        client = TestClient(
            app or self.app, base_url=base, follow_redirects=False, raise_server_exceptions=raises
        )
        if cookie is not None:
            client.headers["Cookie"] = f"tl_session={cookie}"
        if bearer is not None:
            client.headers["Authorization"] = f"Bearer {bearer}"
        original = client.request

        def recording(*args: Any, **kwargs: Any) -> Any:
            response = original(*args, **kwargs)
            self.answers.append(response)
            return response

        client.request = recording  # type: ignore[method-assign]
        self._clients.append(client)
        return client

    def sign_in(self, name: str, password: str = PASSWORD) -> tuple[Any, str]:
        """``(response, token)`` of ``POST /web/sign-in``; the token is '' when no cookie came."""
        response = self.client().post(
            "/web/sign-in",
            data={"username": name, "password": password},
            headers={"Origin": OWN},
        )
        raw = response.headers.get("set-cookie", "")
        return response, raw.split(";")[0].partition("=")[2]

    def web(self, name: str) -> Web:
        """A client with a web session of ``name`` (the agent: its token in the cookie)."""
        if name == "bot":
            return Web(
                self.client(self.agent_token), self.agent_token, expected_csrf(self.agent_token)
            )
        response, token = self.sign_in(name)
        assert response.status_code == 303 and token, f"sign-in of {name}: {response.status_code}"
        return Web(self.client(token), token, expected_csrf(token))

    def token(self, name: str) -> str:
        """A session token (also valid as a bearer) of a person; the agent token for ``bot``."""
        if name == "bot":
            return self.agent_token
        return sessions.sign_in(self.backend, username=name, password=PASSWORD)[1]

    def api(self, name: str) -> TestClient:
        """A client with ``name``'s bearer token (the JSON API)."""
        return self.client(bearer=self.token(name))

    def reads(self, name: str) -> WebReadClient:
        """A ``WebReadClient`` built the way a request builds it: inside the viewer's context."""
        principal = self.app.state.ctx.resolver.resolve(self.token(name))
        assert principal is not None, name
        with use_viewer(viewer_for(principal)):
            return WebReadClient(self.app.state.ctx, principal)

    def principal(self, name: str) -> Any:
        principal = self.app.state.ctx.resolver.resolve(self.token(name))
        assert principal is not None, name
        return principal

    # --- the ledger ---------------------------------------------------------------------------

    def events(self) -> int:
        return int(self.corr.scalar("SELECT count(*) FROM events"))

    def upload(
        self,
        record_id: str,
        filename: str,
        data: bytes,
        content_type: str = "application/pdf",
        *,
        scope: str = SCOPE,
    ) -> str:
        """A file registered and completed on ``record_id`` as the module that owns it (id back)."""
        with cf.system_view():
            with self.backend(False) as uow:
                ticket = self.service.register_upload(
                    uow,
                    RegisterUpload(
                        actor="user:ctl", source="test", scope=scope, record_id=record_id,
                        slot=None, filename=filename, content_type=content_type, size=len(data),
                        sha256=hashlib.sha256(data).hexdigest(),
                    ),
                    by_module=True,
                )  # fmt: skip
            with self.backend(False) as uow:
                done = self.service.complete_upload(
                    uow,
                    CompleteUpload(
                        actor="user:ctl", source="test", scope=scope, upload_id=ticket.upload_id
                    ),
                    io.BytesIO(data),
                    by_module=True,
                )
        return done.file_id

    def close(self) -> None:
        for client in self._clients:
            with contextlib.suppress(Exception):
                client.close()
        self.backend.close()

    def make_app(self, limiter: SourceLimiter | None = None) -> Any:
        return create_app(
            self.backend,
            settings=self.settings,
            tokens=TokenStore(self.settings.tokens_path),
            files_service=self.service,
            object_store=self.store,
            # no check here trips the per-source limit, unless a test passes a small one
            source_limiter=limiter or SourceLimiter(10_000),
        )


def build_world(target: DbTarget, root: Path, *, seeded: bool = True) -> World:
    """The ledger, the accounts, the app; ``seeded=False`` stops after the accounts."""
    create_schema(target)
    backend = open_backend(target)
    # the store the documents seeder writes its files to (``DocumentsWorld``: root/"docs", secret s)
    store = FsObjectStore(root / "docs", secret=b"s")
    service = FileService(store, secret=b"s", scan_inline=True)
    agent_token = ""
    with backend(False) as uow:
        for name, (roles, kind) in ACCOUNTS.items():
            made = accounts.create_account(
                uow, username=name, display_name=name.title(), kind=kind, roles=roles,
                password=prepare_password(PASSWORD, username=name) if kind == "person" else None,
                by="svc:test",
            )  # fmt: skip
            if kind == "agent":
                _, agent_token = accounts.issue_agent_token(
                    uow, account_id=made.account_id, label="web-tests",
                    expires_at=datetime.now(UTC) + timedelta(days=1), by="svc:test",
                )  # fmt: skip
    settings = ApiSettings(db_path=root / "tl.db", tokens_path=root / "tokens.json")
    corr = CorrWorld(target, root / "corr-extra")
    hidden = seed_hidden_world(target, service, root) if seeded else Hidden({}, {}, {})
    world = World(
        target, root, backend, None, service, store, hidden, settings,
        ids=dict(hidden.ids), numbers=dict(hidden.numbers), agent_token=agent_token, corr=corr,
    )  # fmt: skip
    if seeded:
        _extra_rfis(world)
    world.app = world.make_app()
    return world


def _extra_rfis(world: World) -> None:
    """The RFIs the page tests need beyond the hidden world's two (0001 open, 0002 secret)."""
    make = world.corr.forge_technical
    for key, number, kwargs in (
        ("waiting", "P123-RFI-0003",
         {"subject": "Awaiting RFI", "state": "Awaiting response", "subtype": "tq"}),
        ("closed", "P123-RFI-0004", {"subject": "Closed RFI, no actions", "state": "Closed"}),
        ("draft", "P123-RFI-0005", {"subject": "Draft RFI", "state": "Draft"}),
        ("restricted_rfi", "P123-RFI-0006",
         {"subject": "RESTSECRET subject", "state": "Awaiting response",
          "confidentiality": "restricted"}),
        ("planted", "P123-RFI-0007",
         {"subject": PLANTED, "state": "Awaiting response", "question": "Why <u>this</u>?"}),
    ):  # fmt: skip
        world.ids[key] = make(number, scope=SCOPE, **kwargs)
        world.numbers[key] = number
    world.ids["other"] = make(
        "OTH-RFI-0001", subject="Other project", state="Draft", scope="project:OTHER"
    )
    world.numbers["other"] = "OTH-RFI-0001"


@pytest.fixture(autouse=True)
def _web_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Test mode, a long web secret, no leftovers from the shell, a private picture cache."""
    monkeypatch.setenv("TL_ENV", "test")
    monkeypatch.setenv("TL_WEB_SECRET", SECRET)
    for name in ("TL_WEB", "TL_WEB_ORIGIN", "TL_PROJECT", "TL_SCHEMA_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))


@pytest.fixture(scope="session")
def k() -> SimpleNamespace:
    """The constants and small helpers the tests share (a test module cannot import conftest)."""
    return SimpleNamespace(
        OWN=OWN, PASSWORD=PASSWORD, SECRET=SECRET, CSP=CSP, NEVER=NEVER, PROJECT=PROJECT,
        SCOPE=SCOPE, PLANTED=PLANTED, MAY_READ=MAY_READ, READERS=READERS,
        expected_csrf=expected_csrf, cookie_attrs=cookie_attrs, web_routes=web_routes,
        iter_routes=iter_routes, make_pdf=make_pdf,
    )  # fmt: skip


@pytest.fixture(scope="session")
def htmlkit() -> ModuleType:
    """The HTML reader of ``htmlkit.py``, loaded by path (no sibling imports in importlib mode)."""
    spec = importlib.util.spec_from_file_location("tl_web_tests_htmlkit", HERE / "htmlkit.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def walk() -> ModuleType:
    """``walk.py``: the table of routes the walks go through (``WALK``, ``NO_RECORD_TEXT``)."""
    spec = importlib.util.spec_from_file_location("tl_web_tests_walk", HERE / "walk.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["tl_web_tests_walk"] = module  # a frozen dataclass looks its module up here
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def world(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch_module: pytest.MonkeyPatch
) -> Iterator[World]:
    """The seeded world, built once per test module. Read-only tests only."""
    root = tmp_path_factory.mktemp("web-world")
    monkeypatch_module.setenv("XDG_CACHE_HOME", str(root / "cache"))
    built = build_world(root / "tl.db", root)
    try:
        yield built
    finally:
        built.close()


@pytest.fixture
def fresh_world(tmp_path: Path) -> Iterator[World]:
    """A seeded world for this test alone (it signs in, locks, signs out or runs a command)."""
    built = build_world(tmp_path / "tl.db", tmp_path)
    try:
        yield built
    finally:
        built.close()


@pytest.fixture
def light_world(tmp_path: Path) -> Iterator[World]:
    """The accounts and the app, no records: the foundation tests (sign-in, CSRF, headers)."""
    built = build_world(tmp_path / "tl.db", tmp_path, seeded=False)
    try:
        yield built
    finally:
        built.close()


@pytest.fixture(scope="module")
def monkeypatch_module() -> Iterator[pytest.MonkeyPatch]:
    """A ``MonkeyPatch`` that lives as long as the module (the module-scoped world needs one)."""
    patch = pytest.MonkeyPatch()
    patch.setenv("TL_ENV", "test")
    patch.setenv("TL_WEB_SECRET", SECRET)
    for name in ("TL_WEB", "TL_WEB_ORIGIN", "TL_PROJECT", "TL_SCHEMA_DIR"):
        patch.delenv(name, raising=False)
    try:
        yield patch
    finally:
        patch.undo()


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Every child process the page-1 renderer starts (the list grows as the test goes)."""
    calls: list[list[str]] = []
    real = subprocess.Popen

    def spy(argv: Any, *args: Any, **kwargs: Any) -> Any:
        calls.append(list(argv))
        return real(argv, *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", spy)
    return calls


@pytest.fixture
def copies(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every private copy of a file's bytes made for the renderer."""
    made: list[str] = []
    real = tempfile.TemporaryDirectory

    def spy(*args: Any, **kwargs: Any) -> Any:
        made.append(str(kwargs.get("prefix", "")))
        return real(*args, **kwargs)

    monkeypatch.setattr(tempfile, "TemporaryDirectory", spy)
    return made


# --- forms (V3-F3): templates, an inspection with a pinned checklist, drafts ------------------

PLANT = "</script><script>alert(1)</script><!-- \"q\" 's' & <img src=x onerror=alert(2)>"
INSP_QUESTIONS: list[dict[str, Any]] = [
    {
        "id": "q1", "text": "Gauge fitted?", "kind": "yes_no_na", "required": True, "unit": None,
        "min": None, "max": None, "choices": None, "fails_when": "no",
    },
    {
        "id": "q2", "text": "Test pressure", "kind": "number", "required": False, "unit": "bar",
        "min": 1, "max": 10, "choices": None, "fails_when": "out_of_range",
    },
]  # fmt: skip


def form_field(
    fid: str, kind: str = "text", *, required: bool = True, **more: Any
) -> dict[str, Any]:
    """One format 2 question with every key written out."""
    base: dict[str, Any] = {
        "id": fid, "text": f"Question {fid}", "kind": kind, "required": required, "unit": None,
        "min": None, "max": None, "choices": None, "fails_when": None, "section": None,
        "help": None, "visible_when": None,
    }  # fmt: skip
    base.update(more)
    return base


@dataclass
class FormsWorld:
    """A ``World`` with forms: ids by name, and ``run`` to act as a person through the commands."""

    world: World
    ids: dict[str, str]
    keys: dict[str, str]
    run: Callable[..., Any]


def _forms_world(world: World) -> FormsWorld:
    from tl_core.auth.module_roles import require_command_access
    from tl_core.modules import module_commands

    table = {c.name: c for c in module_commands()}

    def run(who: str, name: str, scope: str = SCOPE, **fields: Any) -> Any:
        row = table[name]
        cmd = row.model(actor=f"user:{who}", source="test", scope=scope, **fields)
        with world.backend(False) as uow:
            conn = uow.conn()
            require_command_access(conn, cmd)
            with use_viewer(cf.viewer_for_actor(conn, cmd.actor)):
                return row.handler(uow, cmd)

    ids: dict[str, str] = {}
    keys: dict[str, str] = {}

    def template(name: str, title: str, fields: list[dict[str, Any]], publish: bool = True) -> None:
        made = run("boss", "DraftFormTemplate", scope="company", title=title, fields=fields)
        if publish:
            run("boss", "PublishFormTemplate", scope="company", template_id=made.stream_id)
        ids[name] = str(made.stream_id)

    template(
        "talk", "Toolbox talk",
        [form_field("topic"), form_field("count", "number", required=False, min=0, max=100),
         form_field("pic", "photo", required=False)],
    )  # fmt: skip
    template(
        "plant", PLANT,
        [form_field("topic", text=PLANT, help=PLANT),
         form_field("pick", "choice", required=False, text=PLANT, choices=[PLANT, "b"])],
    )  # fmt: skip
    template("unpublished", "Not yet", [form_field("topic")], publish=False)
    checklist = str(
        run("bob", "CreateChecklist", title="Pre-check", questions=INSP_QUESTIONS).stream_id
    )
    run("boss", "PublishChecklist", checklist=checklist)
    ids["checklist"] = checklist

    def inspection(name: str, who: str, subject: str) -> None:
        item = str(
            run(who, "PlanInspection", subject_id=subject, title=f"Inspection {name}",
                point="hold").stream_id
        )  # fmt: skip
        run(who, "ScheduleInspection", inspection=item, checklist=checklist,
            scheduled_for="2026-12-01", inspector="M. Okafor")  # fmt: skip
        ids[f"insp_{name}"] = item
        with world.backend(True) as uow:
            keys[f"insp_{name}"] = str(
                uow.conn()
                .execute(text("SELECT key FROM cur_core_record WHERE id = :i"), {"i": item})
                .scalar_one()
            )

    inspection("open", "bob", world.ids["open"])
    inspection("done", "bob", world.ids["open"])
    inspection("hidden", "ctl", world.ids["privileged"])
    return FormsWorld(world, ids, keys, run)


@pytest.fixture
def forms_world(fresh_world: World) -> FormsWorld:
    """A world of its own with the forms above (tests that write)."""
    return _forms_world(fresh_world)


@pytest.fixture(scope="module")
def forms_world_ro(world: World) -> FormsWorld:
    """The module's read-only world with the same forms (tests that only read)."""
    return _forms_world(world)


# --- requisitions (P2-VP1): IWPs, requisitions and work orders, one of them hidden ------------


REQ_MARKS = {"open": "OPENREQ-4417", "approved": "APPRREQ-5528", "hidden": "RESTREQ-7731"}


@dataclass
class ReqWorld:
    """A ``World`` with requisitions: an open IWP, another, a restricted one, and a requisition
    for each (the restricted one is read by a cleared reader only: ``ctl`` and ``boss``).

    ``reqs`` runs commands as a person (``tl_testkit.requisitions.req_world.World``). Every account
    role derives the ``user`` role in every module, so no live person lacks ``requisitions.view``
    by roles: ``vic`` is a user whom a test refuses the word (``without_word``); ``vera`` holds
    ``viewer`` on requisitions by a grant (reads, may not raise)."""

    world: World
    reqs: Any
    iwp: dict[str, str] = field(default_factory=dict)  # open, other, hidden -> record id
    iwp_key: dict[str, str] = field(default_factory=dict)  # -> the IWP's number
    req: dict[str, str] = field(default_factory=dict)  # open, approved, hidden -> key
    req_id: dict[str, str] = field(default_factory=dict)  # -> record id
    wo: dict[str, str] = field(default_factory=dict)  # approved, hidden -> work order key
    wo_id: dict[str, str] = field(default_factory=dict)
    marks: dict[str, str] = field(default_factory=lambda: dict(REQ_MARKS))  # the subjects' words


REQ_CLASS_TABLE = "p2vp1_class"
REQ_MISSING = "P123-REQ-LAB-9999"


def _req_world(world: World, patch: pytest.MonkeyPatch) -> ReqWorld:
    from tl_core import modules as tl_modules
    from tl_core.modules import ConfidentialSource

    req_mod = importlib.import_module("tl_testkit.requisitions.req_world")
    awp_mod = importlib.import_module("tl_testkit.awp.awp_world")
    reqs = req_mod.World(world.target)
    awp = awp_mod.World(world.target)
    for name, roles in (("ada", ("admin",)), ("uma", ("user",)), ("rob", ("user",))):
        reqs.person(name, roles)
    reqs.person("sue", ("user",), grant="superuser")
    reqs.person("vic", ("user",))  # holds the word by role: a test takes it away (``without_word``)
    reqs.person("vera", ("user",), grant="viewer")
    awp.editions()
    rw = ReqWorld(world, reqs)
    for name in ("open", "other", "hidden"):
        rw.iwp[name] = awp.iwp(f"IWP {name}")
        rw.iwp_key[name] = str(
            reqs.rows("SELECT key FROM cur_core_record WHERE id = :i", i=rw.iwp[name])[0]["key"]
        )

    def raised(name: str, who: str, iwp: str) -> None:
        body = {"subject": f"Pipefitters {REQ_MARKS[name]}"}
        rid = reqs.raise_labor(who, body=body, for_record_id=rw.iwp[iwp])
        rw.req_id[name] = rid
        rw.req[name] = str(
            reqs.rows("SELECT key FROM cur_core_record WHERE id = :i", i=rid)[0]["key"]
        )

    raised("open", "uma", "open")
    raised("approved", "rob", "other")
    raised("hidden", "ada", "hidden")
    for name in ("approved", "hidden"):  # the approver reads them before the class table is in
        reqs.call(
            "sue", "ApproveRequisition",
            requisition=rw.req_id[name], expected_version=reqs.version(rw.req_id[name]),
        )  # fmt: skip
        wid = reqs.work_order_of(rw.req_id[name])
        rw.wo_id[name] = wid
        rw.wo[name] = str(
            reqs.rows("SELECT key FROM cur_core_record WHERE id = :i", i=wid)[0]["key"]
        )
    # the class source goes in after the seed (a restricted IWP is read by a cleared reader only;
    # a requisition and its work order inherit the class of the IWP they serve)
    with world.backend(False) as uow:
        conn = uow.conn()
        conn.execute(text(f"CREATE TABLE {REQ_CLASS_TABLE} (id TEXT PRIMARY KEY, cls TEXT)"))
        for name, record in rw.iwp.items():
            cls = "restricted" if name == "hidden" else "internal"
            conn.execute(
                text(f"INSERT INTO {REQ_CLASS_TABLE} (id, cls) VALUES (:i, :c)"),
                {"i": record, "c": cls},
            )
    source = ConfidentialSource(
        record_types=frozenset({"awp.IWP"}),
        table=REQ_CLASS_TABLE, id_column="id", class_column="cls",
    )  # fmt: skip
    original = tl_modules.confidential_sources
    patch.setattr(cf, "confidential_sources", lambda: [*original(), source])
    return rw


@pytest.fixture
def req_world(fresh_world: World, monkeypatch: pytest.MonkeyPatch) -> ReqWorld:
    """A world of its own with requisitions (tests that write)."""
    return _req_world(fresh_world, monkeypatch)


@pytest.fixture(scope="module")
def req_world_ro(world: World, monkeypatch_module: pytest.MonkeyPatch) -> ReqWorld:
    """The module's read-only world with the same requisitions (tests that only read)."""
    return _req_world(world, monkeypatch_module)


# --- a test-only create form: the worked example T01a promotes (P2-VP1-S1) --------------------

LABOUR_LABEL = "Raise a labour requisition"
LABOUR_PRIORITIES = ("low", "normal", "high", "urgent")


def make_labour_row() -> CreateUi:
    """The labour form of ``RaiseRequisition``: what T01a promotes into ``CREATE_UI``."""

    def build(answers: dict[str, str]) -> RaiseRequisition:
        body = {
            "kind": "labor",
            "subject": answers["subject"],
            "craft": answers["craft"],
            "headcount": answers["headcount"],
            "start_date": answers["start_date"],
            "end_date": answers["end_date"],
            "priority": answers["priority"],
        }
        return RaiseRequisition.model_validate(
            {**ENVELOPE, "requisition": body, "for_record_id": answers["for_record_id"] or None}
        )

    return CreateUi(
        command="RaiseRequisition",
        variant="labor",
        label=LABOUR_LABEL,
        page="requisitions",
        view_word="requisitions.view",
        fields=(
            FormField("subject", "Subject"),
            FormField("craft", "Craft"),
            FormField("headcount", "Headcount", kind="number"),
            FormField("start_date", "Start date", kind="date"),
            FormField("end_date", "End date", kind="date"),
            FormField(
                "priority", "Priority", kind="choice", choices=LABOUR_PRIORITIES, default="normal"
            ),
            FormField(
                "for_record_id", "For", kind="record", record_types=("awp.IWP", "awp.CWP"),
                required=False,
            ),
        ),
        build=build,
    )  # fmt: skip


@pytest.fixture
def labour_row() -> Any:
    """``labour_row()``: the labour form of ``RaiseRequisition``, written exactly as T01a will
    promote it into ``CREATE_UI`` (a fresh one each time; the table itself is empty in S1)."""
    return make_labour_row()


@pytest.fixture
def labour(monkeypatch: pytest.MonkeyPatch, labour_row: Any) -> Any:
    """The table the routes and the log buttons read is this one row and nothing else, whatever
    rows the real table holds (so a form ticket adding a row cannot break a test of this file)."""
    monkeypatch.setattr(present, "CREATE_UI", {("RaiseRequisition", "labor"): labour_row})
    return labour_row
