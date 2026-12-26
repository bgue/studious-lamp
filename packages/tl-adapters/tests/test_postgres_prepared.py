"""Long statements stay prepared on a Postgres connection and answer as before (P2-TOOLS-PG4).

"Plain" is the same engine with ``TL_PG_PREPARE=off``: the driver's own path.
"""

from __future__ import annotations

import hashlib
import logging
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pg8000.core
import pytest
from sqlalchemy import Connection, Engine, event, text
from sqlalchemy.exc import DBAPIError
from tl_adapters.db import create_schema
from tl_adapters.postgres import admin, prepared
from tl_adapters.postgres.engine import make_engine, read_tx, write_tx
from tl_core import confidentiality as cf
from tl_core.confidentiality import Viewer
from tl_testkit.subjects import fill_subjects

pytestmark = pytest.mark.requires_postgres

PAD = "-- " + "x" * prepared.MIN_LENGTH + "\n"
ANN = Viewer(actor="user:ann", level=0, account="user:ann")
BO = Viewer(actor="user:bo", level=0, account="user:bo")
CTL = Viewer(actor="user:ctl", level=1, account="user:ctl")
SCOPE = "project:P1"


@contextmanager
def engine_for(url: str, *, off: bool = False, pooled: bool = True) -> Iterator[Engine]:
    with pytest.MonkeyPatch.context() as patch:
        if off:
            patch.setenv(prepared.SWITCH, "off")
        else:
            patch.delenv(prepared.SWITCH, raising=False)
        engine = make_engine(url, pooled=pooled)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def on(pg_db: str) -> Iterator[Engine]:
    with engine_for(pg_db) as engine:
        yield engine


@pytest.fixture
def plain(pg_db: str) -> Iterator[Engine]:
    with engine_for(pg_db, off=True) as engine:
        yield engine


def server_statements(conn: Connection) -> list[str]:
    """The statements the server holds for this connection (a short statement: never prepared)."""
    rows = conn.exec_driver_sql("SELECT statement FROM pg_prepared_statements ORDER BY name")
    return [str(r[0]) for r in rows]


def state_of(conn: Connection) -> Any:
    return getattr(conn.connection.dbapi_connection, "_tl_prepared")  # noqa: B009


def answer(conn: Connection, statement: Any, params: Mapping[str, Any]) -> tuple[Any, ...]:
    result = conn.execute(statement, dict(params))
    description = list(result.cursor.description)  # type: ignore[union-attr]
    rows = [tuple(r) for r in result.fetchall()]
    return rows, [[type(v) for v in r] for r in rows], description


def same_both_ways(on: Engine, plain: Engine, statement: Any, params: Mapping[str, Any]) -> Any:
    with plain.connect() as conn:
        expected = answer(conn, statement, params)
        assert server_statements(conn) == []
    with on.connect() as conn:
        for _ in range(8):  # unprepared, prepare, then past the server's five custom plans
            assert answer(conn, statement, params) == expected
        assert server_statements(conn), "the statement was not prepared"
    return expected[0]


def long(sql: str) -> Any:
    return text(PAD + sql) if not sql.startswith(("SELECT", "WITH")) else text(f"{sql}\n{PAD}")


# --- the same rows, types and description ---------------------------------------------------


@pytest.mark.parametrize(
    "value",
    ["a'b", "a\\b", "100%", "%s", "$1", "a\nb", "'); DROP TABLE t; --", "", "é☃"],
)
def test_text_values_are_the_same(on: Engine, plain: Engine, value: str) -> None:
    rows = same_both_ways(on, plain, long("SELECT CAST(:v AS text) AS v"), {"v": value})
    assert rows == [(value,)]


def test_null_boolean_json_numeric_and_timestamp_binds_are_the_same(
    on: Engine, plain: Engine
) -> None:
    statement = long(
        "SELECT CAST(:n AS text) AS n, CAST(:t AS boolean) AS t, CAST(:f AS boolean) AS f, "
        "CAST(:j AS jsonb) AS j, CAST(:d AS numeric) AS d, CAST(:w AS numeric) AS w, "
        "CAST(:ts AS timestamptz) AS ts, CAST(:i AS integer) AS i, CAST(:x AS float) AS x"
    )
    params = {
        "n": None,
        "t": True,
        "f": False,
        "j": '{"b": 1, "aa": [true, null, "é"]}',
        "d": Decimal("1.50"),
        "w": 7,
        "ts": datetime(2026, 10, 9, 12, 0, 0, 500000, tzinfo=UTC),
        "i": None,
        "x": 0.1,
    }
    rows = same_both_ways(on, plain, statement, params)
    assert rows[0][:3] == (None, 1, 0)
    assert rows[0][3] == '{"aa":[true,null,"é"],"b":1}'
    assert rows[0][4:6] == (1.5, 7)


