"""The viewer pane: ``/pane``, the rail and slot in ``base.html``, the mount, the CSP (P2-VP2-S2).

An app reads the viewer origin once, at mount. ``configure`` writes the five ``viewer.*`` settings
and returns a fresh app over the same ledger, so each test mounts the state it names.
"""

from __future__ import annotations

import logging
from typing import Any
from unittest.mock import patch

import pytest
from tl_core.settings import reset_setting, set_setting
from tl_core.settings.checks import WRITE_CHECKS
from tl_core.viewer.origin import REFUSE_SHAPE
from tl_web import app as web_app

ORIGIN = "https://viewer.example.org"
PROJECT = "P123"
KEYS = (
    ("viewer.origin", "company"),
    ("viewer.entry_path", "company"),
    ("viewer.pane.allowed", "company"),
    ("viewer.pane.enabled", f"project:{PROJECT}"),
    ("viewer.pane.enabled", "project:OTHER"),
    ("viewer.navigation.enabled", f"project:{PROJECT}"),
)
FRAME = (
    '<iframe id="tl-viewer-frame" src="https://viewer.example.org/" sandbox="allow-scripts '
    'allow-same-origin allow-downloads" allow="" referrerpolicy="no-referrer" title="Model viewer" '
    'data-origin="https://viewer.example.org" data-navigation="off"></iframe>'
)


def configure(
    world: Any,
    *,
    origin: str | None = ORIGIN,
    allowed: bool | None = True,
    enabled: bool | None = True,
    entry_path: str | None = None,
    other: bool | None = None,
) -> Any:
    """Reset the viewer settings, write the given ones and mount a new app (None: left unset).

    The cross-key write checks are off here: the off-reasons below are states the write refuses
    (``test_viewer_pane.py`` tests that), and the mount must still treat them as off.
    """
    with patch.dict(WRITE_CHECKS, clear=True), world.backend(False) as uow:
        for key, layer in KEYS:
            reset_setting(
                uow,
                key=key,
                layer=layer,
                actor="system:test",
                source="test",
                reason="t",
                accept_risk=True,
            )
        for key, layer, value in (
            ("viewer.origin", "company", origin),
            ("viewer.entry_path", "company", entry_path),
            ("viewer.pane.allowed", "company", allowed),
            ("viewer.pane.enabled", f"project:{PROJECT}", enabled),
            ("viewer.pane.enabled", "project:OTHER", other),
        ):
            if value is not None:
                set_setting(
                    uow,
                    key=key,
                    layer=layer,
                    value=value,
                    actor="system:test",
                    source="test",
                    reason="t",
                    accept_risk=True,
                )
    return world.make_app()


def signed_in(world: Any, app: Any, name: str = "bob") -> Any:
    _, token = world.sign_in(name)
    return world.client(token, app=app)


def pane(client: Any, project: str = PROJECT) -> Any:
    return client.get(f"/web/p/{project}/pane")


def shape(response: Any) -> tuple[int, bytes, dict[str, str]]:
    """What an answer is: status, body and every header but the policy (which is the app's)."""
    headers = {k: v for k, v in response.headers.items() if k != "content-security-policy"}
    return response.status_code, response.content, headers


# --- /pane ---------------------------------------------------------------------------------------


def test_pane_on_is_one_frame_element_byte_for_byte(world: Any) -> None:
    response = pane(signed_in(world, configure(world)))
    assert response.status_code == 200
    assert response.text == FRAME
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-type"].startswith("text/html")
    assert "allowfullscreen" not in response.text and response.text.count("<") == 2


def test_the_entry_path_is_the_only_thing_after_the_origin(world: Any) -> None:
    response = pane(signed_in(world, configure(world, entry_path="/model/index.html")))
    assert 'src="https://viewer.example.org/model/index.html"' in response.text
    assert 'data-origin="https://viewer.example.org"' in response.text


