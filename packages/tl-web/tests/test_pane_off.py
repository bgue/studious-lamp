"""The off-state guarantees of the viewer pane (P2-VP2-T08; ADR-0033 decision 10).

Each guarantee runs for personal off (the person's own switch) and for locked off (the company
locks the switch at off). Helpers come from ``test_pane.py``, ``test_pane_menu.py`` and
``test_pane_storage.py`` (pytest runs in importlib mode, so they are loaded by path).

Proved here: (a) page bytes, (b) ``/pane`` empty, (d) the Locations tab's "View in model" button,
(e) layers, (f) writes, (g) CSP and the storage keys, and the navigation byte pin (owner, D33).
(c) is S4's (``viewer/open``, ``test_viewer_open.py``); (d) is T06b's (this file). (h) (k) (l) are
S3's: ``test_pane.py`` and ``test_preferences.py``. (i) is S2's node test.

The layer rules themselves are the core table ``packages/tl-core/tests/test_viewer_pane.py``
(``test_enabled_without_allowed_is_still_refused`` is the write refusal cited in (e)).
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any

import pytest
from tl_core.services.errors import InvalidSettingValueError
from tl_core.settings import history, value_of
from tl_mod_models.notice import EXTERNAL_NOTICE

# pytest runs in importlib mode: a test module cannot import a sibling, so load the helpers by path
_spec = importlib.util.spec_from_file_location(
    "pane_helpers", Path(__file__).with_name("test_pane.py")
)
assert _spec is not None and _spec.loader is not None
_h = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_h)
FRAME, ON, PROJECT, PAGE, RAIL = _h.FRAME, _h.ON, _h.PROJECT, _h.PAGE, _h.RAIL
SLOT, SCRIPT, MENU = _h.SLOT, _h.SCRIPT, 'class="tl-viewer-menu"'
configure, lock, put, pane = _h.configure, _h.lock, _h.put, _h.pane
_spec_t = importlib.util.spec_from_file_location(
    "locations_helpers", Path(__file__).with_name("test_web_record_locations.py")
)
assert _spec_t is not None and _spec_t.loader is not None
_t = importlib.util.module_from_spec(_spec_t)
_spec_t.loader.exec_module(_t)
placed, on_fake, serve = _t.placed, _t.on_fake, _t.serve  # T06a's fixtures and fake locator

BOB, CTL = "bob", "ctl"
PANE = "ui.web.viewer_pane"
NAV = "ui.web.viewer_navigation"
FLAG_NAV = "viewer.navigation.enabled"
FLAG_PANE = "viewer.pane.enabled"
ORIGIN = "https://viewer.example.org"
OWN = "http://127.0.0.1"
URL = "/web/me/preferences"
LOCKED = "That setting is fixed by your company."
#: the strings that must be absent from a page when the pane is off (the ticket's list)
ABSENT = (
    'id="tl-viewer"',
    "tl-viewer-rail",
    "tl-viewer-slot",
    "viewerbridge.js",
    "viewerprefs.js",
    "tl-viewer-menu",
    "Turn off for me",
)


def personal_off(world: Any) -> None:
    """Bob switches the pane off for himself; the company allows it (the configure default)."""
    put(world, PANE, f"user:{BOB}", False)


def locked_off(world: Any) -> None:
    """The company locks the switch at off; bob has chosen on, which the lock must beat."""
    put(world, PANE, "company", False)
    lock(world, PANE)


OFF_STATES = {"personal off": personal_off, "locked off": locked_off}


def session(world: Any, app: Any, name: str) -> tuple[Any, str]:
    """A client of ``name`` on ``app``, and its session token (the CSRF token is per session)."""
    _, token = world.sign_in(name)
    return world.client(token, app=app), token


def whole(response: Any) -> tuple[int, bytes, dict[str, str]]:
    """Status, body and every header, the policy included."""
    return response.status_code, response.content, dict(response.headers)


def history_count(world: Any, key: str, layer: str) -> int:
    with world.backend(True) as uow:
        return len(history(uow.conn(), key, layer=layer))


@pytest.fixture(scope="module")
def pdf_id(world: Any, k: Any) -> str:
    """A one-page PDF on the open item (bob reads it): the document viewer's page."""
    return world.upload(world.ids["open"], "off-state.pdf", k.make_pdf(1, 300))