def test_an_empty_result_keeps_its_description(on: Engine, plain: Engine) -> None:
    statement = long("SELECT 1 AS one WHERE CAST(:v AS integer) > 5")
    assert same_both_ways(on, plain, statement, {"v": 1}) == []


def test_a_with_select_is_prepared(on: Engine, plain: Engine) -> None:
    statement = long("WITH k AS (SELECT CAST(:v AS integer) AS v) SELECT v FROM k")
    assert same_both_ways(on, plain, statement, {"v": 3}) == [(3,)]


def test_the_parameter_types_are_part_of_the_key(pg_db: str) -> None:
    # SQLAlchemy casts in the text for this driver, so set the oids as a caller of
    # ``setinputsizes`` would, ahead of the listener under test
    def sizes(cursor: Any, _statement: str, _parameters: Any, context: Any) -> None:
        oid = context.execution_options.get("oid")
        if oid is not None:
            cursor.setinputsizes(oid)

    with engine_for(pg_db, off=True) as engine:
        event.listen(engine, "do_execute", sizes)
        prepared.install(engine)
        _two_types(engine)


def _two_types(on: Engine) -> None:
    statement = long("SELECT pg_typeof(:v)::text")
    number = statement.execution_options(oid=23)
    words = statement.execution_options(oid=25)
    with on.connect() as conn:
        first = [conn.execute(number, {"v": "1"}).scalar() for _ in range(3)]
        second = [conn.execute(words, {"v": "1"}).scalar() for _ in range(3)]
        keys = list(state_of(conn).prepared)
    assert (first, second) == (["integer"] * 3, ["text"] * 3)
    assert [k[1] for k in keys] == [(23,), (25,)] and keys[0][0] == keys[1][0]


def test_values_travel_as_binds_and_the_text_is_converted_once(on: Engine) -> None:
    statement = long("SELECT CAST(:v AS text) AS v")
    prepared._numbered.cache_clear()  # pyright: ignore[reportPrivateUsage]
    with on.connect() as conn:
        for value in ("secret-one", "secret-two", "secret-three"):
            assert conn.execute(statement, {"v": value}).scalar() == value
        held = server_statements(conn)
    assert len(held) == 1 and "$1" in held[0] and "secret" not in held[0]
    assert prepared._numbered.cache_info().misses == 1  # pyright: ignore[reportPrivateUsage]


def test_the_second_run_prepares_and_other_statements_take_the_drivers_path(on: Engine) -> None:
    short = text("SELECT CAST(:v AS integer)")
    no_parameters = long("SELECT 1")
    padded = "x" * prepared.MIN_LENGTH
    write = text(f"WITH k AS (DELETE FROM t WHERE a = :v RETURNING a) SELECT a FROM k -- {padded}")
    with write_tx(on) as conn:
        conn.exec_driver_sql("CREATE TABLE t (a integer)")
        for _ in range(3):
            conn.execute(short, {"v": 1})
            conn.execute(no_parameters)
            conn.execute(write, {"v": 1})
        assert server_statements(conn) == []
        conn.execute(long("SELECT CAST(:v AS integer)"), {"v": 1})
        assert server_statements(conn) == []
        conn.execute(long("SELECT CAST(:v AS integer)"), {"v": 2})
        assert len(server_statements(conn)) == 1


@pytest.mark.parametrize(
    ("statement", "parameters", "expected"),
    [
        ("SELECT" + " " * 4000, (1,), True),
        ("  with k as (select 1) select" + " " * 4000, [1], True),
        ("SELECT" + " " * 3994, (1,), True),
        ("SELECT" + " " * 3993, (1,), False),
        ("SELECT" + " " * 4000, (), False),
        ("SELECT" + " " * 4000, {"a": 1}, False),
        ("UPDATE t SET a = 1" + " " * 4000, (1,), False),
        ("WITH k AS (SELECT 1) UPDATE t AS u SET a = 1" + " " * 4000, (1,), False),
        ("WITH k AS (SELECT 1) INSERT INTO t SELECT 1" + " " * 4000, (1,), False),
    ],
)
def test_what_qualifies(statement: str, parameters: Any, expected: bool) -> None:
    assert prepared.qualifies(statement, parameters) is expected


