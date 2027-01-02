"""The Commercial register page: ``GET /web/p/{project}/commercial`` (P2-WEB B-T04).

The columns, cells, panel and summary are the terminal's (``commercial_text``); the rows are what
``WebReadClient.list_commercial`` gives the viewer, so a notice the viewer may not read is not among
them, not in the count, not in a link, and its panel is the one 404 page. No button on the page.
"""

from __future__ import annotations

from typing import Any

from tl_web import present
from tl_web.log import LOGS

P = "/web/p/P123"
BASE = f"{P}/commercial"
NAMES = present.commercial_text.COMMERCIAL_COLUMNS
KEPT = ("Number", "Subject", "State")


def expected_cells(w: Any, name: str, **filters: bool) -> list[tuple[str, ...]]:
    reads = w.reads(name)
    lines = reads.list_commercial("P123", limit=5000, **filters).lines
    labels = present.load_labels(
        present.as_client(reads), "project:P123", ("correspondence.Correspondence",)
    )
    return [
        present.commercial_text.commercial_cells(line, labels, technical=False) for line in lines
    ]


def expected_status(w: Any, name: str, **filters: bool) -> str:
    found = w.reads(name).list_commercial("P123", limit=5000, **filters)
    text = present.commercial_text.commercial_summary(
        found,
        only_open=filters.get("only_open", False),
        time_bars_only=filters.get("time_bars_only", False),
    )
    return present.web_summary(text + f" | as of {found.as_of}")


def test_the_page_is_registered_and_answers(world: Any) -> None:
    log = LOGS.get("commercial")
    assert log is not None and log.SLUG == "commercial"
    assert world.web("ctl").client.get(BASE).status_code == 200


def test_the_columns_and_cells_of_a_controller_equal_commercial_cells(
    world: Any, htmlkit: Any
) -> None:
    doc = htmlkit.parse(world.web("ctl").client.get(BASE).text)
    assert doc.regions() == list(htmlkit.LOG_REGIONS)
    assert doc.headers("log-table")[:3] == list(KEPT)
    full = expected_cells(world, "ctl")
    assert len(doc.log_rows()) == len(full) >= 1
    assert doc.rows("log-table") == htmlkit.project_cells(doc.headers("log-table"), NAMES, full)


def test_the_status_line_is_the_summary_of_the_register_as_of_its_day(
    world: Any, htmlkit: Any
) -> None:
    doc = htmlkit.parse(world.web("ctl").client.get(BASE).text)
    assert doc.status() == expected_status(world, "ctl")
    assert "as of" in doc.status() and "of the newest 5000" not in doc.status()


def test_a_plain_reader_gets_no_row_no_value_and_no_count_of_the_notice(
    world: Any, htmlkit: Any
) -> None:
    number = world.numbers["commercial"]
    assert number in [line.number for line in world.reads("ctl").list_commercial("P123").lines]
    bob = world.web("bob").client
    page = bob.get(BASE)
    assert page.status_code == 200
    assert number not in page.text and world.ids["commercial"] not in page.text
    doc = htmlkit.parse(page.text)
    assert number not in [r.get("data-number") for r in doc.log_rows()]
    assert doc.status() == expected_status(world, "bob")
    assert doc.status() != expected_status(world, "ctl")  # the count is the viewer's own


def test_the_agent_gets_no_row_and_no_panel_of_the_notice(world: Any) -> None:
    """An agent's token behind the cookie is refused by the web (401): no row, no value."""
    number = world.numbers["commercial"]
    bot = world.web("bot").client
    page = bot.get(BASE)
    assert page.status_code == 401 and number not in page.text
    panel = bot.get(f"{BASE}/panel/{number}")
    assert panel.status_code == 401 and number not in panel.text


def test_a_plain_readers_panel_of_the_notice_is_the_unknown_numbers_404(world: Any) -> None:
    number = world.numbers["commercial"]
    bob = world.web("bob").client
    hidden = bob.get(f"{BASE}/panel/{number}")
    unknown = bob.get(f"{BASE}/panel/P123-EW-9999")
    assert hidden.status_code == 404 and hidden.content == unknown.content


