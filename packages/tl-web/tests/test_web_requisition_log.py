"""The requisition log page: ``GET /web/p/{project}/requisitions`` (P2-VP1-S1).

The columns, cells, panel and summary are the terminal's own functions (``requisition_text``); the
rows are what ``WebReadClient.list_requisitions`` gives the viewer (the JSON route's rows), so a
hidden requisition is not among them and not in the count. A row opens the generic record page,
which is the one 404 page for a reader who may not read the record. No row action, no screenshot.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tl_core import confidentiality as cf
from tl_core import modules as tl_modules
from tl_testkit.requisitions import req_world as req_world_module
from tl_testkit.requisitions.fulfil_world import FLANGE, Yard
from tl_web import present, routers
from tl_web.log import LOGS

P = "/web/p/P123"
PAGE = f"{P}/requisitions"
KEPT = ("Number", "Subject", "State")


@pytest.fixture(scope="module")
def rw(req_world_ro: Any) -> Any:
    return req_world_ro


def labels_for(w: Any, name: str) -> Any:
    return present.load_labels(present.as_client(w.reads(name)), "project:P123")


def listed(w: Any, name: str) -> list[Any]:
    return list(w.reads(name).list_requisitions("P123").rows)


def test_the_page_is_mounted_and_registered() -> None:
    import tl_web.pages.requisitions as requisitions

    assert any(r is requisitions.router for r in routers.page_routers())
    assert LOGS["requisitions"].SLUG == "requisitions"


def test_seven_regions_in_order_and_the_columns_start_number_subject_state(
    rw: Any, htmlkit: Any
) -> None:
    page = rw.world.web("bob").client.get(PAGE)
    assert page.status_code == 200
    doc = htmlkit.parse(page.text)
    assert doc.regions() == list(htmlkit.LOG_REGIONS)
    assert doc.headers("log-table")[:3] == list(KEPT)


@pytest.mark.parametrize("reader", ["bob", "ctl"])
def test_the_rows_are_the_terminals_cells_for_what_the_reader_may_read(
    rw: Any, htmlkit: Any, reader: str
) -> None:
    w = rw.world
    doc = htmlkit.parse(w.web(reader).client.get(PAGE).text)
    rows = listed(w, reader)
    labels = labels_for(w, reader)
    full = [present.requisition_text.req_cells(row, labels) for row in rows]
    assert [r.get("data-number") for r in doc.log_rows()] == [row.key for row in rows]
    assert doc.rows("log-table") == htmlkit.project_cells(
        doc.headers("log-table"), present.requisition_text.REQ_COLUMNS, full
    )
    # the same columns as the JSON route's rows: keys equal
    sent = w.api(reader).get("/projects/P123/requisitions").json()
    assert [r["key"] for r in sent["rows"]] == [row.key for row in rows]


def test_a_hidden_requisition_is_not_a_row_and_not_in_the_count(rw: Any, htmlkit: Any) -> None:
    w = rw.world
    bob = htmlkit.parse(w.web("bob").client.get(PAGE).text)
    ctl = htmlkit.parse(w.web("ctl").client.get(PAGE).text)
    assert rw.req["hidden"] not in [r.get("data-number") for r in bob.log_rows()]
    assert rw.req["hidden"] in [r.get("data-number") for r in ctl.log_rows()]
    assert bob.status() == "2 requisitions" and ctl.status() == "3 requisitions"
    assert rw.marks["hidden"] not in w.web("bob").client.get(PAGE).text


def test_the_status_line_is_the_requisition_summary(rw: Any, htmlkit: Any) -> None:
    rows = listed(rw.world, "bob")
    got = htmlkit.parse(rw.world.web("bob").client.get(PAGE).text).status()
    assert got == present.web_summary(present.requisition_text.req_summary(len(rows), len(rows)))


def test_the_state_cell_holds_a_toned_badge(rw: Any, htmlkit: Any) -> None:
    doc = htmlkit.parse(rw.world.web("bob").client.get(PAGE).text)
    state = doc.headers("log-table").index("State")
    for row in doc.log_rows():
        badge = row.find_all("td")[state].find("span")
        assert badge is not None and badge.get("class").startswith("tl-badge tl-")


def test_the_panel_is_the_requisition_page_as_html(rw: Any, htmlkit: Any) -> None:
    w = rw.world
    key = rw.req["approved"]
    reader = w.reads("bob")
    page = present.requisition_text.req_page(
        reader.get_requisition("P123", key), labels_for(w, "bob"), technical=False, panel=True
    )
    panel = w.web("bob").client.get(f"{PAGE}/panel/{key}")
    assert panel.status_code == 200
    got = htmlkit.parse(panel.text)
    assert got.pre() == ""  # no terminal text: the page is HTML
    root = got.by_id("log-panel") or got.root
    assert htmlkit.missing_facts(root, page) == []
    assert root.find("h2", class_="tl-page-id").text() == page.identity
    assert [h.text() for h in root.find_all("h3")] == [sec.heading for sec in page.sections]
    assert "Work order" in [h.text() for h in root.find_all("h3")]
    assert rw.wo["approved"] in panel.text  # the work order of the requisition
    for region in ("log-crumb", "log-actions", "log-status"):
        node = got.by_id(region)
        assert node is not None and node.get("hx-swap-oob") == "true", region
    assert f"{key}: " in got.region_text("log-crumb")


def test_the_first_row_is_selected_and_the_panel_shows_it(rw: Any, htmlkit: Any) -> None:
    doc = htmlkit.parse(rw.world.web("bob").client.get(PAGE).text)
    assert [r.get("aria-selected") for r in doc.log_rows()].count("true") == 1
    first = doc.log_rows()[0].get("data-number")
    assert first in doc.region_text("log-panel")
    chosen = htmlkit.parse(
        rw.world.web("bob").client.get(PAGE, params={"sel": rw.req["approved"]}).text
    )
    assert rw.req["approved"] in chosen.region_text("log-panel")


def test_a_row_opens_the_record_page_and_has_no_action(rw: Any, htmlkit: Any) -> None:
    doc = htmlkit.parse(rw.world.web("bob").client.get(PAGE).text)
    assert doc.buttons() == []
    assert [r.get("data-open") for r in doc.log_rows()] == [
        f"{P}/records/{rw.req_id['open']}",
        f"{P}/records/{rw.req_id['approved']}",
    ]
    bar = doc.by_id("log-actions")
    assert bar is not None and bar.find("a", id="log-open") is not None


def test_kind_and_state_narrow_and_any_other_value_is_absent(rw: Any, htmlkit: Any) -> None:
    web = rw.world.web("bob").client

    def keys(**query: str) -> tuple[list[str], str]:
        doc = htmlkit.parse(web.get(PAGE, params=query).text)
        return [r.get("data-number") for r in doc.log_rows()], doc.status()

    everything = [rw.req["open"], rw.req["approved"]]
    assert keys() == (everything, "2 requisitions")
    assert keys(kind="labor") == (everything, "2 of 2 requisitions, kind labour")
    assert keys(kind="material") == ([], "0 of 2 requisitions, kind material")
    assert keys(state="Approved") == ([rw.req["approved"]], "1 of 2 requisitions, state Approved")
    assert keys(state="Requested") == ([rw.req["open"]], "1 of 2 requisitions, state Requested")
    both = keys(kind="labor", state="Requested")
    assert both == ([rw.req["open"]], "1 of 2 requisitions, kind labour, state Requested")
    for bad in ({"kind": "labour"}, {"kind": "nope"}, {"state": "Nope"}, {"state": "approved"},
                {"kind": "", "state": ""}):  # fmt: skip
        assert keys(**bad) == (everything, "2 requisitions"), bad


def test_the_filter_works_on_the_rows(rw: Any, htmlkit: Any) -> None:
    doc = htmlkit.parse(rw.world.web("bob").client.get(PAGE, params={"q": "apprreq"}).text)
    assert [r.get("data-number") for r in doc.log_rows()] == [rw.req["approved"]]


def test_an_empty_project_says_so(rw: Any, htmlkit: Any) -> None:
    page = rw.world.web("bob").client.get("/web/p/EMPTY/requisitions")
    assert page.status_code == 200
    doc = htmlkit.parse(page.text)
    assert doc.log_rows() == [] and doc.status() == "0 requisitions"
    assert "No items." in doc.region_text("log-table")
    assert "Nothing here." in doc.region_text("log-panel")
    assert doc.regions() == list(htmlkit.LOG_REGIONS)


def test_a_missing_or_hidden_panel_is_the_one_404_page(rw: Any) -> None:
    bob = rw.world.web("bob").client
    reference = bob.get(f"{PAGE}/panel/P123-REQ-LAB-9999")
    assert reference.status_code == 404
    assert bob.get(f"{PAGE}/panel/{rw.req['hidden']}").content == reference.content
    assert bob.get("/web/nowhere").content == reference.content


def test_technical_mode_is_a_notice_for_a_non_admin_and_the_ids_for_an_admin(
    rw: Any, htmlkit: Any
) -> None:
    assert (
        htmlkit.parse(
            rw.world.web("bob").client.get(PAGE, params={"mode": "technical"}).text
        ).status()
        == present.REFUSAL
    )
    boss = rw.world.web("boss").client
    key = rw.req["open"]
    plain = htmlkit.parse(boss.get(f"{PAGE}/panel/{key}").text)
    technical = htmlkit.parse(boss.get(f"{PAGE}/panel/{key}", params={"mode": "technical"}).text)
    assert "Technical" not in [h.text() for h in plain.all() if h.tag == "h3"]
    assert "Technical" in [h.text() for h in technical.all() if h.tag == "h3"]
    assert [n.text() for n in technical.all() if n.tag == "dd" and n.text() == rw.req_id["open"]]


def test_the_agent_is_401_and_no_cookie_is_the_sign_in_redirect(rw: Any) -> None:
    assert rw.world.web("bot").client.get(PAGE).status_code == 401
    answer = rw.world.client().get(PAGE)
    assert answer.status_code == 303 and answer.headers["location"].startswith("/web/sign-in")


@pytest.mark.parametrize("name", ["bad%20project", "x" * 80])
def test_a_bad_project_name_is_the_404_page(rw: Any, name: str) -> None:
    bob = rw.world.web("bob").client
    assert bob.get(f"/web/p/{name}/requisitions").content == bob.get("/web/nowhere").content


def test_the_record_page_of_a_requisition_and_of_a_work_order(rw: Any, htmlkit: Any) -> None:
    web = rw.world.web("bob").client
    page = htmlkit.parse(web.get(f"{P}/records/{rw.req_id['open']}").text)
    assert rw.req["open"] in page.visible_text() and "Labour requisition" in page.visible_text()
    assert page.regions(htmlkit.RECORD_REGIONS) == list(htmlkit.RECORD_REGIONS)
    wo = htmlkit.parse(web.get(f"{P}/records/{rw.wo_id['approved']}").text)
    assert rw.wo["approved"] in wo.visible_text() and "Work order" in wo.visible_text()
    # the details tab is not empty: the generic rows say the type, so no details module is added
    assert "Summary" in page.visible_text() and "Type" in page.visible_text()


def test_the_record_page_of_a_hidden_requisition_is_the_404_page_for_a_reader_who_may_not(
    rw: Any,
) -> None:
    w = rw.world
    bob, ctl = w.web("bob").client, w.web("ctl").client
    never = bob.get(f"{P}/records/01J00000000000000000000000")
    for record in (rw.req_id["hidden"], rw.wo_id["hidden"]):
        assert bob.get(f"{P}/records/{record}").status_code == 404
        assert bob.get(f"{P}/records/{record}").content == never.content
        assert ctl.get(f"{P}/records/{record}").status_code == 200


def test_the_panel_shows_the_fulfilment_lines(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    htmlkit: Any,
    tmp_path: Path,
) -> None:
    # the module's read-only world leaves its class source on until the module ends; a new world
    # has no table for it, so the real sources are put back before the new one is built
    monkeypatch.setattr(cf, "confidential_sources", tl_modules.confidential_sources)
    fresh_world = request.getfixturevalue("fresh_world")
    reqs = req_world_module.World(fresh_world.target)
    reqs.people()
    reqs.editions()
    yard = Yard(reqs, tmp_path / "objects")
    lot = yard.lot("6")
    rid = yard.approved((FLANGE, "8"))
    yard.fulfil(rid)
    key = reqs.rows("SELECT key FROM cur_core_record WHERE id = :i", i=rid)[0]["key"]
    panel = fresh_world.web("uma").client.get(f"{PAGE}/panel/{key}")
    assert panel.status_code == 200
    doc = htmlkit.parse(panel.text)
    root = doc.by_id("log-panel") or doc.root
    headings = [h.text() for h in root.find_all("h3")]
    assert headings == ["Detail", "Fulfilment", "Picks", "Work order"]
    shown = htmlkit.visible(root)
    for fact in (FLANGE, yard.mat.lot_key(lot), "LA", "Shortage"):
        assert fact in shown, fact
    assert "lines_json" not in panel.text and "Lines json" not in panel.text
