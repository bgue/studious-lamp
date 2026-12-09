"""The rail menu: "Turn off for me" is a CSRF post of the caller's own pane switch (P2-VP2-T07b).

The helpers come from ``test_pane.py`` (pytest runs in importlib mode, so they are loaded by path).
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any

from tl_core.settings import value_of

_spec = importlib.util.spec_from_file_location(
    "pane_helpers", Path(__file__).with_name("test_pane.py")
)
assert _spec is not None and _spec.loader is not None
_h = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_h)
PROJECT, PAGE, RAIL = _h.PROJECT, _h.PAGE, _h.RAIL
OFF_REASONS, lock, put, signed_in = _h.OFF_REASONS, _h.lock, _h.put, _h.signed_in

URL = "/web/me/preferences"
PANE_KEY = "ui.web.viewer_pane"
OWN = "http://127.0.0.1"
FIXED = "That setting is fixed by your company."
ITEM = "Turn off for me"
MENU = 'class="tl-viewer-menu"'
FORM = re.compile(
    r'<form method="post" action="/web/me/preferences">\s*'
    r'<input type="hidden" name="csrf" value="([^"]+)">\s*'
    r'<input type="hidden" name="viewer_pane" value="off">\s*'
    r'<button type="submit">Turn off for me</button>\s*</form>'
)


def csrf_of(html: str) -> str:
    tokens = set(re.findall(r'name="csrf" value="([^"]+)"', html))
    assert len(tokens) == 1, tokens
    return tokens.pop()


def test_pane_on_the_menu_is_drawn_once_with_the_off_form_and_the_preferences_link(
    world: Any,
) -> None:
    html = signed_in(world, _h.configure(world)).get(PAGE).text
    assert html.count(MENU) == 1
    assert html.count(ITEM) == 1
    assert len(FORM.findall(html)) == 1
    assert '<a href="/web/me/preferences">My preferences</a>' in html
    assert html.index(RAIL) < html.index(MENU) < html.index('id="tl-viewer-slot"')


def test_the_menu_form_turns_the_pane_off_for_that_person_only(world: Any) -> None:
    app = _h.configure(world)
    bob, ctl = signed_in(world, app, "bob"), signed_in(world, app, "ctl")
    token = FORM.search(bob.get(PAGE).text)
    assert token is not None
    out = bob.post(
        URL,
        data={"csrf": token.group(1), "viewer_pane": "off"},
        headers={"Origin": OWN},
    )
    assert out.status_code == 303 and out.headers["location"] == URL
    off = bob.get(PAGE).text
    for needle in (RAIL, "tl-viewer", "viewerbridge.js", MENU, ITEM):
        assert needle not in off, needle
    with world.backend(True) as uow:
        assert value_of(uow.conn(), PANE_KEY, user="bob", project=PROJECT) is False
    assert RAIL in ctl.get(PAGE).text


def test_the_menu_form_without_the_token_is_refused_and_nothing_changes(world: Any) -> None:
    app = _h.configure(world)
    bob = signed_in(world, app, "bob")
    out = bob.post(URL, data={"viewer_pane": "off"}, headers={"Origin": OWN})
    assert out.status_code == 403 and out.json()["error"] == "csrf_refused"
    assert RAIL in bob.get(PAGE).text
    with world.backend(True) as uow:
        assert value_of(uow.conn(), PANE_KEY, user="bob", project=PROJECT) is True


def test_a_company_locked_person_gets_the_fixed_text_from_the_menu_form(world: Any) -> None:
    app = _h.configure(world)
    bob = signed_in(world, app, "bob")
    token = csrf_of(bob.get(PAGE).text)
    lock(world, PANE_KEY)
    out = bob.post(
        URL,
        data={"csrf": token, "viewer_pane": "off"},
        headers={"Origin": OWN},
    )
    assert out.status_code == 403 and FIXED in out.text
    assert RAIL in bob.get(PAGE).text


def test_with_the_pane_off_no_menu_and_no_item_is_drawn(world: Any) -> None:
    for reason, options in OFF_REASONS.items():
        html = signed_in(world, _h.configure(world, **options)).get(PAGE).text
        assert MENU not in html and ITEM not in html, reason
    app = _h.configure(world)
    put(world, PANE_KEY, "user:bob", False)
    html = signed_in(world, app, "bob").get(PAGE).text
    assert MENU not in html and ITEM not in html and "tl-viewer" not in html
