"""``POST /web/me/preferences``: the caller's two viewer switches (P2-VP2-S3, off-test (l) and (f)).

The GET page is P2-VP2-T07's. Each test starts from ``configure`` (a clean state of the settings).
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest
from tl_core.settings import history, value_of

# pytest runs in importlib mode: a test module cannot import a sibling, so load the helpers by path
_spec = importlib.util.spec_from_file_location(
    "pane_helpers", Path(__file__).with_name("test_pane.py")
)
assert _spec is not None and _spec.loader is not None
_h = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_h)
FRAME, ON, PROJECT, lock, put, pane = _h.FRAME, _h.ON, _h.PROJECT, _h.lock, _h.put, _h.pane

URL = "/web/me/preferences"
PANE_KEY = "ui.web.viewer_pane"
NAV_KEY = "ui.web.viewer_navigation"
FIXED = "That setting is fixed by your company."
OWN = "http://127.0.0.1"


def configure(world: Any) -> Any:
    """A clean state and a new app; ``stored`` then shows only what the test itself wrote."""
    app = _h.configure(world)
    with world.backend(True) as uow:
        world.base = {key: len(history(uow.conn(), key)) for key in (PANE_KEY, NAV_KEY)}
    return app


def person(world: Any, app: Any, name: str, k: Any) -> Any:
    _, token = world.sign_in(name)
    client = world.client(token, app=app)
    client.csrf = k.expected_csrf(token)  # type: ignore[attr-defined]
    return client


def post(client: Any, **fields: str) -> Any:
    return client.post(URL, data={"csrf": client.csrf, **fields}, headers={"Origin": OWN})


def stored(world: Any, key: str, layer: str | None = None) -> list[Any]:
    with world.backend(True) as uow:
        return history(uow.conn(), key, layer=layer)[world.base[key] :]


def value(world: Any, key: str, user: str | None = None) -> Any:
    with world.backend(True) as uow:
        return value_of(uow.conn(), key, user=user, project=PROJECT)


def test_a_good_write_is_a_see_other_with_no_body_text(world: Any, k: Any) -> None:
    me = person(world, configure(world), "bob", k)
    out = post(me, viewer_pane="off")
    assert out.status_code == 303 and out.headers["location"] == URL
    assert out.content == b"" or PROJECT not in out.text


def test_the_pane_switch_writes_the_callers_layer_and_applies_on_the_next_request(
    world: Any, k: Any
) -> None:
    app = configure(world)
    bob, ctl = person(world, app, "bob", k), person(world, app, "ctl", k)
    assert pane(bob).text == FRAME
    post(bob, viewer_pane="off")
    assert pane(bob).content == b"" and pane(ctl).text == FRAME  # no restart, nobody else
    assert [c.layer for c in stored(world, PANE_KEY)] == ["user:bob"]
    post(bob, viewer_pane="on")
    assert pane(bob).text == FRAME
    assert value(world, PANE_KEY, "ctl") is True and value(world, PANE_KEY) is True


def test_the_navigation_switch_writes_the_callers_layer_and_applies_on_the_next_request(
    world: Any, k: Any
) -> None:
    app = configure(world)
    bob, ctl = person(world, app, "bob", k), person(world, app, "ctl", k)
    assert pane(bob).text == FRAME  # off for a new person
    post(bob, viewer_navigation="on")
    assert pane(bob).text == ON and pane(ctl).text == FRAME
    assert [c.layer for c in stored(world, NAV_KEY)] == ["user:bob"]
    assert value(world, NAV_KEY) is False  # the company layer is untouched
    post(bob, viewer_navigation="off")
    assert pane(bob).text == FRAME


def test_a_field_that_is_absent_leaves_that_switch_alone(world: Any, k: Any) -> None:
    app = configure(world)
    bob = person(world, app, "bob", k)
    post(bob, viewer_navigation="on")
    post(bob, viewer_pane="on")
    assert [c.new_value for c in stored(world, NAV_KEY)] == [True]
    post(bob)  # no field at all: nothing is written
    assert len(stored(world, PANE_KEY)) == 1 and len(stored(world, NAV_KEY)) == 1


def test_no_field_names_a_person_a_layer_or_a_project(world: Any, k: Any) -> None:
    app = configure(world)
    bob, ctl = person(world, app, "bob", k), person(world, app, "ctl", k)
    out = post(
        bob,
        viewer_pane="off",
        user="ctl",
        layer="company",
        project=PROJECT,
        person="user:ctl",
        id="x",
    )
    assert out.status_code == 303
    assert [c.layer for c in stored(world, PANE_KEY)] == ["user:bob"]
    assert pane(ctl).text == FRAME


@pytest.mark.parametrize("bad", ["", "yes", "true", "1", "ON", "off "])
def test_a_value_that_is_not_on_or_off_is_refused_and_nothing_is_written(
    world: Any, k: Any, bad: str
) -> None:
    app = configure(world)
    bob = person(world, app, "bob", k)
    out = post(bob, viewer_pane="off", viewer_navigation=bad)
    assert out.status_code == 422
    assert stored(world, PANE_KEY) == [] and stored(world, NAV_KEY) == []


def test_off_test_l_the_token_is_needed(world: Any, k: Any) -> None:
    app = configure(world)
    bob = person(world, app, "bob", k)
    other = person(world, app, "ctl", k)
    refusals = {
        "no token": dict(data={"viewer_pane": "off"}, headers={"Origin": OWN}),
        "wrong token": dict(data={"viewer_pane": "off", "csrf": "nope"}, headers={"Origin": OWN}),
        "another session": dict(
            data={"viewer_pane": "off", "csrf": other.csrf}, headers={"Origin": OWN}
        ),
        "foreign origin": dict(
            data={"viewer_pane": "off", "csrf": bob.csrf}, headers={"Origin": "http://evil.example"}
        ),
        "no origin": dict(data={"viewer_pane": "off", "csrf": bob.csrf}),
    }
    for what, kwargs in refusals.items():
        out = bob.post(URL, **kwargs)
        assert out.status_code == 403, what
        assert out.json()["error"] == "csrf_refused", what
    assert stored(world, PANE_KEY) == []
    header = bob.post(
        URL, data={"viewer_pane": "off"}, headers={"Origin": OWN, "X-CSRF-Token": bob.csrf}
    )
    assert header.status_code == 303  # the header form of the token works as well


def test_off_test_l_an_agent_token_behind_the_cookie_is_the_existing_401(
    world: Any, k: Any
) -> None:
    app = configure(world)
    bot = world.client(world.agent_token, app=app)
    out = bot.post(
        URL,
        data={"viewer_pane": "off", "csrf": k.expected_csrf(world.agent_token)},
        headers={"Origin": OWN},
    )
    assert out.status_code == 401
    assert stored(world, PANE_KEY) == []


def test_a_person_who_is_not_signed_in_is_refused_by_the_middleware(world: Any) -> None:
    app = configure(world)
    out = world.client(app=app).post(URL, data={"viewer_pane": "off"}, headers={"Origin": OWN})
    assert out.status_code == 401  # the middleware answers an unsafe request with 401
    assert stored(world, PANE_KEY) == []


@pytest.mark.parametrize("key,field", [(PANE_KEY, "viewer_pane"), (NAV_KEY, "viewer_navigation")])
def test_a_key_locked_by_the_company_is_refused_with_the_fixed_text_and_nothing_written(
    world: Any, k: Any, key: str, field: str
) -> None:
    app = configure(world)
    bob = person(world, app, "bob", k)
    lock(world, key)
    out = post(bob, **{field: "on"})
    assert out.status_code == 403 and FIXED in out.text
    assert stored(world, key) == []
    # one locked field refuses the whole post: the free one is not written either
    free = "viewer_navigation" if field == "viewer_pane" else "viewer_pane"
    other = NAV_KEY if key == PANE_KEY else PANE_KEY
    out = post(bob, **{field: "off", free: "on"})
    assert out.status_code == 403 and FIXED in out.text
    assert stored(world, other) == []
    # the free one alone is written
    assert post(bob, **{free: "on"}).status_code == 303
    assert [c.layer for c in stored(world, other)] == ["user:bob"]


def test_the_locked_refusal_names_no_project_record_or_model(world: Any, k: Any) -> None:
    app = configure(world)
    bob = person(world, app, "bob", k)
    lock(world, PANE_KEY)
    out = post(bob, viewer_pane="off")
    for word in (PROJECT, "viewer.example", "RFI", "iframe"):
        assert word not in out.text
    assert "viewer_pane" not in out.text and PANE_KEY not in out.text


def test_the_route_is_get_and_post_and_out_of_the_openapi_schema(world: Any, k: Any) -> None:
    app = configure(world)
    verbs = {m for m, p in k.web_routes(app) if p == URL}
    assert verbs == {"GET", "POST"}
    assert not [p for p in world.app.openapi()["paths"] if "preferences" in p]


def test_a_write_then_a_lock_then_the_locked_value_wins(world: Any, k: Any) -> None:
    app = configure(world)
    bob = person(world, app, "bob", k)
    post(bob, viewer_pane="off")
    assert pane(bob).content == b""
    put(world, PANE_KEY, "company", True)
    lock(world, PANE_KEY)
    assert pane(bob).text == FRAME  # locked on beats the personal off, on the next request
