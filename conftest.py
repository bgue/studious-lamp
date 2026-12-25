"""Root pytest configuration: environment defaults and the adapter parity fixtures.

Parity fixtures (P0-I5). A test that asks for ``new_db`` (or ``db``, ``adapter``) runs once per
adapter named by ``--adapters`` (default ``sqlite``; ``just test-parity`` passes
``sqlite,postgres``). Each call to ``new_db()`` returns an empty, isolated database target: a file
under ``tmp_path`` for SQLite, a fresh schema for Postgres. Everything Postgres lives in
throw-away databases of the pytest session (one per ``new_db`` target, so it can be a copy of a
ready-made schema; ``pg_db`` schemas share one), so concurrent runs never share state or the
ledger lock. ``TL_PG_URL`` names the server; when it is unreachable the Postgres runs skip, unless
``TL_REQUIRE_POSTGRES=1`` (CI) turns that into a failure. A loopback server is used without TLS
(P2-CI-SP1).
"""

from __future__ import annotations

import atexit
import fcntl
import hashlib
import inspect
import os
import signal
import sqlite3
import sys
import tempfile
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from types import FrameType
from typing import Any

import pytest
from fastapi.dependencies import models as _fastapi_dependency_models
from sqlalchemy import Engine

# Tests sign with the public dev secret: object_secret() fails closed without TL_OBJECT_SECRET or
# TL_ENV=dev (P0-I4). A test of the fail-closed behaviour passes its own mapping instead.
os.environ.setdefault("TL_ENV", "dev")

ADAPTER_NAMES = ("sqlite", "postgres")

# --- Schema template (P2-TOOLS-T3) ---------------------------------------------------------
# One seam: `tl_adapters.sqlite.uow.create_schema` is wrapped at configure time. `db.create_schema`
# calls it by module attribute and so do the tests that import it directly. A blank target (absent
# or empty file) with no registry argument is a copy of a template built once from the real
# function; every other call (a registry given, a file that already has content, Postgres) runs
# the real code. The template lives in `.gate/schema-template/` (ignored), keyed by everything the
# schema depends on, built under `flock` and
# published by `os.replace`; a test copies it with the sqlite3 backup API, so no test shares a file.
TEMPLATE_DIRNAME = "schema-template"


def _template_key() -> str:
    """Hash of the default registry's DDL, projector names and versions, and the engine."""
    from importlib.resources import files

    from tl_adapters import _unit
    from tl_adapters.sqlite import engine, ledger, uow

    digest = hashlib.sha256()
    digest.update(f"sqlite={sqlite3.sqlite_version};python={sys.version_info[:3]}\n".encode())
    digest.update(files("tl_adapters.sqlite").joinpath("schema.sql").read_bytes())
    # the Python of the build path: a change there with the same DDL must not reuse a template
    real = getattr(uow.create_schema, "__wrapped__", uow.create_schema)
    for func in (
        real,
        ledger.SqliteLedger.create_schema,
        ledger.SqliteLedger.ensure_intent_column,
        _unit.create_projection_tables,
        engine.make_engine,
        engine.write_tx,
    ):
        digest.update(b"\0" + inspect.getsource(func).encode())
    # the registry the real function reads (tests rebind it), in the order its DDL runs
    for projector in uow._default_registry().all():  # pyright: ignore[reportPrivateUsage]
        digest.update(f"\0{projector.name}@{getattr(projector, 'version', '')}".encode())
        for statement in projector.ddl("sqlite"):
            digest.update(b"\0" + statement.encode())
    return digest.hexdigest()[:24]


