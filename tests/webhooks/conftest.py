"""Fixtures for the webhook tests.

The test world and scenario helpers are ``tl_testkit.webhooks`` (``world``, ``scenario``); this
directory is put on ``sys.path`` for the sibling test helpers (pytest runs in importlib mode).
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from tl_adapters.sqlite.factory import SqliteUowFactory
from tl_adapters.sqlite.uow import create_schema
from tl_core.webhooks.testing import FakeClock, ScriptedTransport

sys.path.insert(0, str(Path(__file__).parent))

from tl_testkit.webhooks.world import World  # noqa: E402


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    path = tmp_path / "ledger.db"
    create_schema(path)
    factory = SqliteUowFactory(path)
    yield World(path, factory, FakeClock(), ScriptedTransport())
    factory.dispose()
