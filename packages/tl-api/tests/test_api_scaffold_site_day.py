"""The scaffold routes and the scaffold register count due and overdue from the site's day
(P2-SITEFORMS-S14d round 2; default zone Toronto). The clock is patched and the days are far from
any day the test can run on, so the machine's day gives another answer."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from tl_core.auth import sessions
from tl_testkit.api.harness import Harness
from tl_testkit.scaffold.scaffold_world import PASSWORD, World

BASE = "/projects/P123"
DUE = "2090-01-22"
#: (the instant, the site's day, in the due list, overdue)
INSTANTS = [
    (datetime(2090, 1, 23, 2, tzinfo=UTC), "2090-01-22", True, False),  # 21:00 on the due day
    (datetime(2090, 1, 23, 12, tzinfo=UTC), "2090-01-23", True, True),
    (datetime(2090, 1, 22, 2, tzinfo=UTC), "2090-01-21", False, False),
]


@pytest.fixture
def h(tmp_path: Path) -> Iterator[Harness]:
    built = Harness.build(tmp_path)
    try:
        yield built
    finally:
        built.close()


@pytest.mark.parametrize(("now", "day", "due", "overdue"), INSTANTS)
def test_the_lists_count_from_the_site_day(
    h: Harness, monkeypatch: pytest.MonkeyPatch, now: datetime, day: str, due: bool, overdue: bool
) -> None:
    world = World(h.db)
    world.people()
    world.standing_due(DUE)
    token = sessions.sign_in(h.backend, username="uma", password=PASSWORD)[1]
    client = h.client_for(None)
    client.headers.update({"Authorization": f"Bearer {token}"})
    monkeypatch.setattr("tl_core.kit.common.utcnow", lambda: now)

    def get(path: str, **params: Any) -> Any:
        response = client.get(f"{BASE}/{path}", params=params)
        assert response.status_code == 200, (path, response.text)
        return response

    assert get("scaffolds", overdue=True).json()["total"] == int(overdue)
    assert len(get("scaffold-due").json()) == int(due)
    exported = get("scaffold-export", overdue=True).text.splitlines()
    assert len(exported) == 1 + int(overdue)
    page = get("registers/scaffolds", filter="overdue:true").json()
    assert page["total"] == int(overdue)
    assert page["as_of"] == day
    assert get("registers/scaffolds", list="due").json()["total"] == int(due)
    csv = get("registers/scaffolds/export", filter="overdue:true").text.splitlines()
    assert len(csv) == 1 + int(overdue)