def paths(world: Any, pdf: str) -> dict[str, str]:
    return {
        "record": f"/web/p/{PROJECT}/records/{world.ids['open']}",
        "log": f"/web/p/{PROJECT}/rfis",
        "view": f"/web/p/{PROJECT}/files/{pdf}/view",
    }


# --- (a) page bytes ------------------------------------------------------------------------------


@pytest.mark.parametrize("state", sorted(OFF_STATES))
@pytest.mark.parametrize("page", ["record", "log", "view"])
def test_off_test_a_the_off_page_has_no_viewer_bytes_and_equals_the_unset_page(
    world: Any, k: Any, pdf_id: str, state: str, page: str
) -> None:
    """(a): the record page, the RFI log and the document viewer. The control is the same page
    for a person with the pane on; the off page is the page of bob with the origin unset."""
    url = paths(world, pdf_id)[page]
    # the control: ctl has the pane on, so the absent strings are really drawn when on
    on = session(world, configure(world), CTL)[0].get(url)
    assert on.status_code == 200 and RAIL in on.text and SLOT in on.text, page
    # bob, off by the state; one session for both bob's answers (the CSRF token is in the page)
    app = configure(world)
    OFF_STATES[state](world)
    client, token = session(world, app, BOB)
    off = client.get(url)
    assert off.status_code == 200
    for needle in ABSENT:
        assert needle not in off.text, (page, state, needle)
    # the same person with the origin unset: nothing of the pane either, byte for byte
    unset = world.client(token, app=configure(world, origin=None)).get(url)
    assert unset.status_code == 200
    assert off.content == unset.content, (page, state)


# --- (b) /pane -----------------------------------------------------------------------------------


@pytest.mark.parametrize("state", sorted(OFF_STATES))
def test_off_test_b_pane_is_empty_and_equals_the_project_flag_off_answer(
    world: Any, state: str
) -> None:
    flag_off_app = configure(world, enabled=False)
    flag_off = session(world, flag_off_app, BOB)[0].get(f"/web/p/{PROJECT}/pane")
    app = configure(world)
    OFF_STATES[state](world)
    off = session(world, app, BOB)[0].get(f"/web/p/{PROJECT}/pane")
    assert flag_off.status_code == off.status_code == 200
    assert off.content == flag_off.content == b""
    assert whole(off) == whole(flag_off)


# --- (d) the Locations tab's "View in model" button (T06b) ---------------------------------------


@pytest.mark.parametrize("state", sorted(OFF_STATES))
def test_off_test_d_the_locations_tab_keeps_its_rows_and_notice_and_has_no_button(
    world: Any, placed: Any, on_fake: None, state: str
) -> None:
    rec = world.ids["open_rfi"]
    url = f"/web/p/{PROJECT}/records/{rec}?tab=locations"
    with serve({rec: list(placed.hits.values())}):
        # the control: ctl has the pane on, so the button is really drawn when on
        on = session(world, configure(world), CTL)[0].get(url)
        assert on.status_code == 200 and "data-open-fragment" in on.text
        app = configure(world)
        OFF_STATES[state](world)
        client, token = session(world, app, BOB)
        off = client.get(url)
        assert off.status_code == 200
        for needle in ("Sheet", "Outside", EXTERNAL_NOTICE):
            assert needle in off.text, (state, needle)  # the hit rows and the notice stay
        for needle in ("data-open-fragment", "loc-status", "locations.js", "View in model"):
            assert needle not in off.text, (state, needle)
        # the same person with the origin unset: the page is the same bytes
        unset = world.client(token, app=configure(world, origin=None)).get(url)
        assert unset.status_code == 200
        assert off.content == unset.content, state


# --- (e) layers ----------------------------------------------------------------------------------


def test_off_test_e_locked_off_beats_personal_on(world: Any) -> None:
    app = configure(world)
    put(world, PANE, f"user:{BOB}", True)
    locked_off(world)
    client = session(world, app, BOB)[0]
    assert pane(client).content == b""
    assert RAIL not in client.get(PAGE).text


def test_off_test_e_locked_on_beats_personal_off(world: Any) -> None:
    app = configure(world)
    put(world, PANE, f"user:{BOB}", False)
    put(world, PANE, "company", True)
    lock(world, PANE)
    client = session(world, app, BOB)[0]
    assert pane(client).text == FRAME
    assert RAIL in client.get(PAGE).text