# --- the hidden statement --------------------------------------------------------------------


def _insert(conn: Connection, table: str, number: int, values: Mapping[str, Any]) -> None:
    found = conn.execute(
        text(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_name = :t AND table_schema = current_schema() "
            "AND is_nullable = 'NO' AND column_default IS NULL"
        ),
        {"t": table},
    ).all()
    row: dict[str, Any] = {}
    for name, kind in found:
        if kind.startswith(("timestamp", "date")):
            row[name] = "2026-11-01T00:00:00+00:00"
        else:
            row[name] = (
                number if kind in ("integer", "bigint", "numeric", "boolean") else f"x{number}"
            )
    row.update(values)
    marks = ", ".join(f":{k}" for k in row)
    conn.execute(text(f"INSERT INTO {table} ({', '.join(row)}) VALUES ({marks})"), row)


CLASSES = {"c_int": "internal", "c_res": "restricted", "c_priv": "privileged"}
IDS = [*CLASSES, "k_res", "k_int", "nothing"]


def _clear(conn: Connection, account: str) -> None:
    values = {"clearance_id": f"cl-{account}", "scope": SCOPE, "record_id": "c_priv"}
    _insert(conn, "cur_correspondence_clearance", 1, {**values, "account": account})


@pytest.fixture
def world(pg_db: str) -> str:
    create_schema(pg_db)
    with engine_for(pg_db, off=True) as engine, write_tx(engine) as conn:
        record = {"scope": SCOPE, "psets_json": "{}"}
        for n, (rid, cls) in enumerate(CLASSES.items()):
            kind = "correspondence.Correspondence"
            _insert(conn, "cur_core_record", n, {**record, "id": rid, "type": kind, "title": rid})
            values = {"id": rid, "scope": SCOPE, "confidentiality": cls}
            _insert(conn, "cur_correspondence_correspondence", n, values)
        for n, (rid, subject) in enumerate({"k_res": "c_res", "k_int": "c_int"}.items(), 10):
            kind = "core.Constraint"
            _insert(conn, "cur_core_record", n, {**record, "id": rid, "type": kind, "title": rid})
            values = {"id": rid, "scope": SCOPE, "subject_id": subject}
            _insert(conn, "cur_core_constraint", n, values)
        _clear(conn, "user:ann")
        fill_subjects(conn)
    return pg_db


def forms(conn: Connection, viewer: Viewer) -> dict[str, Any]:
    """The answers of every form of the hidden statement, for this viewer."""
    found: dict[str, Any] = {
        "is_hidden": {i for i in IDS if cf.is_hidden(conn, i, viewer)},
        "hidden_among": cf.hidden_among(conn, IDS, viewer),
    }
    for name, make in (("not_hidden", cf.not_hidden), ("not_hidden_each", cf.not_hidden_each)):
        clause, params = make("r.id", viewer)
        statement = text(f"SELECT r.id FROM cur_core_record r WHERE {clause} ORDER BY r.id")
        found[name] = [str(r[0]) for r in conn.execute(statement, params)]
    return found


def expected(hidden: set[str]) -> dict[str, Any]:
    visible = sorted(set(IDS) - hidden - {"nothing"})
    return {
        "is_hidden": hidden,
        "hidden_among": hidden,
        "not_hidden": visible,
        "not_hidden_each": visible,
    }


def test_the_hidden_statement_answers_the_same_in_every_form(world: str) -> None:
    for viewer in (cf.LOWEST, ANN, CTL):
        with engine_for(world) as on, engine_for(world, off=True) as plain:
            with plain.connect() as conn:
                want = forms(conn, viewer)
                assert server_statements(conn) == []
            with on.connect() as conn:
                for _ in range(8):
                    assert forms(conn, viewer) == want
                # the whole-ledger forms have no parameter for a viewer with no account
                assert len(server_statements(conn)) == (2 if viewer == cf.LOWEST else 4)


