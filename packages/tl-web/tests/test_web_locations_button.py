"""The "View in model" button of the Locations tab, pane on (P2-MOD2-T06b).

The pane is on through ``configure`` (``test_pane.py``); the hits and the fake locator are T06a's
fixtures, loaded by path (pytest runs in importlib mode, so a test module cannot import a sibling).
The off state is ``test_pane_off.py``'s (d).
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any

import pytest
from tl_core.auth import module_roles
from tl_mod_models.notice import EXTERNAL_NOTICE


def _load(name: str) -> Any:
    path = Path(__file__).with_name(name)
    spec = importlib.util.spec_from_file_location(name.replace(".", "_"), path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_h = _load("test_pane.py")
_t = _load("test_web_record_locations.py")
configure, signed_in, PROJECT = _h.configure, _h.signed_in, _h.PROJECT
serve, on_fake = _t.serve, _t.on_fake
NOT_TO_YOU = _t.NOT_TO_YOU
placed = _t.placed  # module-scoped fixtures of T06a, re-exported for this module

TAB = f"/web/p/{PROJECT}/records/{{}}?tab=locations"
SCRIPT = '<script type="module" src="/web/static/locations.js"></script>'
BUTTON = re.compile(
    r'<button type="button" data-open-fragment data-fragment="([^"]*)">View in model</button>'
)
ROW = re.compile(r"<tr>.*?</tr>", re.S)
SCRIPT_TAG = re.compile(r"<script\b[^>]*>")


@pytest.fixture
def held(world: Any, placed: Any) -> Any:
    """Five hits on ``open_rfi``, the record bob reads; the locator is on."""
    with serve({world.ids["open_rfi"]: list(placed.hits.values())}):
        yield


def tab(world: Any, key: str = "open_rfi") -> str:
    return TAB.format(world.ids[key])


# --- the button, pane on ------------------------------------------------------------------------


def test_each_model_row_has_one_button_and_the_drawing_has_none(
    world: Any, placed: Any, on_fake: None, held: None
) -> None:
    html = signed_in(world, configure(world)).get(tab(world)).text
    fragments = sorted(BUTTON.findall(html))
    # bob reads open, external and the escaped-label model; the secret one is hidden,
    # and the drawing has no button
    expected = sorted(
        [
            f"tlf:1/m/{placed.open_model}@~",
            f"tlf:1/m/{placed.external}@~",
            f"tlf:1/m/{placed.open_model}@~",
        ]
    )
    assert fragments == expected
    assert html.count("View in model") == 3
    assert html.count('id="loc-status"') == 1
    assert html.count(SCRIPT) == 1


def test_the_fragment_attribute_holds_only_the_fragment_and_no_markup(
    world: Any, on_fake: None, held: None
) -> None:
    html = signed_in(world, configure(world)).get(tab(world)).text
    assert "<b>x</b>" not in html  # the label is text in the cell (T06a), never in an attribute
    for value in BUTTON.findall(html):
        assert re.fullmatch(r"tlf:1/m/[A-Za-z0-9_~@.\-]+", value), value


def test_the_page_has_no_inline_script_and_no_onclick(
    world: Any, on_fake: None, held: None
) -> None:
    html = signed_in(world, configure(world)).get(tab(world)).text
    tags = SCRIPT_TAG.findall(html)
    assert tags and all(" src=" in tag for tag in tags), tags
    assert "onclick" not in html and "<script>" not in html


def test_locations_js_is_served_as_javascript_and_uses_no_forbidden_calls(world: Any) -> None:
    response = world.web("bob").client.get("/web/static/locations.js")
    assert response.status_code == 200
    assert "javascript" in response.headers["content-type"]
    for banned in ("innerHTML", "eval(", "fetch("):
        assert banned not in response.text, banned


def test_an_external_model_row_keeps_its_notice_with_the_button(
    world: Any, on_fake: None, held: None
) -> None:
    html = signed_in(world, configure(world)).get(tab(world)).text
    outside = [row for row in ROW.findall(html) if "Outside" in row]
    assert len(outside) == 1
    assert 'class="tl-notice"' in outside[0] and EXTERNAL_NOTICE.split()[0] in outside[0]
    assert BUTTON.search(outside[0]) is not None


def test_pane_on_but_no_models_word_draws_no_rows_and_no_button(
    world: Any, on_fake: None, held: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = module_roles._derived  # pyright: ignore[reportPrivateUsage]

    def derived(table: Any, holder: Any, module: str) -> Any:
        return frozenset() if holder.actor == "user:bob" else real(table, holder, module)

    monkeypatch.setattr(module_roles, "_derived", derived)
    html = signed_in(world, configure(world)).get(tab(world)).text
    assert NOT_TO_YOU in html
    for needle in ("data-open-fragment", "loc-status", "locations.js", "View in model"):
        assert needle not in html, needle
