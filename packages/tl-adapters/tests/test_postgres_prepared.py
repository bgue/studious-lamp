"""The hidden-record statement is prepared on a connection that sees it again (P2-TOOLS-PG3)."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, text
from tl_adapters.postgres import prepared
from tl_adapters.postgres.engine import make_engine, read_tx

pytestmark = pytest.mark.requires_postgres

NASTY = [
    "plain",
    "it's",
    "back\\slash",
    "a\\'; DROP TABLE x; --",
    "100%",
    "%s",
    "",
    "naïve ☃",
    "line\nbreak",
    "$1",
]


@pytest.fixture
def engine(pg_base_url: str | None) -> Iterator[Engine]:
    if pg_base_url is None:
        if os.environ.get("TL_REQUIRE_POSTGRES") == "1":
            pytest.fail("Postgres is not reachable at TL_PG_URL")
        pytest.skip("Postgres is not reachable at TL_PG_URL")
    made = make_engine(pg_base_url, pooled=True)
    try:
        yield made
    finally:
        made.dispose()


def _named(conn: object) -> int:
    row = conn.exec_driver_sql(  # type: ignore[attr-defined]
        "SELECT count(*) FROM pg_prepared_statements WHERE name LIKE 'tl_p_%'"
    ).scalar()
    return int(row)


def test_a_marked_statement_is_prepared_from_its_second_run_and_answers_the_same(
    engine: Engine,
) -> None:
    marked = text(f"SELECT {prepared.MARK} CAST(:a AS text) AS a, CAST(:b AS int) AS b")
    with engine.connect() as conn:
        for value in NASTY:
            for n in range(4):
                row = conn.execute(marked, {"a": value, "b": n}).one()
                assert tuple(row) == (value, n)
        assert _named(conn) == 1


def test_none_bool_and_int_values_are_literals_too(engine: Engine) -> None:
    marked = text(
        f"SELECT {prepared.MARK} CAST(:a AS text), CAST(:b AS boolean), CAST(:c AS bigint)"
    )
    with engine.connect() as conn:
        for _ in range(3):
            assert tuple(conn.execute(marked, {"a": None, "b": True, "c": -7}).one()) == (
                None,
                1,
                -7,
            )
            assert tuple(conn.execute(marked, {"a": "x", "b": False, "c": 2**40}).one()) == (
                "x",
                0,
                2**40,
            )
        assert _named(conn) == 1


def test_one_run_prepares_nothing_and_an_unmarked_statement_never(engine: Engine) -> None:
    with engine.connect() as conn:
        conn.execute(text(f"SELECT {prepared.MARK} CAST(:a AS text)"), {"a": "x"}).all()
        assert _named(conn) == 0
        for _ in range(5):
            conn.execute(text("SELECT CAST(:a AS text)"), {"a": "x"}).all()
        assert _named(conn) == 0


def test_a_value_that_is_not_a_plain_kind_is_sent_as_before(engine: Engine) -> None:
    marked = text(f"SELECT {prepared.MARK} CAST(:a AS double precision)")
    with engine.connect() as conn:
        for _ in range(4):
            assert conn.execute(marked, {"a": 1.5}).scalar() == 1.5
        assert _named(conn) == 0
        for _ in range(4):  # a NUL is refused by the server in either form
            with pytest.raises(Exception, match=r".*"):
                conn.execute(text(f"SELECT {prepared.MARK} CAST(:a AS text)"), {"a": "a\x00b"})
            conn.rollback()
        assert _named(conn) == 0


def test_the_switch_turns_it_off(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(prepared.ENV_SWITCH, "off")
    marked = text(f"SELECT {prepared.MARK} CAST(:a AS text)")
    with engine.connect() as conn:
        for _ in range(5):
            assert conn.execute(marked, {"a": "x"}).scalar() == "x"
        assert _named(conn) == 0


def test_a_connection_holds_at_most_the_cap_and_every_answer_stays_right(engine: Engine) -> None:
    with engine.connect() as conn:
        for i in range(prepared.MAX_PER_CONNECTION + 8):
            marked = text(f"SELECT {prepared.MARK} CAST(:a AS text), {i}")
            for _ in range(3):
                assert tuple(conn.execute(marked, {"a": "v"}).one()) == ("v", i)
        assert _named(conn) == prepared.MAX_PER_CONNECTION


def test_a_read_only_snapshot_prepares_too(engine: Engine) -> None:
    marked = text(f"SELECT {prepared.MARK} CAST(:a AS text)")
    with read_tx(engine) as conn:
        for _ in range(4):
            assert conn.execute(marked, {"a": "ro"}).scalar() == "ro"
        assert _named(conn) == 1


def test_a_statement_with_no_values_and_a_percent_sign_is_prepared(engine: Engine) -> None:
    marked = text(f"SELECT {prepared.MARK} 'a%%b' LIKE 'a%%'")
    with engine.connect() as conn:
        for _ in range(4):
            assert conn.execute(marked).scalar() in (True, 1)
        assert _named(conn) == 1


def test_the_mark_is_the_one_the_hidden_statement_carries() -> None:
    from tl_core import confidentiality as cf

    assert cf.PREPARE_MARK == prepared.MARK
    viewer = cf.Viewer(actor="user:a", level=0, account="user:a")
    for only in (None, "hr.id = :_cf_id"):
        sql = cf.hidden_sql(viewer, only=only)
        assert sql is not None
        assert sql.count(prepared.MARK) == 1
