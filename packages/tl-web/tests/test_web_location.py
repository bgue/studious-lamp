"""Set where a traveler is, on the web (P2-RT2A W6b): the form and the links on the traveler page
``pages/travelers`` serves, and the POST ``pages/step_confirm`` takes at
``/web/p/{project}/travelers/{key}/location``.

The world and the sign-ins are those of the step confirm tests (``test_web_assignment_confirm.py``,
loaded by path). ``rob`` is a plain user (he holds ``route.step.record``, so the refusal is patched
for ``SetTravelerLocation`` only); ``con`` holds the controller word; ``bot`` is the agent. SQLite
only in this file; the Postgres run is the same file with ``--adapters postgres``.
"""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import require_command_access
from tl_core.text import MSG_RECORD_ID
from tl_core.util import new_ulid
from tl_mod_assign.testing import provider
from tl_mod_assign.walk_world import (
    MISSING_KEY,
    WalkWorld,
    answer_of_response,
    assert_hidden_equals_missing,
)
from tl_web.reads import WebReadClient

PROJECT = "P123"
P = f"/web/p/{PROJECT}"
REFUSED = "the actor does not hold the word"
PLACE_INVALID = "give a place of one line, at most 40 characters"
SAID = "Location set"
DUE = f"{P}/reconfiguration-due"


def _ac() -> Any:
    """The assignment confirm tests, loaded by path (test modules are not importable by name)."""
    name = "w6b_web_assignment_confirm"
    if name not in sys.modules:
        path = Path(__file__).with_name("test_web_assignment_confirm.py")
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        sys.modules[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[name])
    return sys.modules[name]


_AC = _ac()
Site = _AC.Site


@pytest.fixture
def schema_dir(tmp_path: Path) -> Iterator[Path]:
    with provider(tmp_path) as directory:
        yield directory