def test_two_viewers_on_one_connection_each_get_their_own_answers(world: str) -> None:
    # same level: the same text, so the account and actor are what differ, and they are binds
    text_ann = cf.hidden_sql(ANN, only="hr.id = :_cf_id")
    assert text_ann == cf.hidden_sql(BO, only="hr.id = :_cf_id")
    assert text_ann is not None and "user:ann" not in text_ann and ":_cf_acct" in text_ann
    # another level: the classes are part of the text
    assert cf.hidden_sql(CTL, only="hr.id = :_cf_id") != text_ann
    with engine_for(world) as on, on.connect() as conn:
        for _ in range(4):
            assert forms(conn, ANN) == expected({"c_res", "k_res"})
            assert forms(conn, BO) == expected({"c_res", "c_priv", "k_res"})
            assert forms(conn, CTL) == expected({"c_priv"})
        held = server_statements(conn)
    assert held and not any("user:" in s for s in held)


def test_a_change_of_class_or_clearance_shows_on_the_next_run(world: str) -> None:
    update = text(
        "UPDATE cur_correspondence_correspondence SET confidentiality = :c WHERE id = 'c_int'"
    )
    with engine_for(world) as on:
        with on.connect() as conn:
            for _ in range(8):
                assert not cf.is_hidden(conn, "c_int", BO)
                assert cf.is_hidden(conn, "c_priv", BO)
            conn.commit()
            with write_tx(on) as writer:
                writer.execute(update, {"c": "restricted"})
                _clear(writer, "user:bo")
            assert cf.is_hidden(conn, "c_int", BO)
            assert not cf.is_hidden(conn, "c_priv", BO)
            conn.commit()
            with write_tx(on) as writer:
                writer.execute(update, {"c": "internal"})
                writer.exec_driver_sql(
                    "DELETE FROM cur_correspondence_clearance WHERE account = 'user:bo'"
                )
            assert not cf.is_hidden(conn, "c_int", BO)
            assert cf.is_hidden(conn, "c_priv", BO)
            assert len(server_statements(conn)) == 1


def test_the_generic_plan_reads_a_large_ledger_by_index(world: str) -> None:
    with engine_for(world, off=True) as plain, write_tx(plain) as conn:
        conn.exec_driver_sql(
            "INSERT INTO cur_core_record (id, type, scope, key, title, psets_json, "
            "created_at, updated_at, version, last_seq) "
            "SELECT 'n' || i, type, scope, 'n' || i, title, psets_json, created_at, updated_at, "
            "version, last_seq FROM cur_core_record, generate_series(1, 20000) AS i "
            "WHERE id = 'c_res'"
        )
        fill_subjects(conn)
        conn.exec_driver_sql("ANALYZE cur_core_record")
        conn.exec_driver_sql("ANALYZE cur_core_subject")
    sql = cf.hidden_sql(ANN, only="hr.id = :_cf_id")
    statement = text(f"SELECT 1 FROM cur_core_record x WHERE x.id = :_cf_id AND x.id IN ({sql})")
    with engine_for(world) as on, on.connect() as conn:
        conn.exec_driver_sql("SET plan_cache_mode = force_generic_plan")
        params = cf.params_for(str(sql), ANN)
        for record_id, hidden in [("c_res", True), ("c_int", False), ("n7", True)] * 3:
            found = conn.execute(statement, {**params, "_cf_id": record_id}).first()
            assert (found is not None) is hidden
        generic = conn.exec_driver_sql("SELECT sum(generic_plans) FROM pg_prepared_statements")
        assert int(generic.scalar() or 0) > 0
        (held,) = server_statements(conn)
        plan = "\n".join(str(r[0]) for r in conn.exec_driver_sql(f"EXPLAIN (GENERIC_PLAN) {held}"))
    assert "Index" in plan
    assert "Seq Scan on cur_core_record" not in plan


# --- failures and change under a prepared statement ------------------------------------------


@pytest.fixture
def table(pg_db: str) -> str:
    with engine_for(pg_db, off=True) as engine, write_tx(engine) as conn:
        conn.exec_driver_sql("CREATE TABLE t (a integer, b text)")
        conn.exec_driver_sql("INSERT INTO t VALUES (1, 'one'), (2, 'two')")
    return pg_db


