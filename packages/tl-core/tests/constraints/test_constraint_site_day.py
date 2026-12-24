"""A constraint's age and aging count the site's days (P2-SITEFORMS-S14e). The clock is patched.

The setting ``awp.constraint.aging_days`` is 14: an open constraint is aging on its 15th day.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_core import util
from tl_core.constraints import queries
from tl_core.settings.service import set_setting
from tl_testkit.accept import c2_checks as c2
from tl_testkit.awp.awp_world import SCOPE


class _Ledger(str):
    """``c2.build`` takes a path: it reads the ledger's name and puts files in ``parent``."""

    parent: Path


@pytest.fixture
def built(new_db: Callable[[], str | Path], tmp_path: Path) -> tuple[c2.C2, dict[str, str]]:
    ledger = _Ledger(new_db())  # a file, or a Postgres URL
    ledger.parent = tmp_path
    return c2.build(ledger)  # type: ignore[arg-type]


def zone(w: c2.C2, name: str) -> None:
    with open_uow(w.db) as uow:
        set_setting(
            uow, key="project.time_zone", layer="company", value=name,
            actor="user:sue", source="test", reason="t",
        )  # fmt: skip


@pytest.mark.parametrize(
    ("name", "now", "age", "aging"),
    [
        # 21:00 on 01-30 in Toronto, already 01-31 in UTC
        ("America/Toronto", datetime(2026, 1, 31, 2, tzinfo=UTC), 14, False),
        # 07:00 on 01-31 in Perth, still 01-30 in UTC
        ("Australia/Perth", datetime(2026, 1, 30, 23, tzinfo=UTC), 15, True),
    ],
    ids=["toronto evening", "perth morning"],
)
def test_age_and_aging_count_to_the_site_day(
    built: tuple[c2.C2, dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    now: datetime,
    age: int,
    aging: bool,
) -> None:
    w = built[0]
    made = w.raise_(c2.iwp_in_check(w), effective_at="2026-01-16")
    zone(w, name)
    monkeypatch.setattr(queries, "utcnow", lambda: now)
    one = w.read(queries.get_constraint, "user", made.stream_id)
    (listed,) = [v for v in w.read(queries.list_constraints, "user", SCOPE) if v.id == one.id]
    assert (one.age_days, one.aging) == (listed.age_days, listed.aging) == (age, aging)


def test_a_constraint_raised_in_the_evening_starts_on_the_site_day(
    built: tuple[c2.C2, dict[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no ``effective_at`` it holds things back from the day it was raised: the site's."""
    w = built[0]
    iwp = c2.iwp_in_check(w)
    raised = datetime(2027, 1, 16, 0, 30, tzinfo=UTC)  # 19:30 on 01-15 in Toronto

    class _Raised(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> _Raised:  # type: ignore[override]
            return cls.fromtimestamp(raised.timestamp(), tz)

    with monkeypatch.context() as patch:
        patch.setattr(util, "datetime", _Raised)
        made = w.raise_(iwp)
    monkeypatch.setattr(queries, "utcnow", lambda: datetime(2027, 1, 18, 12, tzinfo=UTC))
    seen = w.read(queries.get_constraint, "user", made.stream_id)
    assert (seen.raised_on, seen.age_days) == ("2027-01-15", 3)
