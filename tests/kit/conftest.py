"""Fixtures of the module-kit tests: the scaffold world, SQLite or Postgres under the parity run."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from tl_adapters.db import DbTarget, create_schema
from tl_testkit.scaffold.scaffold_world import World


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    """An empty ledger of the adapter under test, with every table (the modules' included)."""
    target = new_db()
    create_schema(target)
    return target


@pytest.fixture
def world(db: DbTarget) -> World:
    """A ledger with the people: commands run through the hand-written scaffold module."""
    made = World(db)
    made.people()
    return made
