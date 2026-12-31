"""P2-RT2A S7a (ADR-0070 decision 7): what an agent reads of assignments and crews over REST, and
what stays closed to it: my-work, every route and assign command and every POST under ``/web``."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_core.auth import accounts, module_roles
from tl_mod_assign.module import ASSIGN_COMMANDS
from tl_mod_assign.testing import RtWorld
from tl_mod_assign.walk_world import WalkWorld
from tl_mod_route.module import ROUTE_COMMANDS
from tl_testkit.api.harness import Harness

BASE = "/projects/P123"


@dataclass
class Api:
    client: TestClient
    tokens: dict[str, str]
    app: Any

    def get(self, url: str) -> Any:
        return self.client.get(url, headers=self.bearer())

    def bearer(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.tokens['bot']}"}


@pytest.fixture
def world(db: Any, monkeypatch: pytest.MonkeyPatch) -> WalkWorld:
    w = WalkWorld(db)
    w.people()
    w.editions()
    w.build()
    w.classify(monkeypatch)
    w.run(
        "con",
        "FormCrew",
        {"name": "Concrete A", "members": "user:rob, user:ria", "foreman": "user:rob"},
    )
    return w


@pytest.fixture
def api(world: RtWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Api]:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    root = tmp_path / "http"
    root.mkdir()
    harness = Harness.build(root, target=world.db)
    tokens: dict[str, str] = {}
    with harness.backend(False) as uow:
        made = accounts.create_account(
            uow, username="bot", display_name="bot", kind="agent", roles=["user"], password=None,
            by="svc:test",
        )  # fmt: skip
        _, tokens["bot"] = accounts.issue_agent_token(
            uow,
            account_id=made.account_id,
            label="t",
            expires_at=datetime.now(UTC) + timedelta(days=1),
            by="svc:test",
        )
    client = harness.client_for(None)
    try:
        yield Api(client, tokens, client.app)
    finally:
        harness.close()


def test_an_agent_reads_the_assignments_at_the_lowest_class(api: Api, world: WalkWorld) -> None:
    shown, hidden = world.key(world.open_assignment), world.key(world.secret_assignment)
    page = api.get(f"{BASE}/assignments")
    assert page.status_code == 200, page.text
    assert page.json()["total"] == 1 and [r["key"] for r in page.json()["rows"]] == [shown]
    detail = api.get(f"{BASE}/assignments/{shown}")
    assert detail.status_code == 200 and detail.json()["row"]["key"] == shown
    secret, never = (api.get(f"{BASE}/assignments/{k}") for k in (hidden, "P123-ASN-9999"))
    assert secret.status_code == never.status_code == 404
    assert secret.json() == never.json()


def test_an_agent_reads_the_crew_register_with_its_members(api: Api) -> None:
    page = api.get(f"{BASE}/registers/crews")
    assert page.status_code == 200, page.text
    key = page.json()["rows"][0]["key"]
    detail = api.get(f"{BASE}/registers/crews/records/{key}")
    assert detail.status_code == 200, detail.text
    children = detail.json()["children"]
    assert sorted(m["account"] for m in children["members"]) == ["user:ria", "user:rob"]
    assert [f["account"] for f in children["foremen"]] == ["user:rob"]
    assert "crews" in [s["slug"] for s in api.get(f"{BASE}/registers").json()]


@pytest.mark.parametrize(
    "url", ["/assignments", "/assignments/{key}", "/registers/crews"], ids=["list", "one", "crews"]
)
def test_an_agent_without_the_view_word_is_refused(
    api: Api, world: WalkWorld, monkeypatch: pytest.MonkeyPatch, url: str
) -> None:
    """No agent account lacks the word today (every agent role holds ``read``): the roles are
    taken away here, so this holds only while the route still asks."""
    nothing = module_roles.EffectiveRoles(frozenset(), frozenset(), "none")
    monkeypatch.setattr(module_roles, "effective_roles", lambda *_a, **_k: nothing)
    refused = api.get(BASE + url.format(key=world.key(world.open_assignment)))
    assert refused.status_code == 403 and "access word" in refused.text, refused.text


def test_my_work_stays_closed_to_an_agent(api: Api) -> None:
    refused = api.get(f"{BASE}/my-work")
    assert refused.status_code == 403
    assert "assign.my_work.read is not open to agents" in refused.text


def test_an_agent_runs_no_route_assign_or_crew_command(api: Api) -> None:
    names = [c.model.__name__ for c in ROUTE_COMMANDS]
    names += [getattr(c, "name", None) or c.model.__name__ for c in ASSIGN_COMMANDS]
    assert {"FormCrew", "ConfirmStep", "OfferAssignment"} <= set(names)
    for name in names:
        refused = api.client.post(f"/commands/{name}", headers=api.bearer(), json={})
        assert refused.status_code == 403, (name, refused.text)
        assert refused.json()["error"] == "agent_must_propose", name


def _posts(routes: Any) -> Iterator[str]:
    for route in routes:
        inner = getattr(route, "original_router", None)
        if inner is not None:
            prefix = getattr(getattr(route, "include_context", None), "prefix", "")
            yield from (prefix + p for p in _posts(inner.routes))
        elif "POST" in (getattr(route, "methods", None) or ()):
            yield route.path


def test_an_agent_is_refused_on_every_web_post(api: Api) -> None:
    paths = [p for p in _posts(api.app.routes) if p.startswith("/web/")]
    # the step, confirm, refuse and void routes guard on ``route.view``, which agents now hold;
    # crews are written through the create and action routes of every register
    for part in (
        "/travelers/{key}/steps/{step_key}/confirm",
        "/travelers/{key}/steps/{step_key}/refuse",
        "/travelers/{key}/void",
        "/travelers/{key}/offer",
        "/assignments/{key}/cancel",
        "/new/{command}",
    ):
        assert any(part in p for p in paths), (part, paths)
    for path in set(paths) - {"/web/sign-in"}:  # the form that takes no token
        url = re.sub(r"\{[^}]*\}", "P123", path)
        refused = api.client.post(url, headers=api.bearer(), data={})
        assert refused.status_code == 401, (path, refused.status_code, refused.text[:200])
        assert "agents have no web session" in refused.text, path
