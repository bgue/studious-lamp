"""The work order log page: ``GET /web/p/{project}/work-orders`` (P2-VP1-S1).

The columns, cells, panel and summary are the terminal's own functions (``work_order_text``); the
rows are what ``WebReadClient.list_work_orders`` gives the viewer (the JSON route's rows), so the
work order of a hidden requisition is not among them and not in the count. A row opens the generic
record page. No row action, no screenshot.
"""

from __future__ import annotations

from typing import Any

import pytest
from tl_web import present, routers
from tl_web.log import LOGS

P = "/web/p/P123"
PAGE = f"{P}/work-orders"
KEPT = ("Number", "State")


@pytest.fixture(scope="module")
def rw(req_world_ro: Any) -> Any:
    return req_world_ro


def labels_for(w: Any, name: str) -> Any:
    return present.load_labels(present.as_client(w.reads(name)), "project:P123")


def listed(w: Any, name: str) -> list[Any]:
    return list(w.reads(name).list_work_orders("P123").rows)


def test_the_page_is_mounted_and_registered() -> None:
    import tl_web.pages.work_orders as work_orders

    assert any(r is work_orders.router for r in routers.page_routers())
    assert LOGS["work-orders"].SLUG == "work-orders"


def test_seven_regions_in_order_and_the_first_columns(rw: Any, htmlkit: Any) -> None:
    page = rw.world.web("bob").client.get(PAGE)
    assert page.status_code == 200
    doc = htmlkit.parse(page.text)
    assert doc.regions() == list(htmlkit.LOG_REGIONS)
    assert [h for h in doc.headers("log-table") if h in KEPT] == list(KEPT)


@pytest.mark.parametrize("reader", ["bob", "ctl"])
def test_the_rows_are_the_terminals_cells_for_what_the_reader_may_read(
    rw: Any, htmlkit: Any, reader: str
) -> None:
    w = rw.world
    doc = htmlkit.parse(w.web(reader).client.get(PAGE).text)
    rows = listed(w, reader)
    labels = labels_for(w, reader)
    full = [present.work_order_text.wo_cells(row, labels) for row in rows]
    assert [r.get("data-number") for r in doc.log_rows()] == [row.key for row in rows]
    assert doc.rows("log-table") == htmlkit.project_cells(
        doc.headers("log-table"), present.work_order_text.WO_COLUMNS, full
    )
    sent = w.api(reader).get("/projects/P123/work-orders").json()
    assert [r["key"] for r in sent["rows"]] == [row.key for row in rows]


def test_the_work_order_of_a_hidden_requisition_is_not_a_row_and_not_in_the_count(
    rw: Any, htmlkit: Any
) -> None:
    w = rw.world
    bob = htmlkit.parse(w.web("bob").client.get(PAGE).text)
    ctl = htmlkit.parse(w.web("ctl").client.get(PAGE).text)
    assert [r.get("data-number") for r in bob.log_rows()] == [rw.wo["approved"]]
    assert [r.get("data-number") for r in ctl.log_rows()] == [rw.wo["approved"], rw.wo["hidden"]]
    assert bob.status() == "1 work order" and ctl.status() == "2 work orders"
    assert rw.wo["hidden"] not in w.web("bob").client.get(PAGE).text


def test_the_status_line_is_the_work_order_summary(rw: Any, htmlkit: Any) -> None:
    rows = listed(rw.world, "ctl")
    labels = labels_for(rw.world, "ctl")
    got = htmlkit.parse(rw.world.web("ctl").client.get(PAGE).text).status()
    want = present.work_order_text.wo_summary(len(rows), len(rows), labels=labels)
    assert got == present.web_summary(want)


