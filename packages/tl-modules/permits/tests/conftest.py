"""Fixtures of the permits module tests: SQLite by default, Postgres under the parity run."""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core.schema_provider import use_provider
from tl_core.settings.service import set_setting

sys.path.insert(0, str(Path(__file__).parent))

from tl_mod_permits.handlers import common as common_handlers  # noqa: E402
from tl_mod_permits.handlers import permit as permit_handlers  # noqa: E402
from tl_testkit.permits.permit_world import World, shared_provider  # noqa: E402


@pytest.fixture
def db(new_db: Callable[[], DbTarget]) -> DbTarget:
    """An empty ledger of the adapter under test, with every table (the module's included)."""
    target = new_db()
    create_schema(target)
    return target


@pytest.fixture(autouse=True)
def kinds() -> Iterator[None]:
    """The shipped permit pack in force for every project, for the whole test (ADR-0081)."""
    with use_provider(shared_provider()):
        yield


@pytest.fixture
def world(db: DbTarget, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> World:
    """A ledger with the people and a fixed clock (``world.at``; a test moves it). The site is on
    UTC, so a moment a test writes is the wall clock; a module with ``SITE_ZONE = None`` keeps the
    setting's default."""
    w = World(db)
    w.people()
    zone = getattr(request.module, "SITE_ZONE", "UTC")
    if zone is not None:
        with open_uow(db) as uow:
            set_setting(
                uow, key="project.time_zone", layer="company", value=zone,
                actor="user:sue", source="test", reason="test",
            )  # fmt: skip
    monkeypatch.setattr(permit_handlers, "now", lambda: w.at)
    monkeypatch.setattr(common_handlers, "now", lambda: w.at)  # the S3 handlers read it here
    return w
