"""The channel tables: DDL on both dialects, one shape on each, no address on the record."""

from __future__ import annotations

import re

import pytest
from sqlalchemy import Engine, text
from tl_mod_channel.names import BINDING_TABLE, OPERATIONAL_TABLES
from tl_schema.ddl_loader import statements

BINDING_COLUMNS = [
    "id",
    "scope",
    "account",
    "adapter",
    "adapter_instance",
    "address_kind",
    "address_hash",
    "hash_key_id",
    "state",
    "consent",
    "consent_version",
    "opt_out_reason",
    "relay_opt_in",
    "last_seq",
]
OPS_COLUMNS = {
    "ch_address": ["binding_id", "adapter_instance", "address_kind", "address", "purge_after"],
    "ch_proof": ["binding_id", "code_hash", "attempts", "sends_hour", "expires_at"],
    "ch_session": [
        "binding_id",
        "record_id",
        "plan_json",
        "nonce",
        "attempts",
        "used",
        "expires_at",
    ],
    "ch_notice": [
        "notice_id",
        "binding_id",
        "record_id",
        "record_key",
        "template_id",
        "class",
        "kind",
        "state",
        "units",
        "created_at",
    ],
    "ch_meter": ["project", "month", "kind", "units", "usd_micro"],
    "ch_instance": ["adapter", "instance_id"],
    "ch_cursor": ["name", "seq"],
    "ch_form_try": ["binding_id", "try_day", "try_count", "locked_at"],
    "ch_form_fill": [
        "binding_id",
        "fill_id",
        "template_pin_json",
        "target_json",
        "state_json",
        "answers_json",
        "started_at",
        "touched_at",
        "nonce",
    ],
    "ch_form_link": ["link_hash", "binding_id", "fill_id", "digest", "expires_at", "used"],
}


def columns(engine: Engine, table: str) -> list[str]:
    """Column names in order (the SQLAlchemy inspector trips over Postgres collations on pg8000)."""
    with engine.connect() as conn:
        if engine.dialect.name == "sqlite":
            rows = conn.execute(text(f"PRAGMA table_info({table})")).all()
            return [str(r[1]) for r in rows]
        rows = conn.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = :t AND table_schema = current_schema() "
                "ORDER BY ordinal_position"
            ),
            {"t": table},
        ).all()
        return [str(r[0]) for r in rows]


def test_the_binding_table_has_the_columns_and_no_address(engine: Engine) -> None:
    assert columns(engine, BINDING_TABLE) == BINDING_COLUMNS
    assert "address" not in BINDING_COLUMNS and "address_hash" in BINDING_COLUMNS


@pytest.mark.parametrize("table", OPERATIONAL_TABLES)
def test_each_operational_table_has_the_spec_columns(engine: Engine, table: str) -> None:
    assert columns(engine, table) == OPS_COLUMNS[table]


def test_the_nine_operational_tables_are_the_spec_ones() -> None:
    assert set(OPERATIONAL_TABLES) == set(OPS_COLUMNS)
    assert len(set(OPERATIONAL_TABLES)) == len(OPERATIONAL_TABLES)


def test_the_ddl_is_idempotent(engine: Engine, dialect: str) -> None:
    from tl_mod_channel.projectors import BindingProjector

    with engine.begin() as conn:
        for stmt in BindingProjector().ddl(dialect):
            conn.execute(text(stmt))
    assert columns(engine, BINDING_TABLE) == BINDING_COLUMNS


def _names(ddl: str) -> list[tuple[str, str]]:
    """(column, base type family) of a CREATE TABLE, in order."""
    body = ddl.split("(", 1)[1].rsplit(")", 1)[0]
    found: list[tuple[str, str]] = []
    for line in body.splitlines():
        match = re.match(r"\s+(\w+)\s+(TEXT|INTEGER|BIGINT|BOOLEAN|JSONB)\b", line)
        if match:
            family = {"INTEGER": "int", "BIGINT": "int", "TEXT": "text", "JSONB": "text"}.get(
                match.group(2), match.group(2)
            )
            found.append((match.group(1), family))
    return found


@pytest.mark.parametrize("table", [BINDING_TABLE, *OPERATIONAL_TABLES])
def test_sqlite_and_postgres_ddl_give_the_same_table_shape(table: str) -> None:
    """Same column names, order and type family on both dialects."""
    lite = [(n, f) for n, f in _names(statements(table, "sqlite")[0])]
    pg = [(n, f) for n, f in _names(statements(table, "postgres")[0])]
    assert [n for n, _ in lite] == [n for n, _ in pg]
    assert len(lite) == len(pg) >= 2
    for (name, a), (_, b) in zip(lite, pg, strict=True):
        assert a == b or "BOOLEAN" in (a, b), (table, name, a, b)


def test_a_unique_index_keeps_one_row_per_binding(engine: Engine) -> None:
    from sqlalchemy.exc import IntegrityError

    row = {"b": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B1", "i": "01J9Z6Q4W3X2Y1V0T9S8R7Q6B2"}
    sql = text(
        "INSERT INTO ch_address (binding_id, adapter_instance, address_kind, address, purge_after) "
        "VALUES (:b, :i, 'phone_e164', '+15555550100', '2027-01-01T00:00:00Z')"
    )
    with engine.begin() as conn:
        conn.execute(sql, row)
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(sql, row)