def _build_template(real: Callable[..., None], directory: Path, key: str) -> Path:
    """The template for ``key``, built under an exclusive lock and renamed into place."""
    final = directory / f"{key}.db"
    if final.exists():
        return final
    directory.mkdir(parents=True, exist_ok=True)
    with open(directory / f"{key}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if final.exists():  # another process built it while this one waited
            return final
        for old in directory.glob(f"{key}.*.partial*"):
            old.unlink(missing_ok=True)
        partial = directory / f"{key}.{os.getpid()}.partial"
        try:
            real(partial)  # disposes its engine; the file is in WAL mode
            conn = sqlite3.connect(partial)
            try:
                conn.execute("PRAGMA journal_mode=DELETE")  # no -wal left under the temp name
            finally:
                conn.close()
            for side in ("-wal", "-shm"):
                Path(f"{partial}{side}").unlink(missing_ok=True)
            os.replace(partial, final)  # atomic: a reader sees a whole template or none
        finally:
            partial.unlink(missing_ok=True)
        cutoff = time.time() - 86400
        for stale in directory.glob("*.db"):  # templates of an older schema
            if stale != final and stale.stat().st_mtime < cutoff:
                stale.unlink(missing_ok=True)
    return final


def _is_blank(path: object) -> bool:
    if not isinstance(path, (str, os.PathLike)) or str(path) in ("", ":memory:"):
        return False
    target = Path(path)
    if not target.parent.is_dir():
        return False
    if any(Path(f"{target}{side}").exists() for side in ("-wal", "-shm", "-journal")):
        return False
    return not target.exists() or (target.is_file() and target.stat().st_size == 0)


def _copy_template(template: Path, target: Path) -> None:
    source = sqlite3.connect(f"file:{template}?mode=ro&immutable=1", uri=True)
    try:
        dest = sqlite3.connect(target)
        try:
            source.backup(dest)
            dest.execute("PRAGMA journal_mode=WAL")  # the state the real function leaves
        finally:
            dest.close()
    finally:
        source.close()


def install_schema_template(directory: Path) -> None:
    """Wrap ``tl_adapters.sqlite.uow.create_schema`` (idempotent); templates go in ``directory``."""
    if (
        os.environ.get("TL_TEST_SCHEMA_TEMPLATE") == "0"
    ):  # off: to bisect a suspected template defect
        return
    from tl_adapters.sqlite import uow

    real = getattr(uow.create_schema, "__wrapped__", uow.create_schema)

    def create_schema(path: str | Path, *, registry: Any = None) -> None:
        if registry is None and _is_blank(path):
            try:
                template = _build_template(real, directory, _template_key())
            except Exception:  # the template is an optimisation: never a reason for a red test
                template = None
            if template is not None:
                try:
                    _copy_template(template, Path(path))
                    return
                except sqlite3.OperationalError:
                    pass  # e.g. a sibling process swept the template: the real function decides
        real(path, registry=registry)

    create_schema.__wrapped__ = real  # type: ignore[attr-defined]
    create_schema.__doc__ = real.__doc__
    uow.create_schema = create_schema  # type: ignore[assignment]


# --- Postgres: the server URL, and ready-made schemas (P2-CI-SP1) ----------------------------
# A loopback link needs no TLS, and each TLS connection costs about 50 ms. A schema of the default
# registry costs about 0.7 s of DDL on the server however it is sent, so `Adapter.new_db` hands out
# a schema in a database of its own, and `tl_adapters.postgres.uow.create_schema`, wrapped as the
# SQLite one is, replaces that database with a copy of a template database (built once per session
# from the real function). Only targets made here are ever dropped.
_LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")
PG_TEMPLATE_SCHEMA = "tl_template"

# Objects and schemas a test made, and settings it gave the database, would be lost with the
# database. A blank one holds `public` and the target's own schema.
_PG_NOT_BLANK = """
SELECT EXISTS (SELECT 1 FROM pg_namespace
               WHERE nspname NOT IN ('public', 'information_schema', current_schema())
                 AND left(nspname, 3) <> 'pg_')
    OR EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname <> 'information_schema' AND left(n.nspname, 3) <> 'pg_')
    OR EXISTS (SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname <> 'information_schema' AND left(n.nspname, 3) <> 'pg_')
    OR EXISTS (SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace
               WHERE n.nspname <> 'information_schema' AND left(n.nspname, 3) <> 'pg_')
    OR EXISTS (SELECT 1 FROM pg_db_role_setting s JOIN pg_database d ON d.oid = s.setdatabase
               WHERE d.datname = current_database())
"""


def loopback_without_tls(url: str) -> str:
    """``url`` plus ``sslmode=disable`` for a loopback host that names no ``sslmode``."""
    from sqlalchemy.engine import make_url
    from tl_adapters.postgres.engine import sqlalchemy_url

    parsed = make_url(sqlalchemy_url(url))
    # a `host` in the query would send the driver somewhere else than the netloc says
    if (parsed.host or "").lower() not in _LOOPBACK_HOSTS:
        return url
    if "sslmode" in parsed.query or "host" in parsed.query:
        return url
    changed = parsed.update_query_dict({"sslmode": "disable"})
    return changed.render_as_string(hide_password=False).replace(
        "postgresql+pg8000://", "postgresql://"
    )


def checked_server_url(server: str) -> str:
    """The URL the tests use for ``server``; fails when only its ``sslmode`` makes it unusable.

    Without this a server that insists on TLS would look unreachable and every test would skip.
    """
    from sqlalchemy.engine import make_url
    from tl_adapters.postgres import admin
    from tl_adapters.postgres.engine import sqlalchemy_url

    url = loopback_without_tls(server)
    parsed = make_url(sqlalchemy_url(url))
    if "sslmode" not in parsed.query or admin.reachable(url):
        return url
    plain = parsed.difference_update_query(["sslmode"]).render_as_string(hide_password=False)
    if admin.reachable(plain):
        pytest.fail(
            f"Postgres at {parsed.host} answers without sslmode but not with "
            f"sslmode={parsed.query['sslmode']}: set an sslmode in TL_PG_URL that it accepts",
            pytrace=False,
        )
    return url


def _pg_template_key() -> str:
    """Hash of the default registry's Postgres DDL, its projectors and the build path."""
    from tl_adapters import _unit
    from tl_adapters.postgres import ddl, engine, ledger, uow

    digest = hashlib.sha256()
    for statement in (*ddl.EVENTS_DDL, ddl.INTENT_DDL):
        digest.update(b"\0" + statement.encode())
    for func in (
        getattr(uow.create_schema, "__wrapped__", uow.create_schema),
        ledger.PostgresLedger.create_schema,
        _unit.create_projection_tables,
        engine.make_engine,
        engine.write_tx,
    ):
        digest.update(b"\0" + inspect.getsource(func).encode())
    for projector in uow.default_registry().all():
        digest.update(f"\0{projector.name}@{getattr(projector, 'version', '')}".encode())
        for statement in projector.ddl("postgres"):
            digest.update(b"\0" + statement.encode())
    return digest.hexdigest()[:24]


class PgTargets:
    """The throw-away databases of one session: schema targets and their templates."""

    def __init__(self, url: str) -> None:
        self.url = url  # the session database: where CREATE and DROP DATABASE are run from
        self.owned: dict[str, str] = {}  # URL in a database made here -> that database
        self.templates: dict[str, str | None] = {}  # key -> database; None: the build failed

    def _url_of(self, database: str, schema: str) -> str:
        from tl_adapters.postgres import admin

        return admin.schema_url(admin.database_url(self.url, database), schema)

    def _create(self, database: str, schema: str, *, template: str | None = None) -> str:
        """Create ``database`` and give the URL of ``schema`` in it (a template's is renamed)."""
        from tl_adapters.postgres import admin

        inside = admin.database_url(self.url, database)
        if template is None:
            admin.create_database(self.url, database)
            admin.create_schema_namespace(inside, schema)
        else:
            admin._run(self.url, f"CREATE DATABASE {database} TEMPLATE {template}")  # pyright: ignore[reportPrivateUsage]
            admin._run(inside, f"ALTER SCHEMA {PG_TEMPLATE_SCHEMA} RENAME TO {schema}")  # pyright: ignore[reportPrivateUsage]
        return admin.schema_url(inside, schema)

    def new(self) -> str:
        """An empty schema in a database of its own."""
        from tl_adapters.postgres import admin

        database = admin.test_database_name()
        schema = "tl_t_" + uuid.uuid4().hex[:16]
        target = self._url_of(database, schema)
        self.owned[target] = database  # before it exists: a set-up that fails is dropped too
        self._create(database, schema)
        return target

    def drop(self, target: str) -> None:
        from tl_adapters.postgres import admin

        database = self.owned.get(target)
        if database is not None:
            admin.drop_database(self.url, database)
            del self.owned[target]  # after the drop: one that fails is tried again by close()

    def close(self) -> None:

        for target in list(self.owned):  # the templates among them
            self.drop(target)
        self.templates.clear()

    def _template(self, real: Callable[..., None]) -> str | None:
        from tl_adapters.postgres import admin

        key = _pg_template_key()
        if key not in self.templates:
            database = admin.test_database_name()
            self.templates[key] = None  # a build that fails is not tried again
            inside = self._url_of(database, PG_TEMPLATE_SCHEMA)
            self.owned[inside] = database
            try:
                real(self._create(database, PG_TEMPLATE_SCHEMA))
                # a connection to the template makes every copy of it fail
                admin._run(self.url, f"ALTER DATABASE {database} WITH ALLOW_CONNECTIONS false")  # pyright: ignore[reportPrivateUsage]
                admin._run(  # pyright: ignore[reportPrivateUsage]
                    self.url,
                    "SELECT pg_terminate_backend(pid, 5000) FROM pg_stat_activity "
                    f"WHERE datname = '{database}'",
                )
            except BaseException:
                self.drop(inside)
                raise
            self.templates[key] = database
        return self.templates[key]

    def copy_template(self, real: Callable[..., None], target: str) -> bool:
        """Give the blank ``target`` the default schema; False: the real function has to."""
        from sqlalchemy import text
        from tl_adapters.postgres import admin
        from tl_adapters.postgres.engine import make_engine

        try:
            template = self._template(real)
            if template is None:
                return False
            engine = make_engine(target)
            try:
                with engine.connect() as conn:
                    if conn.execute(text(_PG_NOT_BLANK)).scalar_one():
                        return False
                    schema = str(conn.execute(text("SELECT current_schema()")).scalar_one())
            finally:
                engine.dispose()
            database = self.owned[target]
            # no FORCE: a target with an open connection stays, and the real function runs
            admin._run(self.url, f"DROP DATABASE {database}")  # pyright: ignore[reportPrivateUsage]
        except Exception:  # the template is an optimisation: never a reason for a red test
            return False
        try:
            self._create(database, schema, template=template)
        except Exception:
            admin.drop_database(self.url, database)
            self._create(database, schema)  # empty again, for the real function
            return False
        return True


_PG_TARGETS: dict[str, PgTargets] = {}  # by session database URL


def install_pg_schema_template() -> None:
    """Wrap ``tl_adapters.postgres.uow.create_schema`` (idempotent)."""
    if os.environ.get("TL_TEST_SCHEMA_TEMPLATE") == "0":
        return
    from tl_adapters.postgres import uow

    real = getattr(uow.create_schema, "__wrapped__", uow.create_schema)

    def create_schema(url: str, *, registry: Any = None) -> None:
        if registry is None:
            owner = next((t for t in _PG_TARGETS.values() if url in t.owned), None)
            if owner is not None and owner.copy_template(real, url):
                return
        real(url, registry=registry)

    create_schema.__wrapped__ = real  # type: ignore[attr-defined]
    create_schema.__doc__ = real.__doc__
    uow.create_schema = create_schema  # type: ignore[assignment]


def pytest_configure(config: pytest.Config) -> None:
    try:
        install_pg_schema_template()
    except Exception:  # no adapters in this session
        pass
    try:
        directory = Path(str(config.rootpath)) / ".gate" / TEMPLATE_DIRNAME
        install_schema_template(directory)
        from tl_adapters.sqlite import uow

        real = getattr(uow.create_schema, "__wrapped__", uow.create_schema)
        _build_template(real, directory, _template_key())
    except Exception:  # no adapters in this session, or no template: tests then run the real code
        pass


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--adapters",
        default=os.environ.get("TL_TEST_ADAPTERS", "sqlite"),
        help="comma-separated adapters the parity fixtures run on: sqlite, postgres",
    )


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    if "adapter_name" not in metafunc.fixturenames:
        return
    names = [
        n.strip() for n in str(metafunc.config.getoption("--adapters")).split(",") if n.strip()
    ]
    unknown = [n for n in names if n not in ADAPTER_NAMES]
    if unknown:
        raise pytest.UsageError(f"--adapters: unknown adapter(s) {unknown}; use {ADAPTER_NAMES}")
    params = [
        pytest.param(n, marks=pytest.mark.requires_postgres) if n == "postgres" else n
        for n in names
    ]
    metafunc.parametrize("adapter_name", params, scope="function")


