"""Fixtures for the contract tests: the webhook test world from tests/webhooks.

The shared helper module is ``tl_testkit.webhooks.world``.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from tl_adapters.sqlite.factory import SqliteUowFactory
from tl_adapters.sqlite.uow import create_schema
from tl_core.webhooks.testing import FakeClock, ScriptedTransport
from tl_testkit.webhooks.world import World  # noqa: E402


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    path = tmp_path / "ledger.db"
    create_schema(path)
    factory = SqliteUowFactory(path)
    yield World(path, factory, FakeClock(), ScriptedTransport())
    factory.dispose()
