"""The five GET read routes of travelers and assignments (P2-RT1 T0a; ADR-0016, ADR-0040 d27).

The world is ``tl_mod_assign.walk_world.WalkWorld`` (the S4 harness): an open scope item and a
restricted one, a traveler and an assignment on each. The routes are called over HTTP as the
people of the walk (``user`` rob, ``controller`` dora, ``admin`` ada) and as the agent token
``bot``, which every route but ``my-work`` admits (P2-RT2A S7a). A
hidden record answers as one that never existed; no response a reader outside ``MAY_READ_SECRET``
is given holds a word of the restricted line. SQLite only.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema
from tl_core.auth import accounts, sessions
from tl_mod_assign import views as assign_views
from tl_mod_assign.testing import PASSWORD, provider
from tl_mod_assign.walk_world import (
    MAY_READ_SECRET,
    MISSING_KEY,
    SECRET_WORD,
    Answer,
    WalkWorld,
    answer_of_response,
    assert_hidden_equals_missing,
)
from tl_mod_route import views as route_views
from tl_testkit.api.harness import Harness

HTTP_READERS = {"user": "rob", "controller": "dora", "admin": "ada", "agent": "bot"}
PROJECT = "P123"
TRAVELERS = f"/projects/{PROJECT}/travelers"
ASSIGNMENTS = f"/projects/{PROJECT}/assignments"
MY_WORK = f"/projects/{PROJECT}/my-work"
#: The five routes, as their paths with the key of a traveler or an assignment where one is named.
FIVE = (
    TRAVELERS,
    f"{TRAVELERS}/{{traveler}}",
    ASSIGNMENTS,
    f"{ASSIGNMENTS}/{{assignment}}",
    f"{MY_WORK}?today=2026-12-02",
)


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
    w = WalkWorld(db)
    w.people()
    w.editions()
    w.build()
    w.classify(monkeypatch)
    return w


@pytest.fixture
def web(world: WalkWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Web]:
    """The API over the same ledger, one session (or agent token) for each HTTP reader."""
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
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
        reader: sessions.sign_in(harness.backend, username=name, password=PASSWORD)[1]
        for reader, name in HTTP_READERS.items()
        if reader != "agent"
    }
    tokens["agent"] = agent_token
    try:
        yield Web(harness, tokens)
    finally:
        harness.close()


class Web:
    def __init__(self, harness: Harness, tokens: dict[str, str]) -> None:
        self.harness = harness
        self.tokens = tokens
        self.client = harness.client_for(None)

    def get(self, reader: str, url: str, **params: Any) -> Answer:
        response = self.client.get(
            url, params=params, headers={"Authorization": f"Bearer {self.tokens[reader]}"}
        )
        assert response.status_code < 500, (reader, url, response.text[:300])
        return answer_of_response(response)

    def anonymous(self, url: str) -> Answer:
        response = self.client.get(url)
        assert response.status_code < 500, (url, response.text[:300])
        return answer_of_response(response)


def moved(key: str) -> str:
    """A key of the same kind that was never made."""
    return f"{key[:-4]}9999"


def hidden_things(w: WalkWorld) -> dict[str, str]:
    """Every word of the restricted line that no reader of the open one may be given: ids, keys
    and the word of the restricted item, with the ids of the inspection planned for its gate."""
    gates = w.traveler_gates(w.secret_traveler)
    return {
        "item id": w.secret_item,
        "item key": w.key(w.secret_item),
        "traveler id": w.secret_traveler,
        "traveler key": w.key(w.secret_traveler),
        "assignment id": w.secret_assignment,
        "assignment key": w.key(w.secret_assignment),
        "inspection id": gates["client-hold"],
        "inspection key": w.key(gates["client-hold"]),
        "word": SECRET_WORD,
    }


# --- the open line as the people who read it --------------------------------------------------


@pytest.mark.parametrize("reader", ["user", "controller"])
def test_the_lists_hold_the_visible_rows_in_key_order_with_their_totals(
    world: WalkWorld, web: Web, reader: str
) -> None:
    expected = 1 if reader == "user" else 2
    travelers = json.loads(web.get(reader, TRAVELERS).body)
    keys = [row["key"] for row in travelers["rows"]]
    assert travelers["total"] == len(keys) == expected
    assert keys == sorted(keys)
    assignments = json.loads(web.get(reader, ASSIGNMENTS).body)
    assert assignments["total"] == len(assignments["rows"]) == expected
    assignment_keys = [row["key"] for row in assignments["rows"]]
    assert assignment_keys == sorted(assignment_keys)
    assert world.key(world.open_traveler) in keys


@pytest.mark.parametrize("reader", ["user", "controller"])
def test_the_one_traveler_and_assignment_come_back_with_their_keys(
    world: WalkWorld, web: Web, reader: str
) -> None:
    t_key = world.key(world.open_traveler)
    a_key = world.key(world.open_assignment)
    traveler = web.get(reader, f"{TRAVELERS}/{t_key}")
    assignment = web.get(reader, f"{ASSIGNMENTS}/{a_key}")
    assert (traveler.status, assignment.status) == (200, 200)
    assert json.loads(traveler.body)["row"]["key"] == t_key
    assert json.loads(assignment.body)["row"]["key"] == a_key


def test_the_filters_of_both_lists_narrow_the_rows(world: WalkWorld, web: Web) -> None:
    t_key = world.key(world.open_traveler)
    subject = json.loads(web.get("controller", f"{TRAVELERS}/{t_key}").body)["row"]["subject_key"]
    by_state = json.loads(web.get("user", TRAVELERS, state="Open").body)
    by_subject = json.loads(web.get("user", TRAVELERS, subject_key=subject).body)
    assert by_state["total"] == by_subject["total"] == 1
    assert [row["key"] for row in by_subject["rows"]] == [t_key]
    assert json.loads(web.get("user", TRAVELERS, state="Void").body)["total"] == 0
    rob = json.loads(web.get("controller", ASSIGNMENTS, assignee="user:rob").body)
    on_day = json.loads(web.get("controller", ASSIGNMENTS, on="2026-12-02").body)
    off_day = json.loads(web.get("controller", ASSIGNMENTS, on="2026-12-05").body)
    assert rob["total"] == on_day["total"] == 2
    assert off_day["total"] == 0


def test_my_work_lists_the_callers_open_assignment_for_its_day(world: WalkWorld, web: Web) -> None:
    a_key = world.key(world.open_assignment)
    on_day = json.loads(web.get("user", MY_WORK, today="2026-12-02").body)
    assert [item["row"]["key"] for item in on_day] == [a_key]
    assert json.loads(web.get("controller", MY_WORK, today="2026-12-02").body) == []
    assert json.loads(web.get("user", MY_WORK, today="2026-12-05").body) == []


def test_a_day_that_is_not_a_day_is_the_422(web: Web) -> None:
    assert web.get("user", MY_WORK, today="2026-13-45").status == 422
    assert web.get("user", ASSIGNMENTS, on="2026-13-45").status == 422
    assert web.get("user", TRAVELERS, state="Done").status == 422


def test_a_limit_outside_one_to_five_hundred_is_the_422(web: Web) -> None:
    assert web.get("user", TRAVELERS, limit=0).status == 422
    assert web.get("user", ASSIGNMENTS, limit=501).status == 422


# --- the restricted line: hidden equals missing ---------------------------------------------------


def test_a_hidden_traveler_answers_as_a_missing_one(world: WalkWorld, web: Web) -> None:
    hidden_key = world.key(world.secret_traveler)
    hidden = web.get("user", f"{TRAVELERS}/{hidden_key}")
    missing = web.get("user", f"{TRAVELERS}/{MISSING_KEY}")
    assert hidden.status == 404
    assert_hidden_equals_missing(hidden, missing, swap={hidden_key: MISSING_KEY})
    assert hidden_key not in hidden.body
    assert "no traveler" in hidden.body


def test_a_hidden_assignment_answers_as_a_missing_one(world: WalkWorld, web: Web) -> None:
    hidden_key = world.key(world.secret_assignment)
    hidden = web.get("user", f"{ASSIGNMENTS}/{hidden_key}")
    missing = web.get("user", f"{ASSIGNMENTS}/{moved(hidden_key)}")
    assert hidden.status == 404
    assert_hidden_equals_missing(hidden, missing, swap={hidden_key: moved(hidden_key)})
    assert hidden_key not in hidden.body
    assert "no assignment" in hidden.body


def test_the_list_totals_count_only_what_the_user_is_listed(world: WalkWorld, web: Web) -> None:
    for url in (TRAVELERS, ASSIGNMENTS):
        page = json.loads(web.get("user", url).body)
        assert page["total"] == len(page["rows"]) == 1


@pytest.mark.parametrize("reader", ["controller", "admin"])
def test_the_readers_of_the_restricted_item_read_the_restricted_pair(
    world: WalkWorld, web: Web, reader: str
) -> None:
    assert reader in MAY_READ_SECRET
    t_key = world.key(world.secret_traveler)
    a_key = world.key(world.secret_assignment)
    assert web.get(reader, f"{TRAVELERS}/{t_key}").status == 200
    assert web.get(reader, f"{ASSIGNMENTS}/{a_key}").status == 200
    assert json.loads(web.get(reader, TRAVELERS).body)["total"] == 2
    assert json.loads(web.get(reader, ASSIGNMENTS).body)["total"] == 2


# --- authentication and the agent rules -----------------------------------------------------------


@pytest.mark.parametrize("url", FIVE)
def test_no_token_is_a_401(web: Web, url: str) -> None:
    assert web.anonymous(url.format(traveler="x", assignment="x")).status == 401


@pytest.mark.parametrize("url", FIVE)
def test_an_agent_token_reads_the_lists_and_details_and_not_my_work(
    world: WalkWorld, web: Web, url: str
) -> None:
    key = world.key(world.open_traveler)
    filled = url.format(traveler=key, assignment=world.key(world.open_assignment))
    assert web.get("agent", filled).status == (403 if MY_WORK in url else 200)


@pytest.mark.parametrize("reader", ["user", "controller", "admin"])
def test_a_person_with_a_token_is_not_refused_by_the_authentication(
    world: WalkWorld, web: Web, reader: str
) -> None:
    for url in FIVE:
        filled = url.format(traveler=world.key(world.open_traveler), assignment="x")
        assert web.get(reader, filled).status != 401, (reader, url)


# --- no word of the restricted line reaches a reader outside MAY_READ_SECRET ---------------------


@pytest.mark.parametrize("reader", ["user", "agent"])
def test_no_response_to_a_reader_outside_the_restricted_line_holds_a_word_of_it(
    world: WalkWorld, web: Web, reader: str
) -> None:
    bodies = [
        web.get(reader, url).body
        for url in (
            TRAVELERS,
            ASSIGNMENTS,
            MY_WORK,
            f"{TRAVELERS}/{world.key(world.secret_traveler)}",
            f"{ASSIGNMENTS}/{world.key(world.secret_assignment)}",
            f"{MY_WORK}?today=2026-12-02",
        )
    ]
    for word in hidden_things(world).values():
        for body in bodies:
            assert word not in body, (reader, word)


def test_the_views_read_the_same_rows_as_the_routes_for_the_restricted_pair(
    world: WalkWorld,
) -> None:
    travelers = world.read("controller", route_views.traveler_list)
    assignments = world.read("controller", assign_views.assignment_list)
    assert travelers.total == assignments.total == 2
    assert SECRET_WORD in repr(travelers.rows) + repr(assignments.rows)
