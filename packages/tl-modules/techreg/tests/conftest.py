"""Fixtures of the register module tests: SQLite by default, Postgres under the parity run."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from tl_adapters.db import DbTarget, create_schema
from tl_mod_techreg.testing import RULES, ItemWorld, provider, use_rules


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    """The fixture schemas plus the test package that binds ``weld`` to the item."""
    with provider(tmp_path) as directory:
        yield directory


@pytest.fixture
def db(new_db: Callable[[], DbTarget], schema_dir: Path) -> DbTarget:
    """An empty ledger of the adapter under test, with every table (the modules' included)."""
    target = new_db()
    create_schema(target)
    return target


@pytest.fixture
def world(db: DbTarget) -> Iterator[ItemWorld]:
    w = ItemWorld(db)
    w.people()
    with use_rules(RULES):
        yield w
