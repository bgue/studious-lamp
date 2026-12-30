"""The test-suite Postgres setup (root conftest.py, P2-CI-SP1): no TLS on the loopback, and a
schema copied from a template database equals a fresh one.

The conftest is loaded by path; its functions run here on private targets.
"""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from tl_adapters.postgres import admin
from tl_adapters.postgres.engine import make_engine, sqlalchemy_url

REPO = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def _conf_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("tl_root_conftest_pg", REPO / "conftest.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # the conftest's dataclasses look their module up here
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def conf(_conf_module: ModuleType, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """The conftest; the session's own wrapper is put back after the test."""
    from tl_adapters.postgres import uow

    monkeypatch.delenv("TL_TEST_SCHEMA_TEMPLATE", raising=False)
    monkeypatch.setattr(uow, "create_schema", uow.create_schema)
    return _conf_module


# --- the loopback URL --------------------------------------------------------------------------


@pytest.mark.parametrize("host", ["localhost", "LocalHost", "127.0.0.1", "[::1]"])
def test_a_loopback_url_loses_tls(conf: ModuleType, host: str) -> None:
    url = conf.loopback_without_tls(f"postgresql://u:p%40w@{host}:5432/db")
    parsed = make_url(sqlalchemy_url(url))
    assert dict(parsed.query) == {"sslmode": "disable"}
    assert url.startswith("postgresql://") and parsed.password == "p@w"
    assert parsed.host == host.strip("[]")


def test_other_options_are_kept(conf: ModuleType) -> None:
    url = conf.loopback_without_tls(
        "postgresql://u:p@localhost/db?application_name=t&options=-csearch_path%3Ds1"
    )
    assert dict(make_url(sqlalchemy_url(url)).query) == {
        "application_name": "t",
        "options": "-csearch_path=s1",
        "sslmode": "disable",
    }


@pytest.mark.parametrize("mode", ["require", "verify-full", "disable"])
def test_a_given_sslmode_wins(conf: ModuleType, mode: str) -> None:
    url = f"postgresql://u:p@localhost/db?sslmode={mode}"
    assert conf.loopback_without_tls(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://u:p@db.example.com/db",
        "postgresql://u:p@10.0.0.5/db",
        "postgresql://u:p@127.0.0.2/db",
        "postgresql://u:p@localhost.example.com/db",
        "postgresql://u:p@localhost/db?host=db.example.com",
        "postgresql:///db",
    ],
)
def test_a_remote_host_never_loses_tls(conf: ModuleType, url: str) -> None:
    assert conf.loopback_without_tls(url) == url


def test_a_server_that_needs_tls_fails_the_session(
    conf: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(admin, "reachable", lambda url: "sslmode" not in url)
    with pytest.raises(pytest.fail.Exception, match="answers without sslmode but not with") as info:
        conf.checked_server_url("postgresql://u:secret@localhost/db")
    assert "secret" not in str(info.value)


def test_a_server_that_is_down_is_not_a_failure_here(
    conf: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(admin, "reachable", lambda url: False)
    assert "sslmode=disable" in conf.checked_server_url("postgresql://u:p@localhost/db")


# --- the template database ---------------------------------------------------------------------


@pytest.fixture
def targets(conf: ModuleType, pg_base_url: str | None) -> Iterator[Any]:
    if pg_base_url is None:
        pytest.skip("Postgres is not reachable at TL_PG_URL")
    made = conf.PgTargets(pg_base_url)
    conf._PG_TARGETS[pg_base_url] = made
    try:
        yield made
    finally:
        conf._PG_TARGETS.pop(pg_base_url, None)
        made.close()


def _real() -> Callable[..., None]:
    from tl_adapters.postgres import uow

    return getattr(uow.create_schema, "__wrapped__", uow.create_schema)


def _wrapped(conf: ModuleType) -> Callable[..., None]:
    conf.install_pg_schema_template()
    from tl_adapters.postgres import uow

    return uow.create_schema


# Everything a schema holds, from pg_catalog; the schema's own name is written as `S`.
_CATALOG = {
    "relations": "SELECT c.relname, c.relkind::text, c.relpersistence::text FROM pg_class c "
    "WHERE c.relnamespace = current_schema()::regnamespace",
    "columns": "SELECT c.relname, a.attnum, a.attname, format_type(a.atttypid, a.atttypmod), "
    "a.attnotnull, a.attidentity::text, a.attgenerated::text, l.collname, "
    "pg_get_expr(d.adbin, d.adrelid) FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid "
    "LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum "
    "LEFT JOIN pg_collation l ON l.oid = a.attcollation "
    "WHERE c.relnamespace = current_schema()::regnamespace AND a.attnum > 0 "
    "AND NOT a.attisdropped",
    "constraints": "SELECT conrelid::regclass::text, conname, pg_get_constraintdef(oid), "
    "convalidated FROM pg_constraint WHERE connamespace = current_schema()::regnamespace",
    "indexes": "SELECT tablename, indexname, indexdef FROM pg_indexes "
    "WHERE schemaname = current_schema()",
    "triggers": "SELECT c.relname, t.tgname, t.tgenabled::text, pg_get_triggerdef(t.oid) "
    "FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid "
    "WHERE c.relnamespace = current_schema()::regnamespace AND NOT t.tgisinternal",
    "functions": "SELECT proname, pg_get_functiondef(oid) FROM pg_proc "
    "WHERE pronamespace = current_schema()::regnamespace",
    "types": "SELECT typname, typtype::text FROM pg_type "
    "WHERE typnamespace = current_schema()::regnamespace",
    "views": "SELECT viewname, definition FROM pg_views WHERE schemaname = current_schema()",
}


def _query(url: str, statement: str) -> list[tuple[Any, ...]]:
    engine = make_engine(url)
    try:
        with engine.connect() as conn:
            return [tuple(row) for row in conn.execute(text(statement))]
    finally:
        engine.dispose()


def _dump(url: str) -> dict[str, list[str]]:
    schema = _query(url, "SELECT current_schema()")[0][0]
    return {
        kind: sorted(repr(row).replace(schema, "S") for row in _query(url, statement))
        for kind, statement in _CATALOG.items()
    }


def _exec(url: str, statement: str) -> None:
    engine = make_engine(url)
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(statement)
    finally:
        engine.dispose()


def _database_oid(url: str) -> int:
    return _query(url, "SELECT oid::int FROM pg_database WHERE datname = current_database()")[0][0]


def _copied(conf: ModuleType, targets: Any) -> str:
    """A target that went through the wrapper; asserts that it was copied, not built."""
    target = targets.new()
    before = _database_oid(target)
    _wrapped(conf)(target)
    assert _database_oid(target) != before  # the database was replaced by a copy
    return target


def test_the_copied_schema_equals_the_real_one(conf: ModuleType, targets: Any) -> None:
    fresh = targets.new()
    _real()(fresh)
    copy = _copied(conf, targets)
    assert _dump(copy) == _dump(fresh)
    counts = {kind: len(rows) for kind, rows in _dump(copy).items()}
    assert counts["columns"] > 100 and counts["triggers"] >= 2 and counts["functions"] >= 1
    assert len([t for t in targets.templates.values() if t]) == 1


def test_the_append_only_trigger_refuses_in_a_copy(conf: ModuleType, targets: Any) -> None:
    copy = _copied(conf, targets)
    _exec(
        copy,
        "INSERT INTO events (seq, event_id, stream_id, stream_type, stream_version, event_type, "
        "schema_version, scope, payload, actor, recorded_at, effective_at, correlation_id, "
        "source, hash) VALUES (1,'e','s','t',1,'T',1,'company','{}','a',now(),now(),'c','x','h')",
    )
    for statement in ("UPDATE events SET actor = 'b'", "DELETE FROM events", "TRUNCATE events"):
        with pytest.raises(IntegrityError, match="append-only"):
            _exec(copy, statement)


def test_two_copies_do_not_see_each_others_rows(conf: ModuleType, targets: Any) -> None:
    a = _copied(conf, targets)
    _exec(a, "CREATE TABLE marker (x int)")
    _exec(a, "INSERT INTO marker VALUES (1)")
    b = _copied(conf, targets)
    assert _query(b, "SELECT to_regclass('marker')::text") == [(None,)]
    assert make_url(sqlalchemy_url(a)).database != make_url(sqlalchemy_url(b)).database


@pytest.mark.parametrize(
    "setup",
    [
        "CREATE TABLE mine (x int)",
        "CREATE SCHEMA other; CREATE TABLE other.mine (x int)",
        "CREATE FUNCTION mine() RETURNS int LANGUAGE sql AS 'SELECT 1'",
        "CREATE TYPE mine AS ENUM ('a')",
        "CREATE SCHEMA empty_one",
    ],
)
def test_a_target_with_content_keeps_it(conf: ModuleType, targets: Any, setup: str) -> None:
    target = targets.new()
    for statement in setup.split(";"):
        _exec(target, statement)
    before = _database_oid(target)
    _wrapped(conf)(target)  # the real function: the database stays
    assert _database_oid(target) == before
    assert _query(target, "SELECT to_regclass('events') IS NOT NULL") == [(1,)]
    if setup == "CREATE SCHEMA empty_one":
        assert _query(target, "SELECT to_regnamespace('empty_one') IS NOT NULL") == [(1,)]


def test_a_target_with_an_open_connection_falls_back(conf: ModuleType, targets: Any) -> None:
    target = targets.new()
    before = _database_oid(target)
    engine = make_engine(target)
    try:
        with engine.connect():
            _wrapped(conf)(target)
    finally:
        engine.dispose()
    assert _database_oid(target) == before
    assert _query(target, "SELECT to_regclass('events') IS NOT NULL") == [(1,)]


def test_a_registry_argument_and_a_foreign_target_run_the_real_function(
    conf: ModuleType, targets: Any, pg_db: str
) -> None:
    from tl_core.projection.defaults import default_registry

    target = targets.new()
    before = _database_oid(target)
    _wrapped(conf)(target, registry=default_registry())
    assert _database_oid(target) == before
    shared = _database_oid(pg_db)
    _wrapped(conf)(pg_db)  # not made by the targets: its database is never dropped
    assert _database_oid(pg_db) == shared
    assert targets.templates == {}


def test_a_failed_template_build_falls_back_and_leaves_no_database(
    conf: ModuleType, targets: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    made: list[str] = []
    create = admin.create_database
    monkeypatch.setattr(
        admin, "create_database", lambda url, name: (made.append(name), create(url, name))[1]
    )
    target = targets.new()

    def broken(url: str) -> None:
        raise RuntimeError("no template")

    assert targets.copy_template(broken, target) is False
    assert targets.copy_template(broken, target) is False  # not tried again
    assert len(made) == 2  # the target and one template attempt
    exists = f"SELECT count(*) FROM pg_database WHERE datname = '{made[1]}'"
    assert _query(target, exists) == [(0,)]


def test_a_failed_copy_gives_back_an_empty_target(
    conf: ModuleType, targets: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = targets.new()
    create = targets._create

    def failing(database: str, schema: str, *, template: str | None = None) -> str:
        if template is not None:
            raise RuntimeError("no copy")
        return create(database, schema)

    monkeypatch.setattr(targets, "_create", failing)
    _wrapped(conf)(target)  # dropped, the copy failed, made again, built by the real function
    assert _query(target, "SELECT to_regclass('events') IS NOT NULL") == [(1,)]


def test_the_switch_leaves_the_real_function_and_schema_targets(
    conf: ModuleType, targets: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from tl_adapters.postgres import uow

    monkeypatch.setenv("TL_TEST_SCHEMA_TEMPLATE", "0")
    monkeypatch.setattr(uow, "create_schema", _real())
    assert _wrapped(conf) is _real()
    adapter = conf.Adapter("postgres", tmp_path, targets.url)
    try:
        target = adapter.new_db()
        assert (
            make_url(sqlalchemy_url(str(target))).database
            == make_url(sqlalchemy_url(targets.url)).database
        )
        assert targets.owned == {}
    finally:
        adapter.close()


def test_the_adapter_hands_out_databases_and_drops_them(
    conf: ModuleType, targets: Any, tmp_path: Path
) -> None:
    adapter = conf.Adapter("postgres", tmp_path, targets.url)
    target = str(adapter.new_db())
    database = make_url(sqlalchemy_url(target)).database
    assert targets.owned == {target: database}
    adapter.close()
    assert targets.owned == {}
    assert _query(
        targets.url, f"SELECT count(*) FROM pg_database WHERE datname = '{database}'"
    ) == [(0,)]


def test_the_key_follows_the_projectors(conf: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    from tl_core.projection.record import RecordProjector

    before = conf._pg_template_key()
    assert before == conf._pg_template_key()
    original = RecordProjector.ddl
    monkeypatch.setattr(
        RecordProjector, "ddl", lambda self, dialect: [*original(self, dialect), "SELECT 1"]
    )
    assert conf._pg_template_key() != before


def test_the_template_takes_no_connection_and_keeps_none(conf: ModuleType, targets: Any) -> None:
    held: list[Any] = []
    real = _real()

    def keeps_a_connection(url: str) -> None:
        real(url)
        engine = make_engine(url)
        held.append((engine, engine.connect()))

    target = targets.new()
    try:
        assert targets.copy_template(keeps_a_connection, target) is True
        (template,) = targets.templates.values()
        assert _query(
            targets.url,
            f"SELECT datallowconn FROM pg_database WHERE datname = '{template}'",
        ) == [(False,)]
        # an autovacuum worker may visit a closed database; it does not stop a copy
        assert _query(
            targets.url,
            "SELECT count(*) FROM pg_stat_activity "
            f"WHERE datname = '{template}' AND backend_type = 'client backend'",
        ) == [(0,)]
    finally:
        for engine, connection in held:
            connection.invalidate()
            engine.dispose()


def _databases(url: str, names: list[str]) -> int:
    listed = ", ".join(f"'{name}'" for name in names)
    return _query(url, f"SELECT count(*) FROM pg_database WHERE datname IN ({listed})")[0][0]


def test_a_database_is_owned_before_its_set_up(
    conf: ModuleType, targets: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fails(url: str, schema: str) -> None:
        raise RuntimeError("no schema")

    monkeypatch.setattr(admin, "create_schema_namespace", fails)
    with pytest.raises(RuntimeError, match="no schema"):
        targets.new()
    (database,) = targets.owned.values()
    assert _databases(targets.url, [database]) == 1
    targets.close()
    assert _databases(targets.url, [database]) == 0


def test_a_database_whose_drop_fails_stays_owned(
    conf: ModuleType, targets: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = targets.new()
    database = targets.owned[target]
    with monkeypatch.context() as patch:

        def fails(url: str, name: str) -> None:
            raise RuntimeError("no drop")

        patch.setattr(admin, "drop_database", fails)
        with pytest.raises(RuntimeError, match="no drop"):
            targets.drop(target)
    assert targets.owned == {target: database}
    targets.close()
    assert _databases(targets.url, [database]) == 0