# Known slow files keep the hang guard with a longer limit: the admin walk takes about 300 s alone,
# the demo-project seed about 190 s, so 300 s fails them on a loaded box. A twin walk takes about
# 200 s on SQLite and 560 to 1,000 s on Postgres with other gates running (2026-12-22).
_SLOW_FILES = {"test_plain_walk.py": 1200, "test_twin_walk.py": 1800}


def _slow_limit(name: str) -> int | None:
    if name.startswith("test_demo_project"):
        return 900
    return _SLOW_FILES.get(name)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    for item in items:
        # tests/perf build or wait for a cached ledger in a fixture; that time would count against
        # the first test's limit (P2-TOOLS-T3), so the directory is exempt from the per-test
        # timeout; tests/bench seed 100k-record sessions and run tens of minutes (`just bench`)
        if item.path.parent.name in ("perf", "bench") and item.path.parent.parent.name == "tests":
            item.add_marker(pytest.mark.timeout(0))
        elif (limit := _slow_limit(item.path.name)) is not None:
            item.add_marker(pytest.mark.timeout(limit))
        if "adapter_name" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.parity)
        if item.path.parent.name == "bench" and item.path.parent.parent.name == "tests":
            item.add_marker(pytest.mark.bench)
    # Benches seed and time 100k-record databases (P0-I8 D13): they run only when `-m` names the
    # `bench` marker (`just bench`), never in `just test` and never in `just test-parity`.
    if "bench" in str(config.getoption("markexpr") or ""):
        return
    kept = [item for item in items if item.get_closest_marker("bench") is None]
    dropped = [item for item in items if item.get_closest_marker("bench") is not None]
    if dropped:
        config.hook.pytest_deselected(items=dropped)
        items[:] = kept