def test_the_panel_is_the_work_order_page_as_html(rw: Any, htmlkit: Any) -> None:
    w = rw.world
    key = rw.wo["approved"]
    page = present.work_order_text.wo_page(
        w.reads("bob").get_work_order("P123", key),
        labels_for(w, "bob"),
        technical=False,
        panel=True,
    )
    panel = w.web("bob").client.get(f"{PAGE}/panel/{key}")
    assert panel.status_code == 200
    got = htmlkit.parse(panel.text)
    assert got.pre() == ""
    root = got.by_id("log-panel") or got.root
    assert htmlkit.missing_facts(root, page) == []
    assert root.find("h2", class_="tl-page-id").text() == page.identity
    assert [h.text() for h in root.find_all("h3")] == [sec.heading for sec in page.sections]
    for region in ("log-crumb", "log-actions", "log-status"):
        node = got.by_id(region)
        assert node is not None and node.get("hx-swap-oob") == "true", region
    assert f"{key}: " in got.region_text("log-crumb")


def test_a_row_opens_the_record_page_and_has_no_action(rw: Any, htmlkit: Any) -> None:
    doc = htmlkit.parse(rw.world.web("bob").client.get(PAGE).text)
    assert doc.buttons() == []
    assert [r.get("data-open") for r in doc.log_rows()] == [f"{P}/records/{rw.wo_id['approved']}"]


def test_state_narrows_and_any_other_value_is_absent(rw: Any, htmlkit: Any) -> None:
    web = rw.world.web("ctl").client

    def keys(**query: str) -> tuple[list[str], str]:
        doc = htmlkit.parse(web.get(PAGE, params=query).text)
        return [r.get("data-number") for r in doc.log_rows()], doc.status()

    both = [rw.wo["approved"], rw.wo["hidden"]]
    assert keys() == (both, "2 work orders")
    assert keys(state="Open") == (both, "2 of 2 work orders, state Open")
    for bad in ({"state": "Nope"}, {"state": "open"}, {"state": ""}, {"kind": "labor"}):
        assert keys(**bad) == (both, "2 work orders"), bad


def test_an_empty_project_says_so(rw: Any, htmlkit: Any) -> None:
    doc = htmlkit.parse(rw.world.web("bob").client.get("/web/p/EMPTY/work-orders").text)
    assert doc.log_rows() == [] and doc.status() == "0 work orders"
    assert "No items." in doc.region_text("log-table")
    assert "Nothing here." in doc.region_text("log-panel")


def test_a_missing_or_hidden_panel_is_the_one_404_page(rw: Any) -> None:
    bob = rw.world.web("bob").client
    reference = bob.get(f"{PAGE}/panel/P123-WO-9999")
    assert reference.status_code == 404
    assert bob.get(f"{PAGE}/panel/{rw.wo['hidden']}").content == reference.content
    assert bob.get("/web/nowhere").content == reference.content


def test_the_agent_is_401_and_no_cookie_is_the_sign_in_redirect(rw: Any) -> None:
    assert rw.world.web("bot").client.get(PAGE).status_code == 401
    answer = rw.world.client().get(PAGE)
    assert answer.status_code == 303 and answer.headers["location"].startswith("/web/sign-in")


@pytest.mark.parametrize("name", ["bad%20project", "x" * 80])
def test_a_bad_project_name_is_the_404_page(rw: Any, name: str) -> None:
    bob = rw.world.web("bob").client
    assert bob.get(f"/web/p/{name}/work-orders").content == bob.get("/web/nowhere").content


def test_the_record_page_of_a_work_order_for_a_reader_who_may_and_one_who_may_not(
    rw: Any, htmlkit: Any
) -> None:
    w = rw.world
    bob, ctl = w.web("bob").client, w.web("ctl").client
    shown = htmlkit.parse(ctl.get(f"{P}/records/{rw.wo_id['hidden']}").text)
    assert rw.wo["hidden"] in shown.visible_text()
    never = bob.get(f"{P}/records/01J00000000000000000000000")
    hidden = bob.get(f"{P}/records/{rw.wo_id['hidden']}")
    assert hidden.status_code == 404 and hidden.content == never.content