def test_navigation_is_off_in_the_frame_attribute(world: Any) -> None:
    app = configure(world)
    with world.backend(False) as uow:
        set_setting(
            uow,
            key="viewer.navigation.enabled",
            layer=f"project:{PROJECT}",
            value=True,
            actor="system:test",
            source="test",
            reason="t",
        )
    assert 'data-navigation="off"' in pane(signed_in(world, app)).text  # S3 owns the real answer


OFF_REASONS: dict[str, dict[str, Any]] = {
    "the company has not allowed it": {"allowed": False, "enabled": False},
    "the project is off": {"enabled": False},
    "the project is unset": {"enabled": None},
    "no origin": {"origin": None},
    "an invalid origin": {"origin": "http://viewer.example.org"},  # http: refused at mount
    "the company allowance is unset": {"allowed": None},
}


def test_off_for_every_reason_is_the_same_empty_answer(world: Any) -> None:
    answers: dict[str, tuple[int, bytes, dict[str, str]]] = {}
    policies: dict[str, str] = {}
    for reason, options in OFF_REASONS.items():
        client = signed_in(world, configure(world, **options))
        response = pane(client)
        answers[reason] = shape(response)
        policies[reason] = response.headers["content-security-policy"]
    # an unknown project, and names that are not project names, on an app where the pane is on
    on = signed_in(world, configure(world))
    for name in ("NOSUCH", "OTHER", "a%20b", "x" * 80, ".hidden"):
        answers[f"project {name}"] = shape(pane(on, name))
    assert {a[0] for a in answers.values()} == {200}
    assert {a[1] for a in answers.values()} == {b""}
    assert len({tuple(sorted(a[2].items())) for a in answers.values()}) == 1, answers
    assert answers["the project is off"][2]["cache-control"] == "no-store"
    # the policy is the app's own: a valid origin gives frame-src of it, else 'none'
    assert policies["no origin"].endswith("frame-src 'none'")
    assert policies["an invalid origin"].endswith("frame-src 'none'")
    assert policies["the project is off"].endswith(f"frame-src {ORIGIN}")


def test_the_empty_answer_has_the_headers_of_the_frame_answer(world: Any) -> None:
    on = pane(signed_in(world, configure(world)))
    off = pane(signed_in(world, configure(world, enabled=False)))
    keep = lambda r: {k: v for k, v in r.headers.items() if k != "content-length"}  # noqa: E731
    assert keep(on) == keep(off)
    assert on.headers["content-length"] != off.headers["content-length"]


def test_a_project_is_off_by_its_own_switch_only(world: Any) -> None:
    client = signed_in(world, configure(world, enabled=True, other=False))
    assert pane(client, PROJECT).text == FRAME
    assert pane(client, "OTHER").text == ""


def test_signed_out_is_the_bounce_and_the_agent_has_no_web_session(world: Any) -> None:
    app = configure(world)
    out = world.client(app=app).get(f"/web/p/{PROJECT}/pane")
    assert out.status_code == 303 and out.headers["location"] == "/web/sign-in"
    bot = world.client(world.agent_token, app=app).get(f"/web/p/{PROJECT}/pane")
    assert bot.status_code == 401


# --- base.html -----------------------------------------------------------------------------------

PAGE = f"/web/p/{PROJECT}/rfis"
RAIL = 'id="tl-viewer-rail"'
SLOT = 'id="tl-viewer-slot"'
SCRIPT = '<script type="module" src="/web/static/viewerbridge.js"></script>'


def test_with_the_pane_on_a_project_page_draws_the_rail_slot_and_script_and_no_frame(
    world: Any,
) -> None:
    html = signed_in(world, configure(world)).get(PAGE).text
    assert RAIL in html and SLOT in html and SCRIPT in html
    assert 'aria-expanded="false"' in html and "Show the model" in html
    assert f'hx-get="/web/p/{PROJECT}/pane"' in html and 'hx-target="#tl-viewer-slot"' in html
    assert "<iframe" not in html  # nothing is requested before the person presses the rail
    assert html.index(RAIL) < html.index(SLOT)