@pytest.fixture(scope="session")
def pg_server_url() -> str:
    """``TL_PG_URL`` (or the dev cluster) as tests hand it on: no TLS on the loopback."""
    from tl_adapters.postgres import admin

    return checked_server_url(os.environ.get("TL_PG_URL", admin.DEFAULT_URL))


@pytest.fixture(scope="session")
def pg_base_url(pg_server_url: str) -> Iterator[str | None]:
    """URL of a throw-away database on the server ``TL_PG_URL`` names; ``None`` if unreachable.

    The database is dropped when the session ends, on SIGTERM, and at interpreter exit. Databases
    left by a crashed session (SIGKILL) are swept at the start of the next one once they are a few
    hours old and have no connections.
    """
    from tl_adapters.postgres import admin

    server = pg_server_url
    if not admin.reachable(server):
        yield None
        return
    try:
        admin.sweep_stale_databases(server)
    except Exception:
        pass  # a sweep is housekeeping; never fail a run because of it
    name = admin.test_database_name()
    try:
        admin.create_database(server, name)
    except Exception:
        yield server  # no CREATE DATABASE right: isolate by schema in the given database
        return

    url = admin.database_url(server, name)
    targets = _PG_TARGETS[url] = PgTargets(url)

    def drop() -> None:
        try:
            targets.close()
        except Exception:
            pass  # a leftover database is swept by a later session
        try:
            admin.drop_database(server, name)
        except Exception:
            pass

    atexit.register(drop)
    previous = signal.getsignal(signal.SIGTERM)

    def on_sigterm(signum: int, frame: FrameType | None) -> None:
        drop()
        if callable(previous) and previous not in (signal.SIG_DFL, signal.SIG_IGN):
            previous(signum, frame)  # whoever handled SIGTERM before us still gets it
            return
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        os.kill(os.getpid(), signal.SIGTERM)

    try:
        signal.signal(signal.SIGTERM, on_sigterm)
    except ValueError:  # not the main thread
        pass
    try:
        yield url
    finally:
        drop()
        _PG_TARGETS.pop(url, None)
        atexit.unregister(drop)
        try:
            signal.signal(signal.SIGTERM, previous)
        except (ValueError, TypeError):
            pass


