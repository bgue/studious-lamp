"""Fixtures for the webhook parity tests: the webhook test world on SQLite or Postgres.

The shared helper modules are ``tl_testkit.webhooks``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from tl_adapters.db import DbTarget, create_schema, make_uow_factory
from tl_core.webhooks.testing import FakeClock, ScriptedTransport
from tl_testkit.webhooks.world import World  # noqa: E402


@pytest.fixture
def pworld(new_db: Callable[[], DbTarget]) -> Iterator[World]:
    """A webhook world on the adapter under test (``--adapters sqlite,postgres``)."""
    target = new_db()
    create_schema(target)
    factory = make_uow_factory(target)
    yield World(target, factory, FakeClock(), ScriptedTransport())
    factory.dispose()