def test_the_panel_of_the_notice_is_the_commercial_page_for_a_controller(
    world: Any, htmlkit: Any
) -> None:
    number = world.numbers["commercial"]
    reader = world.reads("ctl")
    view = reader.get_commercial("P123", number)
    page = present.commercial_text.commercial_page(
        view,
        present.load_labels(
            present.as_client(reader), "project:P123", ("correspondence.Correspondence",)
        ),
        technical=False,
        client=present.as_client(reader),
    )
    panel = world.web("ctl").client.get(f"{BASE}/panel/{number}")
    assert panel.status_code == 200
    assert htmlkit.missing_facts(htmlkit.parse(panel.text).root, page) == []


def test_the_open_filter_keeps_the_open_notices_only(world: Any, htmlkit: Any) -> None:
    ctl = world.web("ctl").client
    found = htmlkit.parse(ctl.get(BASE, params={"open": "true"}).text)
    assert [r.get("data-number") for r in found.log_rows()] == [
        line.number
        for line in world.reads("ctl").list_commercial("P123", only_open=True, limit=5000).lines
    ]
    assert found.status() == expected_status(world, "ctl", only_open=True)
    assert "filter: open" in found.status()


def test_the_bars_filter_keeps_the_notices_with_a_time_bar_only(world: Any, htmlkit: Any) -> None:
    ctl = world.web("ctl").client
    found = htmlkit.parse(ctl.get(BASE, params={"bars": "true"}).text)
    assert [r.get("data-number") for r in found.log_rows()] == [
        line.number
        for line in world.reads("ctl")
        .list_commercial("P123", time_bars_only=True, limit=5000)
        .lines
    ]
    assert found.status() == expected_status(world, "ctl", time_bars_only=True)
    assert "filter: time bars" in found.status()


def test_a_filter_with_any_other_value_is_absent(world: Any, htmlkit: Any) -> None:
    ctl = world.web("ctl").client
    plain = htmlkit.parse(ctl.get(BASE).text)
    other = htmlkit.parse(ctl.get(BASE, params={"open": "yes", "bars": "1"}).text)
    assert other.status() == plain.status()
    assert [r.get("data-number") for r in other.log_rows()] == [
        r.get("data-number") for r in plain.log_rows()
    ]


def test_the_page_has_no_button_in_the_panel_or_the_actions(world: Any, htmlkit: Any) -> None:
    def buttons(doc: Any) -> list[Any]:
        found = [n for n in doc.all() if n.tag == "button"]
        return [n for n in found if n.within("log-panel") or n.within("log-actions")]

    for name in ("ctl", "boss"):
        doc = htmlkit.parse(world.web(name).client.get(BASE).text)
        assert doc.by_id("log-actions") is not None and doc.by_id("log-panel") is not None
        assert buttons(doc) == []
    panel = htmlkit.parse(
        world.web("ctl").client.get(f"{BASE}/panel/{world.numbers['commercial']}").text
    )
    assert [n for n in panel.all() if n.tag == "button"] == []  # the fragment is the panel


def test_the_open_link_is_the_selected_rows_record(world: Any, htmlkit: Any) -> None:
    ctl = world.web("ctl").client
    number = world.numbers["commercial"]
    line = next(
        row
        for row in world.reads("ctl").list_commercial("P123", limit=5000).lines
        if row.number == number
    )
    doc = htmlkit.parse(ctl.get(BASE, params={"sel": number}).text)
    selected = [r for r in doc.log_rows() if r.get("aria-selected") == "true"]
    assert [r.get("data-number") for r in selected] == [number]
    assert selected[0].get("data-open") == f"/web/p/P123/records/{line.id}"
    assert f"/web/p/P123/records/{line.id}" in [href for href, _ in doc.links("log-actions")]