@dataclass
class Adapter:
    """Hands out empty database targets for one adapter and removes them afterwards."""

    name: str
    tmp_path: Path
    pg_url: str | None = None
    _schemas: list[str] = field(default_factory=list)
    _targets: list[str] = field(default_factory=list)  # schemas in databases of their own
    _count: int = 0

    def new_db(self) -> str | Path:
        """An empty, isolated database target (no tables yet)."""
        if self.name == "sqlite":
            self._count += 1
            return self.tmp_path / f"tl{self._count}.db"
        from tl_adapters.postgres import admin

        assert self.pg_url is not None
        targets = _PG_TARGETS.get(self.pg_url)
        if targets is not None and os.environ.get("TL_TEST_SCHEMA_TEMPLATE") != "0":
            try:
                target = targets.new()
            except Exception:  # fall back to a schema of the session database
                pass
            else:
                self._targets.append(target)
                return target
        schema = "tl_t_" + uuid.uuid4().hex[:16]
        admin.create_schema_namespace(self.pg_url, schema)
        self._schemas.append(schema)
        return admin.schema_url(self.pg_url, schema)

    def close(self) -> None:
        if self.pg_url is not None:
            from tl_adapters.postgres import admin

            targets = _PG_TARGETS.get(self.pg_url)
            if targets is not None:
                for target in self._targets:
                    targets.drop(target)
            for schema in self._schemas:
                admin.drop_schema_namespace(self.pg_url, schema)


