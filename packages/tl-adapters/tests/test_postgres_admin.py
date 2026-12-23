"""Housekeeping for throw-away test databases (P0-I5)."""

from __future__ import annotations

import os
import time

import pytest
from sqlalchemy import text
from tl_adapters.postgres import admin
from tl_adapters.postgres.engine import make_engine

pytestmark = pytest.mark.requires_postgres


def exists(server: str, name: str) -> bool:
    engine = make_engine(server)
    try:
        with engine.connect() as conn:
            return bool(
                conn.execute(
                    text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name}
                ).first()
            )
    finally:
        engine.dispose()


def test_names_record_their_age_and_are_unique() -> None:
    first, second = admin.test_database_name(), admin.test_database_name("icu")
    assert first != second
    assert first.startswith("tl_pytest_") and second.startswith("tl_pytest_icu_")
    assert f"_{os.getpid()}_" in first


def test_the_sweep_drops_only_old_idle_test_databases(
    pg_base_url: str | None, pg_server_url: str
) -> None:
    server = pg_server_url
    if pg_base_url is None:
        pytest.skip("Postgres is not reachable at TL_PG_URL")
    stamp = f"{int(time.time()) - 10 * 3600:08x}"
    dead_pid = 4_194_000  # above any pid this host hands out (kernel.pid_max is 4194304)
    old = f"tl_pytest_{stamp}_{dead_pid}_abcdef"
    busy = f"tl_pytest_{stamp}_{dead_pid}_abcde0"
    alive = f"tl_pytest_{stamp}_{os.getpid()}_abcde1"
    fresh = admin.test_database_name()
    stranger = "tl_pytest_not_made_by_us"
    for name in (old, busy, alive, fresh, stranger):
        admin.create_database(server, name)
    holder = make_engine(admin.database_url(server, busy)).connect()
    try:
        dropped = admin.sweep_stale_databases(server)
        assert old in dropped and busy not in dropped
        assert not exists(server, old)
        assert exists(server, busy) and exists(server, fresh) and exists(server, stranger)
        assert exists(server, alive)  # its creating process (this one) is still running
    finally:
        holder.close()
        for name in (old, busy, alive, fresh, stranger):
            admin.drop_database(server, name)