STAR = long("SELECT * FROM t WHERE a >= :a ORDER BY a")
NAMED = long("SELECT b FROM t WHERE a >= :a ORDER BY a")
ROWS = [(1, "one"), (2, "two")]


def run(engine: Engine, statement: Any = STAR, a: int = 1) -> list[tuple[Any, ...]]:
    with engine.connect() as conn:
        return [tuple(r) for r in conn.execute(statement, {"a": a})]


def change(engine: Engine, *statements: str) -> None:
    with write_tx(engine) as conn:
        for statement in statements:
            conn.exec_driver_sql(statement)


def test_after_a_rolled_back_transaction(table: str) -> None:
    with engine_for(table) as on, on.connect() as conn:
        for _ in range(2):  # prepared inside a transaction that is rolled back
            assert len(conn.execute(STAR, {"a": 1}).all()) == 2
        conn.rollback()
        assert [tuple(r) for r in conn.execute(STAR, {"a": 2})] == [(2, "two")]


def test_the_drivers_error_is_the_same(table: str) -> None:
    statement = long("SELECT a / CAST(:d AS integer) FROM t WHERE a = 2")
    raised: list[tuple[type, type, str]] = []
    for off in (True, False):
        with engine_for(table, off=off) as engine, engine.connect() as conn:
            for _ in range(2):
                conn.execute(statement, {"d": 1})
            with pytest.raises(DBAPIError) as caught:
                conn.execute(statement, {"d": 0})
            raised.append((type(caught.value), type(caught.value.orig), str(caught.value.orig)))
    assert raised[0] == raised[1]


def test_after_an_error_in_the_statement_itself(table: str) -> None:
    statement = long("SELECT a / CAST(:d AS integer) FROM t WHERE a = 2")
    with engine_for(table) as on, on.connect() as conn:
        for _ in range(2):
            assert conn.execute(statement, {"d": 1}).scalar() == 2
        with pytest.raises(DBAPIError, match="22012"):
            conn.execute(statement, {"d": 0})
        with pytest.raises(DBAPIError, match="25P02"):
            conn.execute(statement, {"d": 1})
        conn.rollback()
        assert conn.execute(statement, {"d": 2}).scalar() == 1


def test_after_the_table_is_dropped_and_made_again(table: str) -> None:
    with engine_for(table) as on:
        assert run(on) == run(on) == ROWS
        change(on, "DROP TABLE t", "CREATE TABLE t (a integer, b text)")
        change(on, "INSERT INTO t VALUES (3, 'three')")
        assert run(on) == [(3, "three")]
        change(on, "DROP TABLE t")
        with pytest.raises(DBAPIError, match="42P01"):
            run(on)


def test_after_a_column_is_added(table: str) -> None:
    with engine_for(table) as on:
        assert run(on) == run(on) == ROWS
        assert run(on, NAMED) == run(on, NAMED) == [("one",), ("two",)]
        change(on, "ALTER TABLE t ADD COLUMN c integer DEFAULT 9")
        assert run(on, NAMED) == [("one",), ("two",)]
        with pytest.raises(DBAPIError, match="0A000"):  # the driver's ordinary error, once
            run(on)
        assert run(on) == run(on) == [(1, "one", 9), (2, "two", 9)]
        with on.connect() as conn:
            assert len(server_statements(conn)) == 2  # not evicted, not prepared again
            assert list(state_of(conn).prepared.values()).count(None) == 1


def test_after_the_search_path_is_set(table: str, pg_base_url: str) -> None:
    other = "tl_t_other_pg4"
    admin.create_schema_namespace(pg_base_url, other)
    try:
        with engine_for(table) as on:
            with write_tx(on) as conn:
                conn.exec_driver_sql(f"CREATE TABLE {other}.t (a integer, b text)")
                conn.exec_driver_sql(f"INSERT INTO {other}.t VALUES (5, 'five')")
            with on.connect() as conn:
                for _ in range(8):
                    assert [tuple(r) for r in conn.execute(STAR, {"a": 1})] == ROWS
                conn.exec_driver_sql(f"SET search_path TO {other}")
                assert [tuple(r) for r in conn.execute(STAR, {"a": 1})] == [(5, "five")]
    finally:
        admin.drop_schema_namespace(pg_base_url, other)