@pytest.fixture
def adapter(adapter_name: str, tmp_path: Path, request: pytest.FixtureRequest) -> Iterator[Adapter]:
    pg_url: str | None = None
    if adapter_name == "postgres":
        pg_url = request.getfixturevalue("pg_base_url")
        if pg_url is None:
            message = "Postgres is not reachable at TL_PG_URL"
            if os.environ.get("TL_REQUIRE_POSTGRES") == "1":
                pytest.fail(message)
            pytest.skip(message)
    current = Adapter(adapter_name, tmp_path, pg_url)
    try:
        yield current
    finally:
        current.close()


@pytest.fixture
def new_db(adapter: Adapter) -> Callable[[], str | Path]:
    """Call it for an empty database target on the adapter under test."""
    return adapter.new_db


@pytest.fixture
def dialect(adapter: Adapter) -> str:
    """``"sqlite"`` or ``"postgres"``: the argument projector ``ddl()`` methods take."""
    return "postgres" if adapter.name == "postgres" else "sqlite"


@pytest.fixture
def new_engine(new_db: Callable[[], str | Path]) -> Iterator[Callable[[], Engine]]:
    """Call it for an engine on a fresh, empty database of the adapter under test.

    For tests that drive projectors with plain ``engine.begin()`` and need no unit of work.
    Every engine is disposed after the test.
    """
    from tl_adapters.db import make_engine

    engines: list[Engine] = []

    def make() -> Engine:
        engine = make_engine(new_db())
        engines.append(engine)
        return engine

    try:
        yield make
    finally:
        for engine in engines:
            engine.dispose()


@pytest.fixture
def db(new_db: Callable[[], str | Path]) -> str | Path:
    """A database target with the default schema already created."""
    from tl_adapters.db import create_schema

    target = new_db()
    create_schema(target)
    return target


@pytest.fixture
def seed_actor() -> Callable[..., None]:
    """``seed_actor(target, "u")``: the person account a test's ``user:u`` actor needs on a server.

    On a SQLite dev ledger an account-less ``user:`` actor holds the ``user`` role (owner decision
    D2); on Postgres it holds nothing (ADR-0009 addendum item 3), so a world that acts as
    ``user:u`` needs the account there. A no-op on SQLite, so those runs stay as they were.
    """

    def seed(target: str | Path, username: str = "u") -> None:
        from tl_adapters.db import open_uow
        from tl_core.auth import accounts
        from tl_core.auth.module_roles import dev_ledger
        from tl_core.auth.password import prepare_password
        from tl_core.auth.queries import find_account

        with open_uow(target) as uow:
            if dev_ledger(uow.conn()) or find_account(uow.conn(), username=username):
                return
            accounts.create_account(
                uow,
                username=username,
                display_name=username.title(),
                kind="person",
                roles=["user"],
                password=prepare_password("correct horse battery", username=username),
                by="system:test",
            )

    return seed


@pytest.fixture
def pg_db(pg_base_url: str | None) -> Iterator[str]:
    """An empty Postgres schema whatever ``--adapters`` says; skips if Postgres is unreachable."""
    from tl_adapters.postgres import admin

    if pg_base_url is None:
        if os.environ.get("TL_REQUIRE_POSTGRES") == "1":
            pytest.fail("Postgres is not reachable at TL_PG_URL")
        pytest.skip("Postgres is not reachable at TL_PG_URL")
    schema = "tl_t_" + uuid.uuid4().hex[:16]
    admin.create_schema_namespace(pg_base_url, schema)
    try:
        yield admin.schema_url(pg_base_url, schema)
    finally:
        admin.drop_schema_namespace(pg_base_url, schema)


