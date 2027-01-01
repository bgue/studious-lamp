"""The web's traveler pages (P2-RT1 T1a): the list and one traveler under ``/web/p/{project}``.

The world is the S4 walk world (``tl_mod_assign.walk_world.WalkWorld``, as ``test_routes_rt1.py``
builds it): an open scope item and a restricted one, a traveler and an assignment on each. The pages
are checked through the Harness app, which serves ``/web``; a reader is signed in with a session
token sent as the ``tl_session`` cookie. SQLite only.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from tl_adapters.db import DbTarget, create_schema
from tl_core.auth import accounts, sessions
from tl_mod_assign.testing import PASSWORD, provider
from tl_mod_assign.walk_world import (
    MISSING_KEY,
    SECRET_WORD,
    WalkWorld,
    answer_of_response,
    assert_hidden_equals_missing,
)
from tl_testkit.api.harness import Harness
from tl_testkit.forms.forms_world import World as Forms

OWN = "http://127.0.0.1"  # the test origin (conftest.OWN)
PROJECT = "P123"
LIST = f"/web/p/{PROJECT}/travelers"
NOT_FOUND = 404
UNAUTHORIZED = 401
READERS = {"user": "rob", "controller": "dora", "admin": "ada"}
ROW_LINK = f'href="{LIST}/'


def detail(key: str) -> str:
    return f"{LIST}/{key}"


@dataclass
class Web:
    harness: Harness
    tokens: dict[str, str]

    def __post_init__(self) -> None:
        self.client = TestClient(self.harness.app, base_url=OWN, follow_redirects=False)

    def get(self, who: str | None, url: str, **params: Any) -> Any:
        headers = {} if who is None else {"Cookie": f"tl_session={self.tokens[who]}"}
        return self.client.get(url, params=params, headers=headers)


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
            label="traveler-pages",
            expires_at=datetime.now(UTC) + timedelta(days=1),
            by="svc:test",
        )
    tokens = {
        reader: sessions.sign_in(harness.backend, username=name, password=PASSWORD)[1]
        for reader, name in READERS.items()
    }
    tokens["agent"] = agent_token
    try:
        yield Web(harness, tokens)
    finally:
        harness.close()


def list_rows(body: str) -> int:
    return body.count(ROW_LINK)


def test_the_list_holds_the_open_traveler_for_rob(world: WalkWorld, web: Web) -> None:
    key = world.key(world.open_traveler)
    page = web.get("user", LIST)
    assert page.status_code == 200
    assert list_rows(page.text) == 1 and f'href="{detail(key)}"' in page.text
    assert "No travelers." in web.get("user", LIST, state="Complete").text
    assert web.get("user", LIST, state="nonsense").text == page.text
    subject = world.key(world.open_item)
    assert list_rows(web.get("user", LIST, subject=subject).text) == 1
    assert list_rows(web.get("user", LIST, subject="P123-AWP-NOPE").text) == 0


def test_the_detail_shows_the_steps_in_file_order_with_their_states(
    world: WalkWorld, web: Web
) -> None:
    key = world.key(world.open_traveler)
    body = web.get("user", detail(key)).text
    assert body.index("Formwork") < body.index("Reinforcement") < body.index("Pre-pour hold")
    assert "State: ready" in body and "State: not ready" in body
    assert f'action="{detail(key)}/steps/formwork/record"' in body
    assert f'action="{detail(key)}/steps/rebar/record"' in body
    assert f"{detail(key)}/steps/client-hold/record" not in body
    world.step("rob", world.open_traveler, "formwork")
    after = web.get("user", detail(key)).text
    assert "State: done" in after and "done by 1" in after


def test_the_form_carries_csrf_and_the_assignment_and_quantity_only_with_a_unit(
    world: WalkWorld, web: Web
) -> None:
    key = world.key(world.open_traveler)
    body = web.get("user", detail(key)).text
    assert 'name="csrf"' in body
    # An offer is not an accepted line: the record command refuses it, so no checkbox (D38).
    assert 'name="assignment"' not in body
    today = date.today()
    fresh = world.open_traveler_on_new_item()
    offered = str(
        world.call(
            "uma",
            "OfferAssignment",
            assignee_id="user:rob",
            window_start=(today - timedelta(days=1)).isoformat(),
            window_end=(today + timedelta(days=1)).isoformat(),
            lines=[{"kind": "step", "traveler_id": fresh, "step_key": "formwork"}],
        ).stream_id
    )
    world.call("rob", "AcceptAssignment", assignment_id=offered)
    body = web.get("user", detail(world.key(fresh))).text
    assignment = world.key(offered)
    assert f'name="assignment" value="{assignment}"' in body and "checked" in body
    assert f"Record under {assignment}" in body
    assert 'name="quantity"' not in body
    for command in ("MarkOnTheWay", "MarkOnSite"):  # P2-RT2A S5: still the line being worked
        world.call("rob", command, assignment_id=offered)
        assert f"Record under {assignment}" in web.get("user", detail(world.key(fresh))).text
    # The window does not matter: work is also recorded before its first day and after its last.
    for first, last in ((-4, -2), (2, 4)):
        other = world.open_traveler_on_new_item()
        early_or_late = str(
            world.call(
                "uma",
                "OfferAssignment",
                assignee_id="user:rob",
                window_start=(today + timedelta(days=first)).isoformat(),
                window_end=(today + timedelta(days=last)).isoformat(),
                lines=[{"kind": "step", "traveler_id": other, "step_key": "formwork"}],
            ).stream_id
        )
        page = detail(world.key(other))
        assert "Record under" not in web.get("user", page).text
        world.call("rob", "AcceptAssignment", assignment_id=early_or_late)
        assert f"Record under {world.key(early_or_late)}" in web.get("user", page).text
        assert "Record under" not in web.get("admin", page).text  # not theirs
    item = world.scope_item()
    world.set_class(item, "internal")
    pour = world.traveler("uma", item)
    world.verify_gate(pour)
    pour_body = web.get("user", detail(world.key(pour))).text
    assert f"{detail(world.key(pour))}/steps/pour/record" in pour_body
    assert 'name="quantity"' in pour_body and "Quantity (m3)" in pour_body


def test_no_id_of_the_traveler_the_subject_or_the_assignment_is_printed(
    world: WalkWorld, web: Web
) -> None:
    ids = (world.open_traveler, world.open_item, world.open_assignment)
    for who in ("user", "admin"):
        pages = (
            web.get(who, LIST).text,
            web.get(who, detail(world.key(world.open_traveler))).text,
        )
        for body in pages:
            assert not any(record_id in body for record_id in ids)


def test_each_reader_gets_the_same_answer_for_a_hidden_and_a_missing_key(
    world: WalkWorld, web: Web
) -> None:
    secret = world.key(world.secret_traveler)
    subject = world.key(world.secret_item)
    missing = answer_of_response(web.get("user", detail(MISSING_KEY)))
    hidden = answer_of_response(web.get("user", detail(secret)))
    assert missing.status == NOT_FOUND
    assert_hidden_equals_missing(hidden, missing, swap={secret: MISSING_KEY})
    rob_answers = [
        web.get("user", LIST).text,
        web.get("user", LIST, state="Open").text,
        web.get("user", detail(world.key(world.open_traveler))).text,
        hidden.body,
    ]
    for body in rob_answers:
        assert SECRET_WORD not in body and secret not in body and subject not in body
    assert list_rows(web.get("user", LIST).text) == 1
    for who in ("controller", "admin"):
        assert web.get(who, detail(secret)).status_code == 200
        assert list_rows(web.get(who, LIST).text) == 2
    assert web.get("agent", LIST).status_code == UNAUTHORIZED
    assert web.get("agent", detail(secret)).status_code == UNAUTHORIZED


def test_signed_out_is_the_sign_in_bounce(world: WalkWorld, web: Web) -> None:
    one = detail(world.key(world.open_traveler))
    # a traveler page is a listed return address (A-S2); the log is not
    kept = f"/web/sign-in?next={quote(one, safe='')}"
    for url, to in ((LIST, "/web/sign-in"), (one, kept)):
        out = web.get(None, url)
        assert out.status_code == 303 and out.headers["location"] == to


def test_the_inspection_the_sheet_and_the_photos_are_links_only_where_the_read_gives_them(
    world: WalkWorld, web: Web
) -> None:
    key = world.key(world.open_traveler)
    plain = web.get("controller", detail(key)).text
    assert "Check sheet" not in plain and "Photos (" not in plain
    gate = world.key(world.gate_inspection(world.open_traveler))
    href = f'href="/web/p/{PROJECT}/records/{gate}"'
    assert f"<a {href}>{gate}</a>" in plain
    hop = web.get("controller", f"/web/p/{PROJECT}/records/{gate}")
    assert hop.status_code == 303
    assert web.get("controller", hop.headers["location"]).status_code == 200
    forms = Forms(world.db)
    sheet = str(forms.submit("uma", forms.template()).stream_id)
    world.step("rob", world.open_traveler, "formwork", evidence={"submission_id": sheet})
    after = web.get("controller", detail(key)).text
    name = world.key(sheet)
    url = f"/web/p/{PROJECT}/submissions?q={name}&amp;sel={name}"
    assert f'<a href="{url}">Check sheet {name}</a>' in after
    assert "Photos (" not in after  # none was cited
    assert sheet not in after