def test_after_the_server_forgot_the_statement(table: str) -> None:
    with engine_for(table) as on, on.connect() as conn:
        for _ in range(2):
            conn.execute(STAR, {"a": 1})
        conn.exec_driver_sql("DEALLOCATE ALL")
        with pytest.raises(DBAPIError, match="26000"):
            conn.execute(STAR, {"a": 1})
        conn.rollback()
        assert [tuple(r) for r in conn.execute(STAR, {"a": 1})] == ROWS


def test_a_failed_prepare_leaves_no_entry(table: str) -> None:
    with engine_for(table) as on:
        assert run(on) == ROWS  # seen
        change(on, "ALTER TABLE t RENAME TO u")
        with on.connect() as conn:
            with pytest.raises(DBAPIError, match="42P01"):
                conn.execute(STAR, {"a": 1})
            assert state_of(conn).prepared == {}
            assert not conn.connection.dbapi_connection._statement_nums  # type: ignore[union-attr]
        change(on, "ALTER TABLE u RENAME TO t")
        with on.connect() as conn:
            assert [tuple(r) for r in conn.execute(STAR, {"a": 1})] == ROWS
            assert len(server_statements(conn)) == len(state_of(conn).prepared) == 1


def test_an_unencodable_value_drops_the_connection(on: Engine) -> None:
    statement = long("SELECT CAST(:v AS text)")
    for _ in range(7):
        with on.connect() as conn:
            for _ in range(2):
                assert conn.execute(statement, {"v": "ok"}).scalar() == "ok"
            pid = conn.exec_driver_sql("SELECT pg_backend_pid()").scalar()
            with pytest.raises(UnicodeEncodeError):
                conn.execute(statement, {"v": "\ud800"})
        with on.connect() as conn:
            assert conn.exec_driver_sql("SELECT pg_backend_pid()").scalar() != pid
            assert conn.execute(statement, {"v": "after"}).scalar() == "after"


def test_a_pooled_connection_taken_by_another_thread(on: Engine) -> None:
    statement = long("SELECT CAST(:v AS integer)")
    seen: list[tuple[Any, ...]] = []

    def work() -> None:
        with on.connect() as conn:
            value = conn.execute(statement, {"v": len(seen)}).scalar()
            pid = conn.exec_driver_sql("SELECT pg_backend_pid()").scalar()
            seen.append((value, pid, len(server_statements(conn))))

    for _ in range(3):
        thread = threading.Thread(target=work)
        thread.start()
        thread.join()
    assert [s[0] for s in seen] == [0, 1, 2]
    assert len({s[1] for s in seen}) == 1
    assert [s[2] for s in seen] == [0, 1, 1]


def check(n: int) -> Any:
    """A text that starts as the single-record check's does."""
    return long(f"{prepared.CHECK_PREFIX}SELECT CAST(:v AS text)) AND {n} = {n}")


def test_at_most_8_are_held_and_others_take_at_most_4(on: Engine) -> None:
    others = [long(f"SELECT CAST(:v AS integer) + {n}") for n in range(12)]
    with on.connect() as conn:
        for n, statement in enumerate(others):
            assert [conn.execute(statement, {"v": 1}).scalar() for _ in range(3)] == [n + 1] * 3
        held = server_statements(conn)
        assert len(held) == 4
        assert [conn.execute(s, {"v": 2}).scalar() for s in others] == list(range(2, 14))
        assert server_statements(conn) == held  # nothing evicted


def test_the_single_record_check_keeps_its_slots(world: str) -> None:
    sent: list[str] = []
    with engine_for(world) as on:
        event.listen(on, "before_cursor_execute", lambda *a: sent.append(a[2]))
        with on.connect() as conn:
            assert cf.is_hidden(conn, "c_res", BO)
        (own,) = sent
        assert own.startswith(prepared.CHECK_PREFIX.replace(":_cf_id", "%s"))
    with engine_for(world) as on, on.connect() as conn:
        for n in range(8):
            statement = long(f"SELECT CAST(:v AS integer) + {n}")
            for _ in range(3):
                conn.execute(statement, {"v": 1})
        assert len(server_statements(conn)) == 4
        for _ in range(3):
            assert cf.is_hidden(conn, "c_res", BO)
        held = server_statements(conn)
        assert len(held) == 5 and any(h.startswith("SELECT 1 FROM cur_core_record") for h in held)