def test_off_test_e_the_project_flag_off_beats_a_lock_on(world: Any) -> None:
    app = configure(world)
    put(world, PANE, f"user:{BOB}", True)
    put(world, PANE, "company", True)
    lock(world, PANE)
    client = session(world, app, BOB)[0]
    assert pane(client).text == FRAME  # the control: the lock on is on
    put(world, FLAG_PANE, f"project:{PROJECT}", False)
    assert pane(client).content == b""
    assert RAIL not in client.get(PAGE).text


def test_off_test_e_a_project_value_is_a_default_and_never_a_force(world: Any) -> None:
    app = configure(world)
    put(world, PANE, f"project:{PROJECT}", False)
    bob, ctl = session(world, app, BOB)[0], session(world, app, CTL)[0]
    put(world, PANE, f"user:{BOB}", True)
    assert pane(bob).text == FRAME  # bob chose on: the project's false does not force him
    assert pane(ctl).content == b""  # ctl chose nothing: the project value is the default


def test_off_test_e_enabled_without_allowed_is_refused_at_write(world: Any) -> None:
    """Core table: ``test_enabled_without_allowed_is_still_refused`` (test_viewer_pane.py)."""
    app = configure(world, allowed=False, enabled=None)
    with pytest.raises(InvalidSettingValueError, match="has not allowed the viewer pane"):
        put(world, FLAG_PANE, f"project:{PROJECT}", True)
    assert pane(session(world, app, BOB)[0]).content == b""


# --- (f) writes ----------------------------------------------------------------------------------


def post(client: Any, token: str | None = None, **fields: str) -> Any:
    """A post with ``token`` as the CSRF field (no field when ``token`` is None)."""
    data = dict(fields) if token is None else {"csrf": token, **fields}
    return client.post(URL, data=data, headers={"Origin": OWN})


@pytest.mark.parametrize("state", sorted(OFF_STATES))
def test_off_test_f_the_page_form_and_the_rail_form_need_the_token(
    world: Any, k: Any, state: str
) -> None:
    app = configure(world)
    OFF_STATES[state](world)
    client, token = session(world, app, BOB)
    page = client.get(URL).text  # the page form carries the token of the session
    assert f'name="csrf" value="{k.expected_csrf(token)}"' in page
    before = history_count(world, PANE, f"user:{BOB}")
    for fields in ({"viewer_pane": "on", "viewer_navigation": "on"}, {"viewer_pane": "off"}):
        out = post(client, None, **fields)  # the page form and the rail form, no token
        assert out.status_code == 403 and out.json()["error"] == "csrf_refused", fields
    assert history_count(world, PANE, f"user:{BOB}") == before
    assert pane(client).content == b""


def test_off_test_f_personal_off_the_token_write_is_its_own_and_applies_next_request(
    world: Any, k: Any
) -> None:
    app = configure(world)
    personal_off(world)
    bob, ctl = session(world, app, BOB), session(world, app, CTL)
    assert pane(bob[0]).content == b""
    ctl_before = history_count(world, PANE, f"user:{CTL}")
    token = k.expected_csrf(bob[1])
    assert post(bob[0], token, viewer_pane="on").status_code == 303
    assert pane(bob[0]).text == FRAME  # the very next request, no restart
    assert pane(ctl[0]).text == FRAME  # the other person's resolved value is unchanged
    assert history_count(world, PANE, f"user:{CTL}") == ctl_before  # and nothing written to it
    assert value_of_for(world, PANE, BOB) is True


def test_off_test_f_locked_off_the_token_write_is_refused_and_nothing_changes(
    world: Any, k: Any
) -> None:
    app = configure(world)
    locked_off(world)
    client, token = session(world, app, BOB)
    before = history_count(world, PANE, f"user:{BOB}")
    out = post(client, k.expected_csrf(token), viewer_pane="on")
    assert out.status_code == 403 and LOCKED in out.text
    assert history_count(world, PANE, f"user:{BOB}") == before
    assert pane(client).content == b""


