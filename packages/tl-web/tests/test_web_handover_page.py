"""The hand-over script and the record page's "Attach a model view" button (P2-MOD3-T5).

The pane is on through ``configure`` and off through ``configure(enabled=False)`` or the personal
switch of ``test_pane_off.py``; helpers are loaded by path (pytest runs in importlib mode).
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any

import pytest


def _load(name: str) -> Any:
    path = Path(__file__).with_name(name)
    spec = importlib.util.spec_from_file_location(name.replace(".", "_"), path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_h = _load("test_pane.py")
_off = _load("test_pane_off.py")
configure, signed_in, PROJECT = _h.configure, _h.signed_in, _h.PROJECT

HANDOVER = '<script type="module" src="/web/static/handover.js"></script>'
VIEWER = '<script type="module" src="/web/static/viewerbridge.js"></script>'
BUTTON = re.compile(r'<button type="button" class="tl-btn" id="rec-attach-view"[^>]*>')
ATTACH_BLOCK = re.compile(r'<p class="tl-attach">.*?</p>', re.S)
STATUS = '<span id="rec-attach-status" role="status" aria-live="polite"></span>'
HANDOVER_JS = Path(__file__).resolve().parents[1] / "src/tl_web/static/handover.js"


def record_url(world: Any) -> str:
    return f"/web/p/{PROJECT}/records/{world.ids['open_rfi']}"


def test_pane_on_record_page_has_the_tag_once_after_the_bridge_and_the_button(world: Any) -> None:
    html = signed_in(world, configure(world)).get(record_url(world)).text
    assert html.count(HANDOVER) == 1
    assert html.index(VIEWER) < html.index(HANDOVER)
    assert html.count('id="rec-attach-view"') == 1
    assert html.count(STATUS) == 1


def test_the_button_carries_the_route_of_its_own_record(world: Any) -> None:
    html = signed_in(world, configure(world)).get(record_url(world)).text
    rid = world.ids["open_rfi"]
    expected = f"/web/p/{PROJECT}/records/{rid}/attach-view"
    assert re.findall(r'data-attach-url="([^"]*)"', html) == [expected]
    assert BUTTON.search(html) is not None


def test_a_log_page_has_the_tag_and_no_button(world: Any) -> None:
    html = signed_in(world, configure(world)).get(f"/web/p/{PROJECT}/rfis").text
    assert html.count(HANDOVER) == 1
    assert "rec-attach-view" not in html


def test_the_markup_of_the_button_has_no_inline_script_and_no_onclick(world: Any) -> None:
    html = signed_in(world, configure(world)).get(record_url(world)).text
    block = ATTACH_BLOCK.search(html)
    assert block is not None
    assert "onclick" not in block.group(0)
    assert "<script" not in block.group(0)
    assert "<script>" not in html
    assert "onclick=" not in html


@pytest.mark.parametrize("state", ["project off", "personal off"])
def test_pane_off_has_neither_the_script_nor_the_button(world: Any, state: str) -> None:
    if state == "project off":
        app = configure(world, enabled=False)
    else:
        app = configure(world)
        _off.personal_off(world)
    response = signed_in(world, app).get(record_url(world))
    assert response.status_code == 200
    assert b"handover.js" not in response.content
    assert b"rec-attach-view" not in response.content
    assert b"rec-attach-status" not in response.content


def test_the_script_has_no_innerhtml_and_no_eval() -> None:
    source = HANDOVER_JS.read_text(encoding="utf-8")
    assert "innerHTML" not in source
    assert re.search(r"\beval\s*\(", source) is None
