"""P2-RT2A S7a (ADR-0070 decision 7): what an agent reads of travelers over REST; the preview and
the due list, which compare a traveler with an adopted route, stay closed to it."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from tl_core import confidentiality as cf
from tl_core.auth import accounts, module_roles
from tl_mod_assign.walk_world import WalkWorld
from tl_testkit.api.harness import Harness

BASE = "/projects/P123"


@pytest.fixture
def world(db: Any, monkeypatch: pytest.MonkeyPatch) -> WalkWorld:
    w = WalkWorld(db)
    w.people()
    w.editions()
    w.build()
    w.classify(monkeypatch)
    return w


@pytest.fixture
def get(world: WalkWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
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

    def ask(url: str) -> Any:
        return client.get(BASE + url, headers={"Authorization": f"Bearer {tokens['bot']}"})

    try:
        yield ask
    finally:
        harness.close()


def test_an_agent_reads_the_travelers_at_the_lowest_class(get: Any, world: WalkWorld) -> None:
    shown, hidden = world.key(world.open_traveler), world.key(world.secret_traveler)
    page = get("/travelers")
    assert page.status_code == 200, page.text
    assert page.json()["total"] == 1 and [r["key"] for r in page.json()["rows"]] == [shown]
    assert get(f"/travelers/{shown}").json()["row"]["key"] == shown
    secret, never = get(f"/travelers/{hidden}"), get("/travelers/P123-TRV-9999")
    assert secret.status_code == never.status_code == 404
    assert secret.json() == never.json()


def test_the_key_of_a_hidden_assignment_is_not_on_a_step(
    get: Any, world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    traveler, assignment = world.key(world.open_traveler), world.key(world.open_assignment)
    world.call("rob", "AcceptAssignment", assignment_id=world.open_assignment)
    world.step("rob", world.open_traveler, "formwork", assignment_id=world.open_assignment)
    assert assignment in get(f"/travelers/{traveler}").text
    # an assignment takes its traveler's class, so none is hidden under a traveler that shows:
    # the step statement's own filter on the assignment is made to hide this one
    real = cf.not_hidden_each

    def hide(column: str, viewer: cf.Viewer) -> tuple[str, dict[str, Any]]:
        visible, extra = real(column, viewer)
        if column != "ar.id" or viewer.level > 0:
            return visible, extra
        return f"({visible}) AND ar.id <> :hide", {**extra, "hide": world.open_assignment}

    monkeypatch.setattr(cf, "not_hidden_each", hide)
    found = get(f"/travelers/{traveler}")
    assert found.status_code == 200 and assignment not in found.text


@pytest.mark.parametrize("url", ["/travelers", "/travelers/{key}"], ids=["list", "one"])
def test_an_agent_without_the_view_word_is_refused(
    get: Any, world: WalkWorld, monkeypatch: pytest.MonkeyPatch, url: str
) -> None:
    """No agent account lacks the word today (every agent role holds ``read``): the roles are
    taken away here, so this holds only while the route still asks."""
    nothing = module_roles.EffectiveRoles(frozenset(), frozenset(), "none")
    monkeypatch.setattr(module_roles, "effective_roles", lambda *_a, **_k: nothing)
    refused = get(url.format(key=world.key(world.open_traveler)))
    assert refused.status_code == 403 and "access word" in refused.text, refused.text


@pytest.mark.parametrize(
    "url", ["/travelers/{key}/reconfiguration", "/reconfiguration-due"], ids=["preview", "due"]
)
def test_the_preview_and_the_due_list_stay_closed_to_an_agent(
    get: Any, world: WalkWorld, url: str
) -> None:
    refused = get(url.format(key=world.key(world.open_traveler)))
    assert refused.status_code == 403
    assert "route.reconfiguration.read is not open to agents" in refused.text


def test_a_null_character_is_no_key(get: Any, world: WalkWorld) -> None:
    for url in ("/travelers/a%00", "/assignments/a%00"):
        assert get(url).status_code == 422, url
    for url in ("/travelers?subject_key=%00", "/assignments?assignee=%00"):
        assert get(url).json() == {"rows": [], "total": 0}, url
