"""The web register counts overdue from the day of its read, the site's (P2-SITEFORMS-S14d round
2). The clock is patched and the days are far from any day the test can run on."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_adapters.backend import open_backend
from tl_adapters.db import create_schema
from tl_api.app import create_app
from tl_api.settings import ApiSettings
from tl_api.tokens import TokenStore
from tl_testkit.scaffold.scaffold_world import PASSWORD, World

OWN = "http://127.0.0.1"


@pytest.mark.parametrize(
    ("now", "overdue"),
    [
        (datetime(2090, 1, 23, 2, tzinfo=UTC), False),  # Toronto 21:00 on the due day
        (datetime(2090, 1, 23, 12, tzinfo=UTC), True),
    ],
)
def test_the_log_counts_overdue_from_the_site_day(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, htmlkit: Any, now: datetime, overdue: bool
) -> None:
    db = tmp_path / "kit.db"
    create_schema(db)
    world = World(db)
    world.people()
    world.standing_due("2090-01-22")
    factory = open_backend(db)
    tokens = tmp_path / "tokens.json"
    app = create_app(
        factory,
        settings=ApiSettings(db_path=db, tokens_path=tokens),
        tokens=TokenStore(tokens),
    )
    try:
        client = TestClient(app, base_url=OWN, follow_redirects=False)
        answer = client.post(
            "/web/sign-in",
            data={"username": "uma", "password": PASSWORD},
            headers={"Origin": OWN},
        )
        client.headers["Cookie"] = answer.headers["set-cookie"].split(";")[0]
        monkeypatch.setattr("tl_core.kit.common.utcnow", lambda: now)
        page = client.get("/web/p/P123/registers/scaffolds")
        assert page.status_code == 200, page.text
        said = htmlkit.parse(page.text).status()
    finally:
        factory.close()
    assert said.startswith("1 scaffold: 1 In Use")
    assert ("1 overdue" in said) is overdue
