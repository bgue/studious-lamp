"""Fixtures of the assign module tests: SQLite by default, Postgres under the parity run."""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from tl_adapters.db import DbTarget, create_schema
from tl_mod_assign.testing import RtWorld, provider

# pytest runs in importlib mode: test_counter imports the helpers of test_crew_assignee
sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    """The route package as the schema provider's (a copy; a test may rewrite it)."""
    with provider(tmp_path) as directory:
        yield directory


@pytest.fixture
def db(new_db: Callable[[], DbTarget], schema_dir: Path) -> DbTarget:
    """An empty ledger of the adapter under test, with every table (the modules' included)."""
    target = new_db()
    create_schema(target)
    return target


@pytest.fixture
def world(db: DbTarget) -> RtWorld:
    w = RtWorld(db)
    w.people()
    w.editions()
    return w
