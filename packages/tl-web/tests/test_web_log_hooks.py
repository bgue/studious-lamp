"""The two log hooks (``WebLog.HIDE_FORBIDDEN`` and ``panel_links``) and the page clock seam.

Run on the requisition log, the one log the web has. ``vic`` is a user whom a test refuses the
``requisitions.view`` word (``holds_word``), so the log's first read is a ``ForbiddenError``.
"""

from __future__ import annotations

from typing import Any

import pytest
from tl_core.auth import module_roles
from tl_web.pages.requisitions import RequisitionWebLog

P = "/web/p/P123"
PAGE = f"{P}/requisitions"


def refuse_the_word(monkeypatch: pytest.MonkeyPatch, actor: str) -> None:
    """``actor`` holds no module word it could derive from its account roles."""
    real = module_roles.holds_word

    def without_word(conn: Any, holder: Any, **kwargs: Any) -> bool:
        return False if holder.actor == actor else real(conn, holder, **kwargs)

    monkeypatch.setattr(module_roles, "holds_word", without_word)


def test_without_the_flag_a_refused_reader_keeps_the_403(
    req_world_ro: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    rw = req_world_ro
    refuse_the_word(monkeypatch, "user:vic")
    assert RequisitionWebLog.HIDE_FORBIDDEN is False
    vic = rw.world.web("vic").client
    assert vic.get(PAGE).status_code == 403
    assert vic.get(f"{PAGE}/panel/{rw.req['approved']}").status_code == 403


def test_with_the_flag_a_refused_reader_gets_the_one_404_page(
    req_world_ro: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    rw = req_world_ro
    refuse_the_word(monkeypatch, "user:vic")
    monkeypatch.setattr(RequisitionWebLog, "HIDE_FORBIDDEN", True)
    vic = rw.world.web("vic").client
    unknown = vic.get("/web/nowhere")
    assert unknown.status_code == 404
    page = vic.get(PAGE)
    assert page.status_code == 404 and page.content == unknown.content
    panel = vic.get(f"{PAGE}/panel/{rw.req['approved']}")
    assert panel.status_code == 404 and panel.content == unknown.content


def test_a_patched_panel_link_shows_escaped_with_no_id(
    req_world_ro: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    rw = req_world_ro
    bob = rw.world.web("bob").client
    plain = bob.get(f"{PAGE}/panel/{rw.req['approved']}").text
    assert "tl-links" not in plain  # the default is no links

    def links(self: Any, row: Any) -> list[tuple[str, str]]:
        return [("/web/x?a=1&b=2", "Open <b>it</b>")]

    monkeypatch.setattr(RequisitionWebLog, "panel_links", links)
    panel = bob.get(f"{PAGE}/panel/{rw.req['approved']}").text
    assert (
        '<p class="tl-links"><a class="tl-btn" href="/web/x?a=1&amp;b=2">'
        "Open &lt;b&gt;it&lt;/b&gt;</a> </p>"
    ) in panel
    assert "<b>it</b>" not in panel
    link = panel[panel.index('<a class="tl-btn"') :]
    assert "id=" not in link[: link.index("</a>")]