@pytest.mark.parametrize("state", sorted(OFF_STATES))
def test_off_test_f_a_person_posting_another_user_writes_only_their_own_layer(
    world: Any, k: Any, state: str
) -> None:
    app = configure(world)
    OFF_STATES[state](world)
    ctl, ctl_token = session(world, app, CTL)
    bob_before = history_count(world, PANE, f"user:{BOB}")
    ctl_before = history_count(world, PANE, f"user:{CTL}")
    out = post(
        ctl, k.expected_csrf(ctl_token), viewer_pane="off", user=BOB, layer=f"user:{BOB}",
        person=f"user:{BOB}",
    )  # fmt: skip
    if state == "locked off":  # the company lock refuses the whole post, the layer too
        assert out.status_code == 403 and LOCKED in out.text
        assert history_count(world, PANE, f"user:{CTL}") == ctl_before
    else:
        assert out.status_code == 303
        assert history_count(world, PANE, f"user:{CTL}") == ctl_before + 1
    assert history_count(world, PANE, f"user:{BOB}") == bob_before


def test_off_test_f_an_agent_token_is_the_middleware_401_and_writes_nothing(
    world: Any, k: Any
) -> None:
    app = configure(world)
    personal_off(world)
    bot = world.client(world.agent_token, app=app)
    before = history_count(world, PANE, f"user:{BOB}")
    out = post(bot, k.expected_csrf(world.agent_token), viewer_pane="on")
    assert out.status_code == 401
    assert history_count(world, PANE, f"user:{BOB}") == before


def value_of_for(world: Any, key: str, name: str) -> Any:
    with world.backend(True) as uow:
        return value_of(uow.conn(), key, user=name, project=PROJECT)


# --- (g) the policy, the storage keys, the navigation pin ---------------------------------------


@pytest.mark.parametrize("state", sorted(OFF_STATES))
def test_off_test_g_the_csp_is_the_same_for_pane_on_and_off_with_the_origin_in_frame_src(
    world: Any, state: str
) -> None:
    urls = (f"/web/p/{PROJECT}/pane", f"/web/p/{PROJECT}/rfis")
    # pane visibility is read per request from the ledger: the "on" answers come first
    on_app = configure(world)
    on = session(world, on_app, BOB)[0]
    csp_on = {url: on.get(url).headers["content-security-policy"] for url in urls}
    off_app = configure(world)
    OFF_STATES[state](world)
    off = session(world, off_app, BOB)[0]
    for url in urls:
        csp_off = off.get(url).headers["content-security-policy"]
        assert csp_on[url] == csp_off, url
        assert f"frame-src {ORIGIN}" in csp_off, url


def test_off_test_g_sign_out_clears_the_two_keys_and_their_names_match_viewerprefs() -> None:
    """The node run of the handler is ``test_pane_storage.py``; this pins the names by text."""
    static = Path(__file__).resolve().parents[1] / "src" / "tl_web" / "static"
    prefs = (static / "viewerprefs.js").read_text()
    tljs = (static / "tl.js").read_text()
    table = re.search(r"export const KEYS = \{([^}]*)\}", prefs)
    assert table is not None
    names = tuple(re.findall(r'"(tl\.viewer\.(?:open|width))"', table.group(1)))
    assert names == ("tl.viewer.open", "tl.viewer.width")
    assert "/web/sign-out" in tljs and "removeItem(key)" in tljs
    assert f'for (const key of ["{names[0]}", "{names[1]}"])' in tljs


def set_nav(world: Any, *, user: bool) -> None:
    put(world, FLAG_NAV, f"project:{PROJECT}", True)
    put(world, NAV, f"user:{BOB}", user)


def test_navigation_on_and_off_differ_only_in_the_frame_attribute(world: Any) -> None:
    app = configure(world)
    set_nav(world, user=True)
    on = session(world, app, BOB)[0].get(f"/web/p/{PROJECT}/pane").text
    set_nav(world, user=False)
    off = session(world, app, BOB)[0].get(f"/web/p/{PROJECT}/pane").text
    assert on == ON and off == FRAME
    assert on.replace('data-navigation="on"', 'data-navigation="off"') == off


def test_navigation_adds_no_record_page_bytes(world: Any, pdf_id: str) -> None:
    app = configure(world)
    url = paths(world, pdf_id)["record"]
    set_nav(world, user=True)
    client = session(world, app, BOB)[0]
    on = client.get(url)
    set_nav(world, user=False)
    off = client.get(url)
    assert on.status_code == off.status_code == 200
    assert on.content == off.content
    assert SCRIPT in on.text and MENU in on.text  # the pane is drawn on both answers
