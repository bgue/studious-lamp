"""The web's My work page and one assignment page (P2-RT1 T2a).

The ledger is the walk world of ``tl_mod_assign.walk_world`` (an open scope item and a restricted
one, a traveler and an assignment on each). The pages are checked through the Harness app, which
serves ``/web``; a reader is signed in with its session token as the ``tl_session`` cookie. The
assignments run 2026-12-02 to 2026-12-03, so the pages are asked for ``today=2026-12-02``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_adapters.db import DbTarget, create_schema
from tl_core.auth import accounts, sessions
from tl_mod_assign.testing import PASSWORD, provider
from tl_mod_assign.walk_world import (
    SECRET_WORD,
    Answer,
    WalkWorld,
    assert_hidden_equals_missing,
)
from tl_testkit.api.harness import Harness

OWN = "http://127.0.0.1"  # the test origin (conftest.OWN)
PROJECT = "P123"
MY_WORK = f"/web/p/{PROJECT}/my-work?today=2026-12-02"
UNAUTHORIZED = 401
SIGN_IN = "/web/sign-in"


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


class Web:
    """The app over the walk world, one session token per reader and the agent token."""

    def __init__(self, harness: Harness, tokens: dict[str, str]) -> None:
        self.harness = harness
        self.tokens = tokens

    def client(self) -> TestClient:
        return TestClient(self.harness.app, base_url=OWN, follow_redirects=False)

    def get(self, who: str | None, path: str) -> Any:
        headers = {"Cookie": f"tl_session={self.tokens[who]}"} if who is not None else {}
        return self.client().get(path, headers=headers)


@pytest.fixture
def web(world: WalkWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Web]:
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
            label="web-assignment",
            expires_at=datetime.now(UTC) + timedelta(days=1),
            by="svc:test",
        )
    tokens = {
        name: sessions.sign_in(harness.backend, username=name, password=PASSWORD)[1]
        for name in ("rob", "dora", "ada")
    }
    tokens["bot"] = agent_token
    try:
        yield Web(harness, tokens)
    finally:
        harness.close()


def page_for(w: WalkWorld, key: str) -> str:
    return f"/web/p/{PROJECT}/assignments/{key}"


def accept_form(key: str) -> str:
    return f'action="/web/p/{PROJECT}/assignments/{key}/accept"'


# --- my work -----------------------------------------------------------------------------------


def test_rob_sees_the_open_assignment_with_its_lines_and_an_accept_form(
    world: WalkWorld, web: Web
) -> None:
    key = world.key(world.open_assignment)
    page = web.get("rob", MY_WORK)
    assert page.status_code == 200
    text = page.text
    assert f'href="/web/p/{PROJECT}/assignments/{key}"' in text
    assert "Formwork" in text and "Reinforcement" in text
    assert "Offered" in text
    assert accept_form(key) in text and "hx-post=" in text
    assert 'name="csrf" value="' in text and 'name="csrf" value=""' not in text
    assert f'href="/web/p/{PROJECT}/travelers/{world.key(world.open_traveler)}"' in text


@pytest.mark.parametrize("day", ["2026-12-05", "nonsense"])
def test_rob_sees_nothing_on_a_day_outside_the_window_or_a_bad_day(web: Web, day: str) -> None:
    page = web.get("rob", f"/web/p/{PROJECT}/my-work?today={day}")
    assert page.status_code == 200
    assert "Nothing is offered to you today." in page.text
    assert "/assignments/" not in page.text


def test_dora_sees_nothing_offered_to_her_for_the_same_day(web: Web) -> None:
    page = web.get("dora", MY_WORK)
    assert page.status_code == 200
    assert "Nothing is offered to you today." in page.text


# --- one assignment ----------------------------------------------------------------------------


def test_rob_sees_the_lines_with_step_states_and_the_accept_form(
    world: WalkWorld, web: Web
) -> None:
    key = world.key(world.open_assignment)
    page = web.get("rob", page_for(world, key))
    assert page.status_code == 200
    assert "Formwork" in page.text and "Reinforcement" in page.text
    assert accept_form(key) in page.text


def test_dora_sees_the_same_lines_and_no_act_of_the_assignee(world: WalkWorld, web: Web) -> None:
    key = world.key(world.open_assignment)
    page = web.get("dora", page_for(world, key))
    assert page.status_code == 200
    assert "Formwork" in page.text and "Reinforcement" in page.text
    assert accept_form(key) not in page.text
    assert f"/web/p/{PROJECT}/assignments/{key}/done" not in page.text
    assert "Mark done" not in page.text


def test_the_acts_follow_the_state_from_accept_to_confirm(world: WalkWorld, web: Web) -> None:
    key = world.key(world.open_assignment)
    world.call("rob", "AcceptAssignment", assignment_id=world.open_assignment)
    rob = web.get("rob", page_for(world, key)).text
    assert "Mark done" in rob and accept_form(key) not in rob

    for step in ("formwork", "rebar"):
        world.step("rob", world.open_traveler, step, assignment_id=world.open_assignment)
    world.call("rob", "MarkAssignmentDone", assignment_id=world.open_assignment)

    confirm = f'href="/web/p/{PROJECT}/assignments/{key}/confirm"'
    dora = web.get("dora", page_for(world, key)).text
    assert confirm in dora
    rob = web.get("rob", page_for(world, key)).text
    assert f"/assignments/{key}/done" not in rob and accept_form(key) not in rob


# --- people and ids ----------------------------------------------------------------------------


def test_people_are_named_by_display_name_never_by_actor(world: WalkWorld, web: Web) -> None:
    key = world.key(world.open_assignment)
    for path in (MY_WORK, page_for(world, key)):
        text = web.get("rob", path).text
        assert "user:rob" not in text and "user:uma" not in text
    # project_people lists the grant holders of the project; uma holds a grant here, so an admin
    # reads her display name, while rob (no grant on the project) is told only his own name and
    # the offerer is "someone" for him.
    world.grant("uma", "quality", "viewer")
    assert "someone" in web.get("rob", page_for(world, key)).text
    assert "Uma" in web.get("ada", page_for(world, key)).text


def test_no_record_id_is_printed_on_either_page(world: WalkWorld, web: Web) -> None:
    key = world.key(world.open_assignment)
    for who in ("rob", "dora"):
        for path in (MY_WORK, page_for(world, key)):
            text = web.get(who, path).text
            assert world.open_assignment not in text
            assert world.open_traveler not in text


# --- the walk: a hidden record answers as one that never existed -------------------------------


def test_rob_gets_one_404_for_the_restricted_and_the_never_made_assignment(
    world: WalkWorld, web: Web
) -> None:
    restricted = world.key(world.secret_assignment)
    never = f"{restricted[:-4]}9999"
    hidden = web.get("rob", page_for(world, restricted))
    missing = web.get("rob", page_for(world, never))
    assert hidden.status_code == 404
    assert_hidden_equals_missing(
        Answer(hidden.status_code, hidden.text), Answer(missing.status_code, missing.text)
    )


def test_no_word_of_the_restricted_line_reaches_rob(world: WalkWorld, web: Web) -> None:
    hidden = [
        SECRET_WORD,
        world.secret_item,
        world.secret_traveler,
        world.secret_assignment,
        world.key(world.secret_item),
        world.key(world.secret_traveler),
        world.key(world.secret_assignment),
    ]
    paths = (
        MY_WORK,
        f"/web/p/{PROJECT}/my-work?today=2026-12-03",
        page_for(world, world.key(world.secret_assignment)),
    )
    for path in paths:
        text = web.get("rob", path).text
        for word in hidden:
            assert word not in text, (path, word)


@pytest.mark.parametrize("who", ["dora", "ada"])
def test_the_readers_of_the_restricted_line_read_its_assignment(
    world: WalkWorld, web: Web, who: str
) -> None:
    assert web.get(who, page_for(world, world.key(world.secret_assignment))).status_code == 200


def test_an_agent_token_behind_the_cookie_is_401(world: WalkWorld, web: Web) -> None:
    key = world.key(world.open_assignment)
    assert web.get("bot", MY_WORK).status_code == UNAUTHORIZED
    assert web.get("bot", page_for(world, key)).status_code == UNAUTHORIZED


def test_no_cookie_is_the_sign_in_redirect(world: WalkWorld, web: Web) -> None:
    key = world.key(world.open_assignment)
    for path in (MY_WORK, page_for(world, key)):
        response = web.get(None, path)
        assert response.status_code in (302, 303, 307)
        assert response.headers["location"].startswith(SIGN_IN)


def test_a_crew_assignment_offers_its_foreman_accept_its_members_done_and_prints_no_id(
    world: WalkWorld, web: Web
) -> None:
    fields = {"name": "Concrete A", "members": "user:rob,user:dora", "foreman": "user:rob"}
    made = world.run("dora", "FormCrew", fields)
    crew = str(made.stream_id)
    offered = world.call(
        "uma",
        "OfferAssignment",
        assignee_kind="crew",
        assignee_id=crew,
        window_start="2026-01-01",
        window_end="2099-12-31",
        lines=[{"kind": "step", "traveler_id": world.open_traveler, "step_key": "embeds"}],
    )
    key = world.key(str(offered.stream_id))
    my_work = f"/web/p/{PROJECT}/my-work"
    done_form = f'action="/web/p/{PROJECT}/assignments/{key}/done"'
    for path in (my_work, page_for(world, key)):
        rob, dora, ada = (web.get(who, path).text for who in ("rob", "dora", "ada"))
        assert accept_form(key) in rob and accept_form(key) not in dora
        assert accept_form(key) not in ada
        assert all(crew not in text for text in (rob, dora, ada))

    world.call("rob", "AcceptAssignment", assignment_id=str(offered.stream_id))
    for path in (my_work, page_for(world, key)):
        assert done_form in web.get("rob", path).text
        assert done_form in web.get("dora", path).text
    assert done_form not in web.get("ada", page_for(world, key)).text
