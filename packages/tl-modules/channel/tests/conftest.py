"""Fixtures of the channel module tests.

The root conftest gives ``new_engine``, ``new_db`` and ``dialect`` (SQLite; Postgres under parity).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from sqlalchemy import Engine, text
from tl_core.projection.record import RecordProjector
from tl_mod_channel.projectors import BindingProjector


@pytest.fixture
def engine(new_engine: Callable[[], Engine], dialect: str) -> Iterator[Engine]:
    """An empty database with the envelope table and every table of the channel module."""
    eng = new_engine()
    with eng.begin() as conn:
        for stmt in RecordProjector().ddl(dialect) + BindingProjector().ddl(dialect):
            conn.execute(text(stmt))
    yield eng