@pytest.fixture(autouse=True, scope="session")
def _cheap_password_hashing() -> Iterator[None]:
    """New password hashes use a toy scrypt cost in tests (N=2^4); production keeps 2^16 (ADR-0009).

    A test of the production cost, or of ``needs_rehash``, calls ``password.configure`` itself.
    """
    from tl_core.auth import password

    previous = password.configure(password.ScryptParams(log2_n=4, r=1, p=1))
    yield
    password.configure(previous)


@pytest.fixture(autouse=True)
def _private_cli_session_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No test reads or writes the developer's real `tl login` session file (ADR-0009 section 4)."""
    monkeypatch.setenv("TL_SESSION_FILE", str(tmp_path / "cli-session" / "session.json"))


@pytest.fixture(autouse=True)
def _forget_extension_type_settings() -> Iterator[None]:
    """Setting keys that extension types registered (a process-wide registry) end with the test."""
    yield
    from tl_core.extypes import settings_link

    settings_link.forget_all()


@pytest.fixture(autouse=True)
def _release_fastapi_callable_caches() -> Iterator[None]:
    """A test's app is garbage once the test ends (P2-UX1-UR4).

    FastAPI classifies every dependency and endpoint callable in three ``lru_cache`` tables of 4096
    entries each; a route closure of ``create_app`` keeps its whole app (routes, models, the
    backend) alive there. Tests build an app each, ``test_commands.py`` about 300 of them with one
    request each, and 20 closures per app fill the tables: that file's worker grew to 6 GB
    resident, and on a 7 GB CI runner the next test stalled for minutes. One process serves one
    app in production, so only the tests need the tables emptied between apps.
    """
    yield
    # direct names: a FastAPI rename fails every test here instead of silently leaking again
    _fastapi_dependency_models._is_gen_callable_cached.cache_clear()
    _fastapi_dependency_models._is_async_gen_callable_cached.cache_clear()
    _fastapi_dependency_models._is_coroutine_callable_cached.cache_clear()


# --- Gate diagnostics (P2-UX1-UR4) ------------------------------------------------------------
# dev/gate.sh sets TL_GATE_DIAG to a file for the part it runs. One line per test file a worker
# starts (time, worker, threads, resident memory, live objects, free memory, load) and one per test
# whose call took over a minute, so a stalled CI test can be read against the state of its worker.
_DIAG_FILE = os.environ.get("TL_GATE_DIAG", "")
_DIAG_LAST_FILE: list[str] = [""]
_DIAG_SLOW_S = 60.0


