"""The tl-api confidentiality walk's cast and seed, and its three fixtures.

The cast and the seed live in ``tl_testkit.api.walk``; tests here import them from this module.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from tl_testkit.api import walk
from tl_testkit.api.harness import Harness
from tl_testkit.api.walk import (
    FAKE_ID,
    MAY_READ,
    PASSWORD,
    Seed,
    _person,  # pyright: ignore[reportPrivateUsage]
    hidden_markers,
    seed,
    seed_week,
)

__all__ = [
    "FAKE_ID",
    "MAY_READ",
    "PASSWORD",
    "Seed",
    "_person",
    "hidden_markers",
    "seed",
    "walk",
]


@pytest.fixture
def harness(parity_harness: Harness) -> Harness:
    """These walks run on SQLite, and on Postgres under ``--adapters postgres``."""
    return parity_harness


@pytest.fixture
def seeded(harness: Harness, tmp_path: Path) -> Seed:
    return seed(harness, tmp_path)


@pytest.fixture
def week_seeded(harness: Harness, seeded: Seed, monkeypatch: pytest.MonkeyPatch) -> Seed:
    """``seeded`` plus a weekly plan with a hidden commitment (not for tests that seed awp)."""
    seed_week(harness, seeded, monkeypatch)
    return seeded
