"""The web's record-step route (P2-RT1 T1b): ``POST /web/p/{project}/travelers/{key}/steps/
{step_key}/record``.

The world is the S4 walk world (``tl_mod_assign.walk_world.WalkWorld``), copied from the route
tests of T0a rather than imported from them. A reader is signed in with the sign-in form's
session token (``sessions.sign_in``) and sends it as the ``tl_session`` cookie; the CSRF token is
the ``csrf-token`` meta of a page that same cookie fetched. SQLite only.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_adapters.db import DbTarget, create_schema
from tl_core.auth import accounts, sessions
from tl_mod_assign.testing import PASSWORD, provider, write_package
from tl_mod_assign.walk_world import (
    MISSING_KEY,
    SECRET_WORD,
    WalkWorld,
    answer_of_response,
    assert_hidden_equals_missing,
)
from tl_mod_route.errors import (
    MSG_ASSIGNMENT_MISMATCH,
    MSG_EVIDENCE,
    MSG_INSPECTION_STEP,
    MSG_NOT_READY,
)
from tl_testkit.api.harness import Harness
from tl_web import csrf

OWN = "http://127.0.0.1"  # the test origin (conftest.OWN)
PROJECT = "P123"
PAGE = f"/web/p/{PROJECT}/models"
STEP_PATH = "/web/p/{project}/travelers/{key}/steps/{step_key}/record"
CREATED = "Step recorded"
BAD_QUANTITY = "the quantity must be a number such as 12.5"
CSRF_REFUSED = "csrf_refused"
META = re.compile(r'<meta name="csrf-token" content="([^"]+)"')


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


@pytest.fixture
def db(new_db: Callable[[], DbTarget], schema_dir: Path) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


@pytest.fixture
def world(db: DbTarget, monkeypatch: pytest.MonkeyPatch) -> WalkWorld:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    w = WalkWorld(db)
    w.people()
    w.editions()
    w.build()
    w.classify(monkeypatch)
    return w


class Site:
    """The app over the walk ledger, with one signed-in session (and the agent token) per reader."""

    def __init__(self, w: WalkWorld, harness: Harness, tokens: dict[str, str]) -> None:
        self.w = w
        self.harness = harness
        self.tokens = tokens
        self.client = TestClient(harness.app, base_url=OWN, follow_redirects=False)

    def csrf_of(self, token: str) -> str:
        """The CSRF token of the session ``token``: the meta of a page it fetches."""
        page = self.client.get(PAGE, headers={"Cookie": f"tl_session={token}"})
        found = META.search(page.text)
        assert found is not None, page.status_code
        return found.group(1)

    def post(
        self,
        who: str,
        key: str,
        step: str,
        *,
        fields: dict[str, str] | None = None,
        token: str | None = None,
    ) -> Any:
        """A record-step post as ``who`` (a reader name) for traveler ``key``."""
        session = self.tokens[who] if token is None else token
        body = {"csrf": self.csrf_of(session), **(fields or {})}
        return self.client.post(
            STEP_PATH.format(project=PROJECT, key=key, step_key=step),
            data=body,
            headers={"Origin": OWN, "Cookie": f"tl_session={session}"},
        )

    def facts(self) -> list[dict[str, Any]]:
        rows = self.w.rows("SELECT payload FROM events WHERE event_type = :t", t="Step.Recorded")
        return [
            json.loads(r["payload"]) if isinstance(r["payload"], str) else r["payload"]
            for r in rows
        ]

    def ledger(self) -> int:
        return int(self.w.scalar("SELECT COUNT(*) FROM events") or 0)


@pytest.fixture
def site(world: WalkWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Site]:
    root = tmp_path / "http"
    root.mkdir()
    harness = Harness.build(root, target=world.db)
    with harness.backend(False) as uow:
        bot = accounts.create_account(
            uow, username="bot", display_name="Bot", kind="agent", roles=["user"], password=None,
            by="svc:test",
        )  # fmt: skip
        _, agent_token = accounts.issue_agent_token(
            uow,
            account_id=bot.account_id,
            label="walk",
            expires_at=datetime.now(UTC) + timedelta(days=1),
            by="svc:test",
        )
    tokens = {
        name: sessions.sign_in(harness.backend, username=name, password=PASSWORD)[1]
        for name in ("rob", "dora", "ada")
    }
    tokens["bot"] = agent_token
    try:
        yield Site(world, harness, tokens)
    finally:
        harness.close()


# --- the person who records is the one who is signed in ----------------------------------------


def test_rob_records_formwork_and_the_ledger_names_rob(site: Site) -> None:
    key = site.w.key(site.w.open_traveler)
    before = site.ledger()
    sent = site.post(
        "rob",
        key,
        "formwork",
        fields={"recorded_by": "user:dora", "confirmed_by": "user:dora", "actor": "user:dora"},
    )
    assert sent.status_code == 200 and CREATED in sent.text
    assert sent.headers.get("HX-Refresh") == "true"
    assert "! " not in sent.text
    facts = site.facts()
    assert len(facts) == 1 and facts[0]["recorded_by"] == "user:rob"
    assert site.ledger() > before


# --- CSRF: a missing, a wrong or a foreign token writes nothing ----------------------------------


def test_a_missing_a_wrong_and_a_foreign_token_are_refused_and_write_nothing(site: Site) -> None:
    key = site.w.key(site.w.open_traveler)
    before = site.ledger()
    path = STEP_PATH.format(project=PROJECT, key=key, step_key="formwork")
    headers = {"Origin": OWN, "Cookie": f"tl_session={site.tokens['rob']}"}
    missing = site.client.post(path, data={}, headers=headers)
    wrong = site.client.post(path, data={"csrf": "nope"}, headers=headers)
    foreign = site.client.post(
        path, data={"csrf": site.csrf_of(site.tokens["ada"])}, headers=headers
    )
    for sent in (missing, wrong, foreign):
        assert sent.status_code == 403 and CSRF_REFUSED in sent.text
    assert site.ledger() == before


# --- refusals reach the page as the status line; a hidden or unknown step is the 404 ------------


def test_a_step_that_is_not_ready_is_refused_and_writes_nothing(site: Site) -> None:
    key = site.w.key(site.w.open_traveler)
    before = site.ledger()
    sent = site.post("rob", key, "pour")
    assert sent.status_code == 409  # the table's answer for a state refusal, as a status line
    assert sent.text.count(f"! {MSG_NOT_READY}") == 1
    assert site.ledger() == before


def test_a_gate_step_is_refused_with_its_text(site: Site) -> None:
    key = site.w.key(site.w.open_traveler)
    before = site.ledger()
    sent = site.post("rob", key, "client-hold")
    assert f"! {MSG_INSPECTION_STEP}" in sent.text
    assert site.ledger() == before


def test_an_unknown_step_or_project_is_the_404_page(site: Site) -> None:
    key = site.w.key(site.w.open_traveler)
    before = site.ledger()
    unknown_step = site.post("rob", key, "no-such-step")
    unknown_project = site.client.post(
        STEP_PATH.format(project="P999", key=key, step_key="formwork"),
        data={"csrf": site.csrf_of(site.tokens["rob"])},
        headers={"Origin": OWN, "Cookie": f"tl_session={site.tokens['rob']}"},
    )
    assert unknown_step.status_code == 404 and unknown_project.status_code == 404
    assert site.ledger() == before


# --- quantity and evidence -----------------------------------------------------------------------


def test_a_quantity_that_is_not_a_number_is_answered_without_the_value(site: Site) -> None:
    key = site.w.key(site.w.open_traveler)
    before = site.ledger()
    sent = site.post("rob", key, "formwork", fields={"quantity": "12,5"})
    assert sent.status_code == 422
    assert f"! {BAD_QUANTITY}" in sent.text
    assert "12,5" not in sent.text
    assert site.ledger() == before


def test_a_pour_with_a_quantity_is_refused_for_evidence_on_the_web(
    site: Site, schema_dir: Path
) -> None:
    w = site.w
    write_package(schema_dir, {"form": "pour-record", "version": 1, "min_photos": 0})
    traveler = w.open_traveler_on_new_item()  # made under the package the pour now needs
    key = w.key(traveler)
    w.verify_gate(traveler)  # the pre-pour hold is verified: pour is ready
    before = site.ledger()
    sent = site.post("rob", key, "pour", fields={"quantity": "12.5"})
    assert f"! {MSG_EVIDENCE}" in sent.text
    assert site.ledger() == before


# --- the assignment checkbox ---------------------------------------------------------------------


def test_an_offered_assignment_is_refused_until_it_is_accepted(site: Site) -> None:
    w = site.w
    key = w.key(w.open_traveler)
    assignment_key = w.key(w.open_assignment)
    before = site.ledger()
    offered = site.post("rob", key, "formwork", fields={"assignment": assignment_key})
    assert f"! {MSG_ASSIGNMENT_MISMATCH}" in offered.text
    assert site.ledger() == before

    w.call("rob", "AcceptAssignment", assignment_id=w.open_assignment)
    accepted = site.post("rob", key, "formwork", fields={"assignment": assignment_key})
    assert CREATED in accepted.text
    fact = site.facts()[-1]
    assert fact["assignment_id"] == w.open_assignment


def test_a_person_who_is_not_the_assignee_cannot_tick_someone_elses_assignment(site: Site) -> None:
    w = site.w
    key = w.key(w.open_traveler)
    assignment_key = w.key(w.open_assignment)
    w.call("rob", "AcceptAssignment", assignment_id=w.open_assignment)
    before = site.ledger()
    sent = site.post("dora", key, "formwork", fields={"assignment": assignment_key})
    assert f"! {MSG_ASSIGNMENT_MISMATCH}" in sent.text
    assert site.ledger() == before


# --- the walk (D29): a hidden traveler answers as one that never existed -------------------------


def test_a_hidden_traveler_answers_like_a_missing_one_for_rob(site: Site) -> None:
    w = site.w
    hidden_key = w.key(w.secret_traveler)
    before = site.ledger()
    hidden = answer_of_response(site.post("rob", hidden_key, "formwork"))
    missing = answer_of_response(site.post("rob", MISSING_KEY, "formwork"))
    assert_hidden_equals_missing(hidden, missing, swap={hidden_key: MISSING_KEY})
    assert hidden.status == 404
    for answer in (hidden, missing):
        assert SECRET_WORD not in answer.body and hidden_key not in answer.body
    assert site.ledger() == before


@pytest.mark.parametrize("reader", ["dora", "ada"])
def test_a_reader_of_the_restricted_line_records_on_it(site: Site, reader: str) -> None:
    w = site.w
    key = w.key(w.secret_traveler)
    recorded = len(site.facts())
    sent = site.post(reader, key, "formwork")
    assert sent.status_code == 200 and CREATED in sent.text
    assert len(site.facts()) == recorded + 1


def test_an_agent_token_behind_the_cookie_is_the_existing_401(site: Site) -> None:
    w = site.w
    key = w.key(w.open_traveler)
    before = site.ledger()
    token = site.tokens["bot"]
    path = STEP_PATH.format(project=PROJECT, key=key, step_key="formwork")
    sent = site.client.post(
        path,
        data={"csrf": csrf.csrf_token(token, csrf.load_secret(os.environ))},
        headers={"Origin": OWN, "Cookie": f"tl_session={token}"},
    )
    assert sent.status_code == 401
    assert site.ledger() == before
