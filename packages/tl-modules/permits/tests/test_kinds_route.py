"""``GET /permits/kinds``: the kinds in force for a project (P2-SITEFORMS S2).

Reference data, no project text: the word ``permits.view`` is the gate and an agent token may read
it. The ledger is the permits world's; the app is the API harness over it.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from tl_core.auth import accounts, module_roles, sessions
from tl_core.auth.errors import ForbiddenError
from tl_core.schema_provider import use_provider
from tl_mod_permits import routes as permit_routes
from tl_mod_permits import views as permit_views
from tl_testkit.api.harness import Harness
from tl_testkit.permits.permit_world import (
    ACME,
    PASSWORD,
    FixedRegistry,
    World,
    kinds_provider,
    variant,
)

PATH = "/permits/kinds"
SIX = ["confined_space", "excavation", "general", "hot_work", "loto", "work_at_height"]


class Rig:
    def __init__(self, harness: Harness, tokens: dict[str, str]) -> None:
        self.h = harness
        self.tokens = tokens

    def get(self, who: str | None, project: str = "P123") -> Any:
        client = self.h.client_for(None)
        if who is not None:
            client.headers.update({"Authorization": f"Bearer {self.tokens[who]}"})
        return client.get(PATH, params={"project": project})


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Rig]:
    """The shipped pack in force everywhere; the Acme pack (a ledger package) pinned by P200."""
    provider = kinds_provider()
    with use_provider(provider):
        harness = Harness.build(tmp_path)  # the app attaches the ledger registry: attach ours after
        provider.attach_registry(
            FixedRegistry(
                [variant(ACME, version="1.1.0")], {"project:P200": {"co.acme.permits": "1.1.0"}}
            )
        )
        try:
            World(harness.target or harness.db).people()
            with harness.backend(False) as uow:
                bot = accounts.create_account(
                    uow,
                    username="bot",
                    display_name="Bot",
                    kind="agent",
                    roles=["user"],
                    password=None,
                    by="svc:test",
                )
                _, token = accounts.issue_agent_token(
                    uow,
                    account_id=bot.account_id,
                    label="kinds",
                    expires_at=datetime.now(UTC) + timedelta(days=1),
                    by="svc:test",
                )
            tokens = {
                name: sessions.sign_in(harness.backend, username=name, password=PASSWORD)[1]
                for name in ("uma", "vera")
            }
            yield Rig(harness, {**tokens, "bot": token})
        finally:
            harness.close()


def test_a_project_lists_the_six_shipped_kinds_sorted_by_code(rig: Rig) -> None:
    response = rig.get("uma")
    assert response.status_code == 200, response.text
    rows = response.json()
    assert [r["code"] for r in rows] == SIX
    assert "isolation" not in [r["code"] for r in rows]
    loto = next(r for r in rows if r["code"] == "loto")
    assert loto == {
        "code": "loto",
        "label": "Lockout and tagout",
        "package": "co.throughline.permits",
        "version": "1.0.0",
        "gas_test": "none",
        "isolation": "verified_before_issue",
        "validity": "days:7",
        "forms": {
            "request": "ptw-loto-request",
            "issue": "ptw-loto-checks",
            "sign_on": "ptw-sign-on",
            "hand_back": "ptw-hand-back",
        },
    }
    hot = next(r for r in rows if r["code"] == "hot_work")
    assert (hot["gas_test"], hot["isolation"], hot["validity"]) == ("before_issue", "none", "shift")


def test_a_package_a_project_pins_adds_its_kind_and_another_project_does_not_see_it(
    rig: Rig,
) -> None:
    pinned = rig.get("uma", "P200").json()
    assert [r["code"] for r in pinned] == sorted([*SIX, "roof_access"])
    roof = next(r for r in pinned if r["code"] == "roof_access")
    assert roof["forms"] == {
        "request": "ptw-roof-access-request",
        "issue": "ptw-roof-access-checks",
        "sign_on": None,
        "hand_back": None,
    }
    assert "roof_access" not in [r["code"] for r in rig.get("uma").json()]  # the mutant lists it


def test_an_agent_token_may_read_the_kinds(rig: Rig) -> None:
    response = rig.get("bot")
    assert response.status_code == 200
    assert [r["code"] for r in response.json()] == SIX


def test_no_token_is_401(rig: Rig) -> None:
    assert rig.get(None).status_code == 401


def test_a_reader_without_the_view_word_is_refused_before_any_read(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every account holds ``permits.view`` through its role, so one reader is refused at the one
    ``require_word`` call (the pattern of ``test_api_permits``); no view runs."""
    real = module_roles.require_word
    looked: list[str] = []

    def refuse_vera(conn: Any, holder: Any, **kwargs: Any) -> None:
        if holder.actor != "user:vera":
            return real(conn, holder, **kwargs)
        raise ForbiddenError(f"{kwargs['what']} needs the {kwargs['word']} access word")

    def spy(scope: str) -> Any:
        looked.append(scope)
        raise AssertionError("the kinds were read without the view word")

    monkeypatch.setattr(permit_routes, "require_word", refuse_vera)
    monkeypatch.setattr(permit_views, "permit_kinds", spy)
    response = rig.get("vera")
    assert response.status_code == 403 and response.json()["error"] == "forbidden"
    assert "permits.view" in response.text and looked == []
    monkeypatch.undo()
    assert rig.get("vera").status_code == 200  # the same reader, with the real check