@pytest.fixture
def world(
    new_db: Callable[[], DbTarget], schema_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> WalkWorld:
    db = new_db()
    create_schema(db)
    built = WalkWorld(db)
    built.people()
    built.editions()
    built.build()
    built.classify(monkeypatch)
    return built


@pytest.fixture
def site(world: WalkWorld, tmp_path: Path) -> Any:
    return Site(world, tmp_path)


def page(world: WalkWorld, traveler: str = "") -> str:
    return f"{P}/travelers/{world.key(traveler or world.open_traveler)}"


def place_url(world: WalkWorld, traveler: str = "") -> str:
    return f"{page(world, traveler)}/location"


def location_of(world: WalkWorld, traveler: str = "") -> Any:
    return world.traveler_row(traveler or world.open_traveler)["location_ref"]


def refused(answer: Any, text: str) -> bool:
    return f"! {text}" in answer.text


def test_an_open_traveler_has_the_form_and_both_links(site: Any, world: WalkWorld) -> None:
    body = site.who("rob").get(page(world)).text
    assert f'action="{place_url(world)}"' in body
    assert 'name="location" maxlength="40"' in body and 'name="csrf"' in body
    assert f'href="{page(world)}/reconfiguration"' in body
    assert f'href="{DUE}"' in body
    assert "Location:" not in body  # none set yet


def test_the_place_is_shown_after_the_post_and_the_answer_names_the_page(
    site: Any, world: WalkWorld
) -> None:
    rob = site.who("rob")
    answer = rob.post(place_url(world), {"location": "Bay 3"})
    assert answer.status_code == 200 and SAID in answer.text
    assert answer.headers["HX-Redirect"] == page(world)
    assert location_of(world) == "Bay 3"
    assert "Location: Bay 3" in rob.get(page(world)).text


def test_forty_characters_are_accepted_and_forty_one_are_refused(
    site: Any, world: WalkWorld
) -> None:
    rob = site.who("rob")
    forty = "B4" * 20  # exactly 40 characters
    assert rob.post(place_url(world), {"location": forty}).status_code == 200
    assert location_of(world) == forty
    before = site.ledger()
    too_long = "C3" * 20 + "Y"  # 41 characters
    answer = rob.post(place_url(world), {"location": too_long})
    assert answer.status_code == 422 and refused(answer, PLACE_INVALID)
    assert "C3C3C3" not in answer.text  # the place is never echoed
    assert location_of(world) == forty and site.ledger() == before


def test_a_place_with_a_line_break_or_none_is_refused_and_nothing_is_written(
    site: Any, world: WalkWorld
) -> None:
    rob = site.who("rob")
    before = site.ledger()
    for fields in ({"location": "Bay 3\nBay 4"}, {"location": "Bay 3\r"}, {"location": "  "}, {}):
        answer = rob.post(place_url(world), fields)
        assert answer.status_code == 422 and refused(answer, PLACE_INVALID)
        assert "Bay 4" not in answer.text
    assert location_of(world) is None and site.ledger() == before


def test_a_place_is_shown_escaped(site: Any, world: WalkWorld) -> None:
    rob = site.who("rob")
    assert rob.post(place_url(world), {"location": "<b>Bay</b>"}).status_code == 200
    body = rob.get(page(world)).text
    assert "Location: &lt;b&gt;Bay&lt;/b&gt;" in body
    assert "<b>Bay</b>" not in body


def test_a_complete_traveler_shows_its_place_and_no_form_or_links(
    site: Any, world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    rob = site.who("rob")
    rob.post(place_url(world), {"location": "Bay 3"})
    real = WebReadClient.get_traveler

    def complete(self: WebReadClient, project: str, key: str) -> Any:
        detail = real(self, project, key)
        return replace(detail, row=replace(detail.row, state="Complete"))

    monkeypatch.setattr(WebReadClient, "get_traveler", complete)
    body = rob.get(page(world)).text
    assert "Location: Bay 3" in body
    assert place_url(world) not in body and "Set location" not in body
    assert "Reconfigure" not in body and "Due for reconfiguring" not in body


def test_a_void_traveler_shows_its_place_and_no_form_or_links(site: Any, world: WalkWorld) -> None:
    rob = site.who("rob")
    rob.post(place_url(world), {"location": "Bay 3"})
    world.call("con", "VoidTraveler", traveler_id=world.open_traveler, reason="wrong")
    body = rob.get(page(world)).text
    assert "Location: Bay 3" in body
    assert f'action="{place_url(world)}"' not in body
    assert "Set location" not in body
    assert "Reconfigure" not in body and "Due for reconfiguring" not in body


def test_a_person_without_the_word_is_refused_and_nothing_is_written(
    site: Any, world: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``route.step.record`` is held by every user, so the refusal is the access check of the
    command itself, here answered as a missing word for ``SetTravelerLocation`` only."""

    def refuse_location(conn: Any, command: Any, **kwargs: Any) -> None:
        if type(command).__name__ == "SetTravelerLocation":
            raise ForbiddenError(REFUSED)
        require_command_access(conn, command, **kwargs)

    monkeypatch.setattr("tl_api.commands.require_command_access", refuse_location)
    before = site.ledger()
    answer = site.who("rob").post(place_url(world), {"location": "Bay 3"})
    assert answer.status_code == 403 and refused(answer, REFUSED)
    assert location_of(world) is None and site.ledger() == before


def test_the_agent_is_refused_the_page_and_the_post(site: Any, world: WalkWorld) -> None:
    bot = site.who("bot")
    before = site.ledger()
    answers = [bot.get(page(world)), bot.post(place_url(world), {"location": "Bay 3"})]
    assert [a.status_code for a in answers] == [401, 401]
    assert location_of(world) is None and site.ledger() == before


def test_every_post_needs_the_csrf_token(site: Any, world: WalkWorld) -> None:
    rob = site.who("rob")
    before = site.ledger()
    answer = rob.client.post(
        place_url(world), data={"location": "Bay 3"}, headers={"Origin": _AC.OWN}
    )
    assert answer.status_code == 403 and "csrf_refused" in answer.text
    assert location_of(world) is None and site.ledger() == before


def test_a_hidden_traveler_answers_as_a_missing_one_on_the_post(
    site: Any, world: WalkWorld
) -> None:
    rob = site.who("rob")
    secret = world.key(world.secret_traveler)
    before = site.ledger()
    unknown = rob.post(f"{P}/travelers/{MISSING_KEY}/location", {"location": "Bay 3"})
    hidden = rob.post(f"{P}/travelers/{secret}/location", {"location": "Bay 3"})
    assert unknown.status_code == 404
    assert_hidden_equals_missing(answer_of_response(hidden), answer_of_response(unknown))
    assert site.ledger() == before


def test_a_record_id_as_the_place_says_so_and_echoes_nothing(site: Any, world: WalkWorld) -> None:
    rob, ident = site.who("rob"), new_ulid()
    before = site.ledger()
    answer = rob.post(place_url(world), {"location": ident})
    assert answer.status_code == 422 and refused(answer, MSG_RECORD_ID.replace("'", "&#39;"))
    assert ident not in answer.text and site.ledger() == before
