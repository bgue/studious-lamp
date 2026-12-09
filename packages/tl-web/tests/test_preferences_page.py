"""``GET /web/me/preferences``: "My preferences" (ADR-0033 decision 10, P2-VP2-T07).

The POST and its refusals are ``test_preferences.py``'s. Each test starts from ``configure`` (the
viewer settings and the personal switches are reset first).
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

from starlette.requests import Request
from tl_core.services.errors import SettingLockedError
from tl_web import preferences

# pytest runs in importlib mode: load the helpers from the sibling test module by path
_spec = importlib.util.spec_from_file_location(
    "pane_helpers", Path(__file__).with_name("test_pane.py")
)
assert _spec is not None and _spec.loader is not None
_h = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_h)
configure, lock, put = _h.configure, _h.lock, _h.put

URL = "/web/me/preferences"
PANE_KEY = "ui.web.viewer_pane"
NAV_KEY = "ui.web.viewer_navigation"
FIXED = "That setting is fixed by your company."
OWN = "http://127.0.0.1"
PANE_OFF = 'name="viewer_pane" value="off" checked'
PANE_ON = 'name="viewer_pane" value="on" checked'


def person(world: Any, app: Any, name: str, k: Any) -> Any:
    _, token = world.sign_in(name)
    client = world.client(token, app=app)
    client.csrf = k.expected_csrf(token)  # type: ignore[attr-defined]
    return client


def post(client: Any, **fields: str) -> Any:
    return client.post(URL, data={"csrf": client.csrf, **fields}, headers={"Origin": OWN})


def test_the_page_for_a_new_person_has_both_switches_and_the_csrf_token(world: Any, k: Any) -> None:
    app = configure(world)
    bob = person(world, app, "bob", k)
    out = bob.get(URL)
    assert out.status_code == 200
    assert "<h1>My preferences</h1>" in out.text
    assert 'name="viewer_pane"' in out.text and 'name="viewer_navigation"' in out.text
    assert PANE_ON in out.text  # the pane is on for a new person
    assert 'name="viewer_navigation" value="off" checked' in out.text  # navigation default off
    assert f'name="csrf" value="{bob.csrf}"' in out.text
    assert 'action="/web/me/preferences"' in out.text
    assert "/web/p/" not in out.text  # no project, so no rail


def test_navigation_is_not_offered_when_the_company_does_not_allow_the_pane(
    world: Any, k: Any
) -> None:
    app = configure(world, allowed=False)
    bob = person(world, app, "bob", k)
    out = bob.get(URL)
    assert out.status_code == 200
    assert 'name="viewer_pane"' in out.text
    assert 'name="viewer_navigation"' not in out.text


def test_a_locked_switch_is_text_with_the_fixed_line_and_no_input(world: Any, k: Any) -> None:
    app = configure(world)
    bob = person(world, app, "bob", k)
    lock(world, PANE_KEY)
    out = bob.get(URL)
    assert out.status_code == 200
    assert "Show the model pane: On" in out.text and FIXED in out.text
    assert 'name="viewer_pane"' not in out.text
    assert 'name="viewer_navigation"' in out.text  # the other switch is still a form field


def test_a_locked_navigation_switch_is_text_with_no_input(world: Any, k: Any) -> None:
    app = configure(world)
    bob = person(world, app, "bob", k)
    put(world, NAV_KEY, "company", True)
    lock(world, NAV_KEY)
    out = bob.get(URL)
    assert "Follow records in the model and find records from the model: On" in out.text
    assert FIXED in out.text
    assert 'name="viewer_navigation"' not in out.text


def test_the_saved_value_shows_after_the_redirect(world: Any, k: Any) -> None:
    app = configure(world)
    bob = person(world, app, "bob", k)
    assert post(bob, viewer_pane="off").status_code == 303
    out = bob.get(URL)
    assert PANE_OFF in out.text
    assert post(bob, viewer_pane="on").status_code == 303
    assert PANE_ON in bob.get(URL).text


def test_another_persons_page_is_unchanged_by_my_save(world: Any, k: Any) -> None:
    app = configure(world)
    bob, ctl = person(world, app, "bob", k), person(world, app, "ctl", k)
    post(bob, viewer_pane="off")
    assert PANE_OFF in bob.get(URL).text
    assert PANE_ON in ctl.get(URL).text


def test_a_person_who_is_not_signed_in_is_redirected(world: Any, k: Any) -> None:
    app = configure(world)
    out = world.client(app=app).get(URL, follow_redirects=False)
    assert out.status_code in (302, 303, 307)
    assert "/web/sign-in" in out.headers["location"]


def test_an_agent_is_refused_with_401(world: Any, k: Any) -> None:
    app = configure(world)
    bot = world.client(world.agent_token, app=app)
    assert bot.get(URL).status_code == 401


def test_a_post_that_loses_the_lock_race_answers_the_fixed_403_not_a_409(
    world: Any, k: Any, monkeypatch: Any
) -> None:
    app = configure(world)
    bob = person(world, app, "bob", k)

    def race(*args: Any, **kwargs: Any) -> None:
        raise SettingLockedError("locked after the check")

    monkeypatch.setattr(preferences, "set_preferences", race)
    out = post(bob, viewer_pane="off")
    assert out.status_code == 403
    assert FIXED in out.text
    assert "! " + FIXED in out.text  # the status line fragment, as the other refusals


def test_the_no_person_branch_answers_401_sign_in_first(world: Any, k: Any) -> None:
    app = configure(world)
    scope = {
        "type": "http",
        "method": "POST",
        "path": URL,
        "headers": [],
        "query_string": b"",
        "app": app,
    }
    response = preferences._save(Request(scope), True, None)
    assert response.status_code == 401
    assert b"Sign in first." in response.body
    assert FIXED.encode() not in response.body