def test_checks_may_use_all_8_and_others_then_run_unprepared(world: str) -> None:
    with engine_for(world) as on, on.connect() as conn:
        for n in range(10):
            for _ in range(3):
                assert conn.execute(check(n), {"_cf_id": "a", "v": "b"}).first() is None
        assert len(server_statements(conn)) == prepared.MAX_PREPARED == 8
        statement = long("SELECT CAST(:v AS integer)")
        assert [conn.execute(statement, {"v": 1}).scalar() for _ in range(3)] == [1, 1, 1]
        assert len(server_statements(conn)) == 8


# --- the name says what the statement is (a pooler that hands sessions over) -----------------


def swap(first: Connection, second: Connection) -> None:
    """Give each driver connection the other's server session, as a transaction pooler does."""
    one: Any = first.connection.dbapi_connection
    two: Any = second.connection.dbapi_connection
    for name in ("_sock", "_usock"):
        ours, theirs = getattr(one, name), getattr(two, name)
        setattr(one, name, theirs)
        setattr(two, name, ours)


def ask(conn: Connection, statement: Any, v: int = 1) -> Any:
    with conn.begin():
        return conn.execute(statement, {"v": v}).scalar()


PLUS = [long(f"SELECT CAST(:v AS integer) + {n}") for n in (100, 200, 300)]


def test_the_name_is_the_hash_of_the_text_and_types(on: Engine) -> None:
    with on.connect() as conn:
        for _ in range(2):
            ask(conn, PLUS[0])
        with conn.begin():
            found = conn.exec_driver_sql("SELECT name, statement FROM pg_prepared_statements")
            ((name, held),) = [tuple(r) for r in found]
    digest = hashlib.sha256(b"()\0" + str(held).encode()).hexdigest()
    assert name == f"tl_{digest[:40]}"


def test_swapped_sessions_never_give_a_wrong_answer(on: Engine) -> None:
    with on.connect() as one, on.connect() as two:
        for _ in range(2):
            assert ask(one, PLUS[0]) == 101
            assert ask(two, PLUS[1]) == 201
        swap(one, two)
        try:
            # the other session has no statement of this name: an error, not the other's answer
            with pytest.raises(DBAPIError, match="26000"):
                ask(one, PLUS[0])
            with pytest.raises(DBAPIError, match="26000"):
                ask(two, PLUS[1])
            assert (ask(one, PLUS[0]), ask(two, PLUS[1])) == (101, 201)
        finally:
            swap(one, two)


def test_swapped_sessions_holding_the_same_statement_answer_right(on: Engine) -> None:
    with on.connect() as one, on.connect() as two:
        for _ in range(2):
            assert (ask(one, PLUS[0], 1), ask(two, PLUS[0], 2)) == (101, 102)
        swap(one, two)
        try:
            assert (ask(one, PLUS[0], 3), ask(two, PLUS[0], 4)) == (103, 104)
        finally:
            swap(one, two)


def test_a_name_the_session_already_holds_fails_once(on: Engine) -> None:
    with on.connect() as one, on.connect() as two:
        for _ in range(2):
            ask(two, PLUS[2])
        ask(one, PLUS[2])  # seen, not yet prepared
        swap(one, two)
        try:
            with pytest.raises(DBAPIError, match="42P05"):
                ask(one, PLUS[2])
            assert list(state_of(one).prepared.values()) == [None]
            assert [ask(one, PLUS[2], v) for v in (1, 2)] == [301, 302]
        finally:
            swap(one, two)


# --- a failure that leaves the answer unread -------------------------------------------------


@pytest.mark.parametrize("off", [False, True])
def test_a_value_that_will_not_convert_drops_the_connection(world: str, off: bool) -> None:
    statement = long("SELECT CAST(:v AS timestamptz) FROM generate_series(1, 3)")
    with engine_for(world, off=off) as engine:
        with engine.connect() as conn:
            for _ in range(2):
                conn.execute(statement, {"v": "2026-01-01T00:00:00+00:00"}).all()
                assert cf.is_hidden(conn, "c_res", BO)
            pid = conn.exec_driver_sql("SELECT pg_backend_pid()").scalar()
        with pytest.raises((ValueError, OverflowError)), engine.connect() as conn:
            conn.execute(statement, {"v": "9999-12-31T23:59:59-05:00"})
        found = []
        for record_id in ("c_res", "c_int", "c_res", "c_int"):
            with engine.connect() as conn:
                found.append(cf.is_hidden(conn, record_id, BO))
                assert conn.exec_driver_sql("SELECT pg_backend_pid()").scalar() != pid
        assert found == [True, False, True, False]