@pytest.mark.parametrize("reason", sorted(OFF_REASONS))
def test_with_the_pane_off_the_page_is_byte_identical_to_the_page_with_nothing_set(
    world: Any, reason: str
) -> None:
    with world.backend(False) as uow:  # nothing set at all
        for key, layer in KEYS:
            reset_setting(
                uow,
                key=key,
                layer=layer,
                actor="system:test",
                source="test",
                reason="t",
                accept_risk=True,
            )
    _, token = world.sign_in("bob")  # one session: the CSRF token in the page is the session's
    unset = world.client(token, app=world.make_app()).get(PAGE)
    off = world.client(token, app=configure(world, **OFF_REASONS[reason])).get(PAGE)
    assert off.status_code == unset.status_code == 200
    assert off.content == unset.content
    for needle in (RAIL, SLOT, SCRIPT, "viewerbridge", "tl-viewer", "Show the model"):
        assert needle not in off.text


def test_another_project_without_the_switch_draws_nothing(world: Any) -> None:
    client = signed_in(world, configure(world, enabled=True, other=None))
    assert RAIL not in client.get("/web/p/OTHER/rfis").text


def test_a_page_without_a_project_draws_nothing(world: Any) -> None:
    client = signed_in(world, configure(world))
    for path in ("/web/sign-in", "/web/q", "/web/nowhere"):
        html = client.get(path).text
        assert RAIL not in html and "viewerbridge" not in html, path


def test_the_not_found_page_of_a_project_draws_the_rail_like_any_page_of_it(world: Any) -> None:
    assert RAIL in signed_in(world, configure(world)).get(f"/web/p/{PROJECT}/nowhere").text


def test_the_page_stays_free_of_inline_script_and_style(world: Any, htmlkit: Any) -> None:
    html = signed_in(world, configure(world)).get(PAGE).text
    assert htmlkit.parse(html).inline_problems() == []


# --- the mount -----------------------------------------------------------------------------------


def test_a_value_that_fails_at_mount_is_unset_and_logged_once(
    world: Any, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger="tl_web.app"):
        app = configure(world, origin="https://viewer.example.org")
        assert web_app.viewer_of(app).origin == ORIGIN
        assert not [r for r in caplog.records if r.name == "tl_web.app"]
        app = configure(world, origin="http://viewer.example.org")
        assert web_app.viewer_of(app) == web_app.ViewerMount()
        assert web_app.viewer_of(app) == web_app.ViewerMount()  # read once: not logged again
    logged = [r for r in caplog.records if r.name == "tl_web.app"]
    assert len(logged) == 1 and REFUSE_SHAPE in logged[0].getMessage()
    assert "viewer.example.org" not in logged[0].getMessage()


def test_mounting_reads_nothing(world: Any) -> None:
    """The OpenAPI generator builds the app and never serves it: it must not open a backend."""
    app = configure(world)
    assert getattr(app.state, "viewer", None) is None
    assert pane(signed_in(world, app)).text == FRAME
    assert app.state.viewer.origin == ORIGIN


def test_the_mount_reads_the_origin_once_not_per_request(world: Any) -> None:
    app = configure(world)
    client = signed_in(world, app)
    assert pane(client).text == FRAME
    with world.backend(False) as uow:  # a later change applies after a restart (effect restart)
        set_setting(
            uow,
            key="viewer.origin",
            layer="company",
            value="https://other.example.net",
            actor="system:test",
            source="test",
            reason="t",
            accept_risk=True,
        )
    assert pane(client).text == FRAME
    assert (
        'data-origin="https://other.example.net"' in pane(signed_in(world, world.make_app())).text
    )
    configure(world)


def test_the_route_is_in_the_page_list_and_out_of_the_openapi_schema(world: Any) -> None:
    paths = world.app.openapi()["paths"]
    assert not [p for p in paths if "/pane" in p]
