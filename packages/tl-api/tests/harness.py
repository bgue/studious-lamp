"""Shared test harness: a real app over a real SQLite file, with helpers to seed and to call it.

Nothing here mocks tl_core. ``Harness.client`` is a Starlette ``TestClient`` (an in-process httpx
client) acting as ``user:alice``; ``Harness.live()`` starts the same app under uvicorn on a
loopback port, which the SSE tests need because the in-process transport buffers whole responses.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

import uvicorn
from fastapi import FastAPI
from fastapi.testclient import TestClient
from tl_adapters.backend import open_backend
from tl_adapters.db import DbTarget
from tl_adapters.objectstore.fs import FsObjectStore
from tl_adapters.sqlite.factory import SqliteUowFactory
from tl_adapters.sqlite.uow import create_schema
from tl_api.app import create_app
from tl_api.client import ApiClient
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore, add_token
from tl_core.auth import accounts
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.queries import find_account
from tl_core.files.scan import Scanner
from tl_core.files.service import FileService
from tl_core.modules import load_modules
from tl_core.services.commands import CommandResult, CreateRecord
from tl_core.services.records import handle_create_record
from tl_core.uow import UnitOfWork

SCOPE = "project:P123"
ALICE = "user:alice"
BOB = "user:bob"


@dataclass
class LiveServer:
    base_url: str
    token: str


PROJECTS = (
    "project:P123",
    "project:P1",
    "project:P2",
    "project:P999",
    "project:sim",
    "project:sim-r1",
)


def grant_filing(uow: UnitOfWork, name: str, projects: tuple[str, ...] = PROJECTS) -> None:
    """The agent's account (role user) and an explicit ``user`` grant (P2-X2 S1).

    An agent files only where an admin granted it a module role; a role derived from the account
    role does not count."""
    conn = uow.conn()
    view = find_account(conn, username=name)
    if view is None:
        view = accounts.create_account(
            uow, username=name, display_name=name, kind="agent",
            roles=["user"], password=None, by="svc:test",
        )  # fmt: skip
    if find_account(conn, username="gadmin") is None:
        accounts.create_account(
            uow, username="gadmin", display_name="gadmin", kind="person",
            roles=["admin"], password=None, by="svc:test",
        )  # fmt: skip
    targets = [(p, "*") for p in projects]
    targets += [("company", s.name) for s in load_modules() if s.company_roles][:1]
    for project, module in targets:
        grant_module_role(
            uow,
            GrantModuleRole(
                actor="user:gadmin", source="test", scope="company", account_id=view.account_id,
                project=project, module=module, role="user", reason="test",
            ),
        )  # fmt: skip


def ensure_agent(h: Harness, actor: str = "agent:triage") -> None:
    """The agent's account and its explicit grant on the harness scope (P2-X2 S1)."""
    with h.backend(False) as uow:
        grant_filing(uow, actor.partition(":")[2])