def _diag_state() -> str:
    import gc
    import threading

    def meminfo(key: str) -> str:
        try:
            for row in Path("/proc/meminfo").read_text().splitlines():
                if row.startswith(key + ":"):
                    return str(int(row.split()[1]) // 1024)
        except OSError:
            pass
        return "?"

    try:
        rss = str(int(Path("/proc/self/statm").read_text().split()[1]) * 4096 // 2**20)
    except OSError:
        rss = "?"
    names = sorted(t.name for t in threading.enumerate() if t is not threading.main_thread())
    load = os.getloadavg()[0] if hasattr(os, "getloadavg") else -1.0
    return (
        f"threads={len(names) + 1} {','.join(names)[:200]} rss_mb={rss} "
        f"objs={len(gc.get_objects())} avail_mb={meminfo('MemAvailable')} "
        f"swap_free_mb={meminfo('SwapFree')} load1={load:.1f}"
    )


def _diag_write(event: str, detail: str) -> None:
    if not _DIAG_FILE:
        return
    worker = os.environ.get("PYTEST_XDIST_WORKER", "main")
    line = f"{time.strftime('%H:%M:%S')} {worker} {event} {detail}\n"
    try:
        fd = os.open(_DIAG_FILE, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, line.encode())
        finally:
            os.close(fd)
    except OSError:
        pass


def pytest_runtest_setup(item: pytest.Item) -> None:
    if not _DIAG_FILE:
        return
    path = str(item.path)
    if path != _DIAG_LAST_FILE[0]:
        _DIAG_LAST_FILE[0] = path
        _diag_write("file", f"{item.path.name} {_diag_state()}")


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    if _DIAG_FILE and report.when == "call" and report.duration > _DIAG_SLOW_S:
        _diag_write("slow", f"{report.duration:.0f}s {report.nodeid} {_diag_state()}")


# --- Payload validation (P2-GUARD): collect mode for the whole test session -------------------
os.environ.setdefault("TL_PAYLOAD_VALIDATION", "collect")


# The ratchet (P2-TOOLS-PV1): a session fails on a violation that the list does not hold. Each
# session judges what it collected itself (xdist workers send theirs to the controller), so it works
# for any part run alone; it cannot see a suite that did not run or an append in a subprocess.
_PAYLOAD_KNOWN = ("tests", "tools", "payload_known.toml")
_PAYLOAD_SEEN: set[tuple[str, str, str]] = set()
_PAYLOAD_NEW: list[tuple[str, str, str]] = []


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Merge what append validation collected into ``.gate/payload-violations.txt`` and fail the
    session on one that is not known.

    The gate runs several pytest sessions; counts add up across them. Delete the file to reset.
    """
    # A session that never imported tl_adapters collected nothing; do not import it at teardown.
    loaded = sys.modules.get("tl_adapters._payload_check")
    found = dict(loaded.VIOLATIONS) if loaded is not None else {}
    if found:
        out = Path(str(session.config.rootpath)) / ".gate" / "payload-violations.txt"
        out.parent.mkdir(exist_ok=True)
        _merge_violations(out, found)
    _PAYLOAD_SEEN.update(found)
    output = getattr(session.config, "workeroutput", None)
    if output is not None:  # an xdist worker: the controller judges
        output["payload_violations"] = [list(triple) for triple in _PAYLOAD_SEEN]
        return
    _PAYLOAD_NEW[:] = _unlisted_violations(session.config.rootpath, _PAYLOAD_SEEN)
    passing = (pytest.ExitCode.OK, pytest.ExitCode.NO_TESTS_COLLECTED)
    if _PAYLOAD_NEW and session.exitstatus in passing:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node: Any, error: object) -> None:
    sent = getattr(node, "workeroutput", {}).get("payload_violations", [])
    _PAYLOAD_SEEN.update((event, key, reason) for event, key, reason in sent)


def _unlisted_violations(root: Path, seen: set[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    if not seen:
        return []
    from tl_adapters import _payload_check

    known = root.joinpath(*_PAYLOAD_KNOWN)
    listed = _payload_check.load_known(known) if known.exists() else set()
    return _payload_check.unlisted(seen, listed)


def pytest_terminal_summary(terminalreporter: Any) -> None:
    # "FAILED " first, so that dev/gate.sh lists the lines with the failed tests
    for event, key, reason in _PAYLOAD_NEW:
        terminalreporter.write_line(f"FAILED payload ratchet: {event} {key} {reason}")
    if _PAYLOAD_NEW:
        terminalreporter.write_line(
            "Fix the payload or the schema; see " + "/".join(_PAYLOAD_KNOWN) + "."
        )


def _merge_violations(out: Path, found: dict[tuple[str, str, str], int]) -> None:
    """Add ``found`` to the counts in ``out``: read, merge, write under an exclusive lock.

    xdist workers and the controller finish together. The lock is a sibling file: the rename
    below replaces the inode of `out`, so a lock on `out` itself would not hold.
    """
    with open(out.parent / (out.name + ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _merge_locked(out, found)


def _merge_locked(out: Path, found: dict[tuple[str, str, str], int]) -> None:
    merged: dict[tuple[str, str, str], int] = {}
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines()[1:]:
            event, key, reason, count = line.split("\t")
            merged[(event, key, reason)] = int(count)
    for triple, count in found.items():
        merged[triple] = merged.get(triple, 0) + count
    rows = "".join(f"{e}\t{k}\t{r}\t{n}\n" for (e, k, r), n in sorted(merged.items()))
    # Write a temp file in the same directory, then rename over the target so a reader never
    # sees a half-written file (os.replace is atomic on the same filesystem).
    fd, tmp_name = tempfile.mkstemp(dir=out.parent, prefix=out.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write("event_type\tkey\treason\tcount\n" + rows)
        os.replace(tmp_name, out)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
