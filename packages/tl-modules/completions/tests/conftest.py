"""Fixtures of the completions module tests: SQLite by default, Postgres under the parity run."""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from tl_adapters.db import DbTarget, create_schema

sys.path.insert(0, str(Path(__file__).parent))

from completions_world import CompletionsWorld, ledger_registry  # noqa: E402


@pytest.fixture
def bare(new_db: Callable[[], DbTarget]) -> Iterator[CompletionsWorld]:
    """The people, and no completions package published."""
    target = new_db()
    create_schema(target)
    world = CompletionsWorld(target)
    world.people()
    with ledger_registry(world):
        yield world


@pytest.fixture
def world(bare: CompletionsWorld) -> CompletionsWorld:
    """The package published and adopted for the project."""
    bare.publish()
    return bare