@dataclass
class Harness:
    root: Path
    db: Path
    backend: SqliteUowFactory  # on Postgres: the same call shape, typed as this (see build)
    app: FastAPI
    service: FileService
    store: FsObjectStore
    tokens: dict[str, str]  # actor -> token
    settings: ApiSettings
    _clients: list[TestClient] = field(default_factory=list[TestClient])
    target: DbTarget | None = None  # the database as the adapters name it (Postgres: its URL)

    @staticmethod
    def build(
        root: Path,
        *,
        scan_inline: bool = True,
        files: bool = True,
        scanner: Scanner | None = None,
        target: DbTarget | None = None,
    ) -> Harness:
        """A harness over a new SQLite file, or over ``target`` (a database the caller created).

        ``target`` is what the parity fixture ``db`` returns: a SQLite file or a Postgres schema,
        with the default schema in place. ``Harness.db`` is then only the settings' path.
        """
        db = root / "tl.db"
        if target is None:
            create_schema(db)
            backend = SqliteUowFactory(db)
        else:
            # The backend `tl serve` opens: it has the same call shape as the SQLite factory and
            # the `ledger` and `close` the app's `Backend` protocol asks for.
            backend = cast(SqliteUowFactory, open_backend(target))
        tokens_path = root / "tokens.json"
        tokens = {ALICE: add_token(tokens_path, ALICE), BOB: add_token(tokens_path, BOB)}
        store = FsObjectStore(root / "objects", secret=b"k")
        service = FileService(store, secret=b"s", scan_inline=scan_inline, scanner=scanner)
        settings = ApiSettings(
            db_path=db,
            tokens_path=tokens_path,
            poll_interval_s=0.05,
            sse_keepalive_s=0.4,
            max_upload_bytes=64 * 1024,
        )
        app = create_app(
            backend,
            settings=settings,
            tokens=TokenStore(tokens_path),
            files_service=service if files else None,
            object_store=store,
        )
        return Harness(
            root, db, backend, app, service, store, tokens, settings, target=target or db
        )

    def close(self) -> None:
        for client in self._clients:
            client.close()
        closer = getattr(self.backend, "close", None) or self.backend.dispose
        closer()

    # --- calling the app -----------------------------------------------------------------

    def headers(self, actor: str = ALICE) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.tokens[actor]}"}

    def client_for(self, actor: str | None = ALICE) -> TestClient:
        """A client that sends ``actor``'s token (``None``: no token)."""
        client = TestClient(self.app, raise_server_exceptions=False)
        if actor is not None:
            client.headers.update(self.headers(actor))
        self._clients.append(client)
        return client

    @property
    def client(self) -> TestClient:
        if not hasattr(self, "_default"):
            self._default = self.client_for(ALICE)
        return self._default

    # --- the HTTP client -----------------------------------------------------------------

    def api(self, actor: str = ALICE) -> ApiClient:
        """An ``ApiClient`` for ``actor`` that talks to the app in process (no sockets)."""
        return ApiClient("http://testserver", self.tokens[actor], http=self.client_for(None))

    @contextmanager
    def live_api(self, actor: str = ALICE) -> Iterator[ApiClient]:
        """An ``ApiClient`` that talks to the app over a real loopback server."""
        with self.live(actor) as server:
            client = ApiClient(server.base_url, server.token)
            try:
                yield client
            finally:
                client.close()

    # --- seeding (through tl_core handlers, as any caller would) ---------------------------

    def create_record(
        self,
        key: str,
        title: str = "A record",
        *,
        scope: str = SCOPE,
        psets: dict[str, Any] | None = None,
        description: str | None = None,
    ) -> CommandResult:
        with self.backend(False) as uow:
            return handle_create_record(
                uow,
                CreateRecord(
                    actor="user:seed",
                    source="test",
                    scope=scope,
                    record_type="core.Record",
                    title=title,
                    key=key,
                    description=description,
                    psets=psets or {},
                ),
            )

    # --- a real server -------------------------------------------------------------------

    @contextmanager
    def live(self, actor: str = ALICE) -> Iterator[LiveServer]:
        """Run the app under uvicorn on 127.0.0.1 (port chosen by the OS) for the block."""
        config = uvicorn.Config(
            self.app,
            host="127.0.0.1",
            port=0,
            log_level="warning",
            lifespan="on",
            timeout_graceful_shutdown=1,
        )
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        deadline = time.monotonic() + 10
        while not server.started:
            if time.monotonic() > deadline:
                raise RuntimeError("the test server did not start")
            time.sleep(0.01)
        port = server.servers[0].sockets[0].getsockname()[1]
        try:
            yield LiveServer(f"http://127.0.0.1:{port}", self.tokens[actor])
        finally:
            server.should_exit = True
            thread.join(timeout=10)


ADMIN_EVENTS = 1  # the ledger events `make_admin` adds (the account), before the test's own


def make_admin(h: Harness, name: str = "alice") -> None:
    """An active admin account for a dev-token actor (D5: the right to write the company layer is
    read from the account; a dev token alone never has it)."""
    with h.backend(False) as uow:
        if find_account(uow.conn(), username=name) is None:
            accounts.create_account(
                uow, username=name, display_name=name, kind="person", roles=["admin"],
                password=None, by="svc:test",
            )  # fmt: skip
