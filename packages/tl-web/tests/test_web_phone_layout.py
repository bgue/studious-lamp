"""The phone layout of the log standard (A-T05): under 600px a log reads as cards.

Three checks. Every ``<td>`` of every log page carries a ``data-label`` equal to the head of its
column (the CSS prints it before the value). The viewer and models templates never write the log
classes, so the phone rules cannot reach them. Every selector of the one ``max-width: 599px`` block
in ``tl.css`` holds one of the five log classes (``tl-log``, ``tl-today``, ``tl-home``,
``tl-links``, ``tl-record``), and a hidden column (``.tl-drop``) is still hidden by that block.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import tl_web
from tl_web import routers
from tl_web.log import LOGS

P = "/web/p/P123"
TEMPLATES = Path(tl_web.__file__).parent / "templates"
CSS = Path(tl_web.__file__).parent / "static" / "tl.css"
PHONE = "@media (max-width: 599px)"
LOG_CLASS = re.compile(r"\.tl-(log|today|home|links|record)\b")


def phone_block(css: str) -> str:
    """The body of the one ``max-width: 599px`` block, between its braces."""
    assert css.count(PHONE) == 1, "tl.css must hold exactly one 599px block"
    start = css.index("{", css.index(PHONE)) + 1
    depth = 1
    for at in range(start, len(css)):
        depth += {"{": 1, "}": -1}.get(css[at], 0)
        if depth == 0:
            return css[start:at]
    raise AssertionError("the 599px block is not closed")


def test_every_cell_of_every_log_page_has_its_column_head_as_data_label(
    world: Any, htmlkit: Any
) -> None:
    routers.page_routers()  # imports every page module, so every log is registered
    bob = world.web("bob").client
    checked = 0
    # readiness answers one IWP (``?number=``) and has no list page; its test file builds that IWP
    for slug in sorted(set(LOGS) - {"readiness"}):
        response = bob.get(f"{P}/{slug}")
        assert response.status_code == 200, slug
        doc = htmlkit.parse(response.text)
        heads = doc.headers("log-table")
        for row in doc.log_rows():
            cells = row.find_all("td")
            assert [td.get("data-label") for td in cells] == heads, slug
            checked += 1
    assert checked >= 4  # the seeded logs have rows; an empty check proves nothing


def test_the_viewer_and_models_templates_hold_no_log_class() -> None:
    for name in ("viewer.html", "models.html"):
        assert "tl-log" not in (TEMPLATES / name).read_text(encoding="utf-8"), name


def test_each_selector_of_the_phone_block_holds_a_log_class() -> None:
    body = phone_block(CSS.read_text(encoding="utf-8"))
    selectors = [
        sel.strip() for head in re.findall(r"([^{}]+)\{[^{}]*\}", body) for sel in head.split(",")
    ]
    assert len(selectors) >= 10
    for sel in selectors:
        assert LOG_CLASS.search(sel), sel


def test_a_hidden_column_stays_hidden_in_the_phone_block() -> None:
    body = phone_block(CSS.read_text(encoding="utf-8"))
    assert re.search(r"\.tl-log \.tl-table \.tl-drop\s*\{\s*display:\s*none;?\s*\}", body)


def test_the_navigation_links_are_44px_high_in_the_phone_block() -> None:
    body = phone_block(CSS.read_text(encoding="utf-8"))
    tall = [
        sel.strip()
        for head, rules in re.findall(r"([^{}]+)\{([^{}]*)\}", body)
        if "min-height: 44px" in rules and "display: inline-flex" in rules
        for sel in head.split(",")
    ]
    assert {".tl-today a", ".tl-home a", ".tl-links a", ".tl-log #registers a"} <= set(tall)
    registers = (TEMPLATES / "registers.html").read_text(encoding="utf-8")
    assert '<ul id="registers" class="tl-links">' in registers
