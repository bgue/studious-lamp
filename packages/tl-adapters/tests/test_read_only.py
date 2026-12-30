"""``read_only``: a block of a unit of work that cannot write, on both adapters."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError
from tl_adapters.db import DbTarget, create_schema, make_engine, open_uow, read_only


def _numbers(conn: Connection) -> list[int]:
    return [int(n) for n in conn.execute(text("SELECT n FROM ro_probe ORDER BY n")).scalars()]


def _insert(conn: Connection, n: int) -> None:
    conn.execute(text("INSERT INTO ro_probe (n) VALUES (:n)"), {"n": n})


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    target = new_db()
    create_schema(target)
    with open_uow(target) as uow:
        uow.conn().execute(text("CREATE TABLE ro_probe (n INTEGER)"))
    return target


def test_a_write_raises_and_the_write_unit_commits_afterwards(db: DbTarget) -> None:
    with open_uow(db) as uow:
        conn = uow.conn()
        _insert(conn, 1)
        with read_only(conn):
            assert _numbers(conn) == [1]
        with pytest.raises(DBAPIError, match="read-?only"), read_only(conn):
            _insert(conn, 2)
        _insert(conn, 3)
    with open_uow(db, readonly=True) as uow:
        assert _numbers(uow.conn()) == [1, 3]


def test_a_read_unit_stays_usable_and_still_refuses_writes(db: DbTarget) -> None:
    with open_uow(db, readonly=True) as uow:
        conn = uow.conn()
        with pytest.raises(DBAPIError, match="read-?only"), read_only(conn):
            _insert(conn, 1)
        assert _numbers(conn) == []
    # the former setting is put back, not "writable"; Postgres ends the unit with this error
    with pytest.raises(DBAPIError, match="read-?only"), open_uow(db, readonly=True) as uow:
        with read_only(uow.conn()):
            pass
        _insert(uow.conn(), 2)


def test_as_the_first_statement_of_a_connection_it_leaves_the_transaction_whole(
    db: DbTarget,
) -> None:
    """A plain connection has begun nothing yet (``open_uow`` always has): what is written after
    the block belongs to the caller's transaction and goes with its rollback."""
    engine = make_engine(db)
    try:
        with engine.connect() as conn:
            with read_only(conn):
                assert _numbers(conn) == []
            _insert(conn, 1)
            conn.rollback()
        with engine.connect() as conn:
            assert _numbers(conn) == []
    finally:
        engine.dispose()