# --- errors that keep the connection ---------------------------------------------------------


def test_after_a_statement_timeout(on: Engine) -> None:
    statement = long("SELECT CAST(:v AS integer) FROM pg_sleep(CAST(:s AS float))")
    with on.connect() as conn:
        pid = conn.exec_driver_sql("SELECT pg_backend_pid()").scalar()
        for v in (1, 2):
            assert conn.execute(statement, {"v": v, "s": 0}).scalar() == v
        conn.exec_driver_sql("SET LOCAL statement_timeout = '50ms'")
        with pytest.raises(DBAPIError, match="57014"):
            conn.execute(statement, {"v": 3, "s": 2})
        conn.rollback()
        assert conn.execute(statement, {"v": 4, "s": 0}).scalar() == 4
        assert conn.exec_driver_sql("SELECT pg_backend_pid()").scalar() == pid


def test_after_a_rolled_back_savepoint(on: Engine) -> None:
    statement = long("SELECT 10 / CAST(:v AS integer)")
    with on.connect() as conn, conn.begin():
        point = conn.begin_nested()  # prepared inside the savepoint, then an error there
        for _ in range(2):
            assert conn.execute(statement, {"v": 1}).scalar() == 10
        with pytest.raises(DBAPIError, match="22012"):
            conn.execute(statement, {"v": 0})
        point.rollback()
        assert conn.execute(statement, {"v": 2}).scalar() == 5
        assert len(server_statements(conn)) == 1


def test_the_record_of_runs_is_bounded(on: Engine) -> None:
    with on.connect() as conn, pytest.MonkeyPatch.context() as patch:
        patch.setattr(prepared, "MAX_SEEN", 3)
        for n in range(10):
            conn.execute(long(f"SELECT CAST(:v AS integer) + {n}"), {"v": 1})
        assert len(state_of(conn).seen) <= 3


# --- unchanged around it ---------------------------------------------------------------------


def test_read_and_write_transactions_are_as_before(table: str) -> None:
    with engine_for(table) as on:
        counted: list[str] = []
        event.listen(on, "before_cursor_execute", lambda *a: counted.append(a[2]))
        for _ in range(3):
            with read_tx(on) as conn:
                assert len(conn.execute(STAR, {"a": 1}).all()) == 2
        with pytest.raises(DBAPIError, match="25006"), read_tx(on) as conn:
            conn.exec_driver_sql("DELETE FROM t")
        assert len(counted) == 8  # the events the statement counting tests count, as before
        with write_tx(on) as conn:
            conn.execute(text("UPDATE t SET b = :b WHERE a = 1"), {"b": "uno"})
            assert conn.execute(STAR, {"a": 1}).first() is not None
        assert run(on) == [(1, "uno"), (2, "two")]


def test_the_switch_leaves_the_driver_path(pg_db: str) -> None:
    statement = long("SELECT CAST(:v AS integer)")
    with engine_for(pg_db, off=True) as off, off.connect() as conn:
        for _ in range(3):
            assert conn.execute(statement, {"v": 1}).scalar() == 1
        assert server_statements(conn) == []
        assert not hasattr(conn.connection.dbapi_connection, "_tl_prepared")


def test_the_installed_driver_has_what_is_used() -> None:
    # fails when an upgrade of pg8000 takes away something the listener uses
    assert prepared.missing_driver_attributes() == []


def test_a_missing_driver_attribute_means_no_listener_and_one_warning(
    pg_db: str, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delattr(pg8000.core.CoreConnection, "execute_named")
    assert prepared.missing_driver_attributes() == ["execute_named"]
    prepared._warn_once.cache_clear()  # pyright: ignore[reportPrivateUsage]
    statement = long("SELECT CAST(:v AS integer)")
    with caplog.at_level(logging.WARNING, logger=prepared.__name__):
        for _ in range(2):
            with engine_for(pg_db) as engine, engine.connect() as conn:
                for _ in range(3):
                    assert conn.execute(statement, {"v": 1}).scalar() == 1
                assert server_statements(conn) == []
    assert len([r for r in caplog.records if r.name == prepared.__name__]) == 1
