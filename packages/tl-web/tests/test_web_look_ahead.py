"""The look-ahead page (P2-WEB B-T08).

The awp world (``build_week_world`` of ``tl_testkit.awp.progress_world``) has two issued IWPs, one
of them restricted. A schedule ``MAIN`` is published from the demo's first XER file, its activity
``A1230`` is linked to the open IWP and ``A1240`` to the restricted one. A schedule ``DRAFT`` is
defined and never published. The rows are what ``WebReadClient`` gives the viewer, the panel is the
text of ``weekly_text``. No date is compared with the clock: the window starts at the snapshot's
data date, and the dates on the page are fixed data of the world.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from unittest import mock

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core import modules as tl_modules
from tl_core.modules import ConfidentialSource
from tl_mod_schedule.testing import BASE as SCHEDULE_BASE
from tl_mod_schedule.testing import ScheduleWorld
from tl_testkit.awp import awp_world
from tl_testkit.awp.progress_world import build_week_world
from tl_web import present, routers
from tl_web.log import LOGS
from tl_web.reads import WebReadClient
from tl_xer.synth import make_xer, week_pair

P = "/web/p/P123"
PAGE = f"{P}/look-ahead"
CLASS_TABLE = "p2web_b8_class"
OPEN_ACTIVITY = "A1230"  # linked to the open IWP
RESTRICTED_ACTIVITY = "A1240"  # linked to the restricted IWP
LOOSE_ACTIVITY = "A1150"  # in the window, no IWP is linked to it


@dataclass
class LookWeb:
    world: Any
    iwp: dict[str, str] = field(default_factory=dict)  # ok, restricted -> record id
    number: dict[str, str] = field(default_factory=dict)  # ok, restricted -> the IWP's number


@pytest.fixture(scope="module")
def look(
    world: Any, tmp_path_factory: pytest.TempPathFactory, monkeypatch_module: pytest.MonkeyPatch
) -> LookWeb:
    """The awp world, the schedules and the restricted IWP's class (read last)."""
    aw = awp_world.World(world.target)
    aw.people()  # ada, vera, uma, sue
    aw.editions()
    ww = build_week_world(aw)
    out = LookWeb(world)
    out.iwp["ok"] = ww.issued()
    out.iwp["restricted"] = ww.issued()
    for name, record in out.iwp.items():
        out.number[name] = str(
            aw.rows("SELECT key FROM cur_core_record WHERE id = :i", i=record)[0]["key"]
        )
    saved = dict(SCHEDULE_BASE)
    try:
        SCHEDULE_BASE["actor"] = "user:sue"
        sw = ScheduleWorld(world.target, tmp_path_factory.mktemp("look-ahead-objects"))
        sw.define()
        first, _ = week_pair()
        sw.publish(sw.upload(make_xer(first)))
        sw.link(out.iwp["ok"], OPEN_ACTIVITY)
        sw.link(out.iwp["restricted"], RESTRICTED_ACTIVITY)
        sw.define("DRAFT", name="Draft schedule")  # defined, never published
    finally:
        SCHEDULE_BASE.clear()
        SCHEDULE_BASE.update(saved)
    with open_uow(world.target) as uow:
        conn = uow.conn()
        conn.execute(text(f"CREATE TABLE {CLASS_TABLE} (id TEXT PRIMARY KEY, cls TEXT)"))
        for name, record in out.iwp.items():
            cls = "restricted" if name == "restricted" else "internal"
            conn.execute(
                text(f"INSERT INTO {CLASS_TABLE} (id, cls) VALUES (:i, :c)"),
                {"i": record, "c": cls},
            )
    source = ConfidentialSource(
        record_types=frozenset({"awp.IWP"}),
        table=CLASS_TABLE,
        id_column="id",
        class_column="cls",
    )
    original = tl_modules.confidential_sources
    monkeypatch_module.setattr(cf, "confidential_sources", lambda: [*original(), source])
    return out


def lines_of(look: LookWeb, who: str, weeks: int = 4) -> list[Any]:
    """The look-ahead lines ``who`` may read, as the page builds them."""
    body = look.world.reads(who).get_awp_look_ahead("P123", "MAIN", weeks=weeks)
    return present.weekly_text.look_ahead_lines(body)


def line_of(look: LookWeb, who: str, key: str, weeks: int = 4) -> Any:
    [line] = [x for x in lines_of(look, who, weeks) if present.weekly_text.line_key(x) == key]
    return line


def test_the_page_is_mounted_and_registered() -> None:
    import tl_web.pages.look_ahead as look_ahead

    assert any(r is look_ahead.router for r in routers.page_routers())
    assert LOGS["look-ahead"].SLUG == "look-ahead"


def test_seven_regions_the_summary_and_the_look_ahead_columns(look: LookWeb, htmlkit: Any) -> None:
    page = look.world.web("bob").client.get(PAGE)
    assert page.status_code == 200
    doc = htmlkit.parse(page.text)
    assert doc.regions() == list(htmlkit.LOG_REGIONS)
    assert doc.status().startswith("4 weeks, ")
    assert doc.status().endswith(
        " · schedule MAIN · schedules and activities carry no confidentiality class"
    )
    assert doc.headers("log-table")[0] == "Activity"


@pytest.mark.parametrize("reader", ["bob", "ctl"])
def test_the_rows_are_the_activities_and_their_iwps_with_the_terminals_cells(
    look: LookWeb, htmlkit: Any, reader: str
) -> None:
    page = look.world.web(reader).client.get(PAGE).text
    assert "2026-08-24 08:00" in page and "2026-08-24T08:00" not in page
    doc = htmlkit.parse(page)
    lines = lines_of(look, reader)
    keys = [present.weekly_text.line_key(line) for line in lines]
    assert [r.get("data-number") for r in doc.log_rows()] == keys
    full = [present.weekly_text.look_ahead_cells(line) for line in lines]
    assert doc.rows("log-table") == htmlkit.project_cells(
        doc.headers("log-table"), present.weekly_text.LOOK_AHEAD_COLUMNS, full
    )


def test_a_linked_activity_is_a_row_with_its_iwp_number_and_an_open_link(
    look: LookWeb, htmlkit: Any
) -> None:
    doc = htmlkit.parse(look.world.web("bob").client.get(PAGE).text)
    key = f"{OPEN_ACTIVITY}/{look.number['ok']}"
    [row] = [r for r in doc.log_rows() if r.get("data-number") == key]
    assert look.number["ok"] in row.text()
    assert row.get("data-open") == f"/web/p/P123/records/{look.iwp['ok']}"


def test_an_activity_with_no_iwp_is_one_row_with_no_open_link(look: LookWeb, htmlkit: Any) -> None:
    bob = look.world.web("bob").client
    doc = htmlkit.parse(bob.get(PAGE).text)
    [row] = [r for r in doc.log_rows() if r.get("data-number") == LOOSE_ACTIVITY]
    assert row.get("data-open") == ""
    panel = bob.get(f"{PAGE}/panel/{LOOSE_ACTIVITY}")
    assert panel.status_code == 200
    assert 'id="log-open"' not in panel.text


def test_a_restricted_iwp_is_absent_for_a_plain_reader_and_its_activity_stays(
    look: LookWeb, htmlkit: Any
) -> None:
    bob = look.world.web("bob").client
    plain = bob.get(PAGE)
    assert look.number["restricted"] not in plain.text
    assert look.number["ok"] in plain.text
    full = htmlkit.parse(look.world.web("ctl").client.get(PAGE).text)
    assert f"{RESTRICTED_ACTIVITY}/{look.number['restricted']}" in [
        r.get("data-number") for r in full.log_rows()
    ]
    assert RESTRICTED_ACTIVITY in [
        r.get("data-number") for r in htmlkit.parse(plain.text).log_rows()
    ]


@pytest.mark.parametrize("raw", ["0", "27", "x", "", "-1", "9" * 5000])
def test_a_weeks_value_outside_one_to_26_or_not_digits_gives_four(
    look: LookWeb, htmlkit: Any, raw: str
) -> None:
    doc = htmlkit.parse(look.world.web("bob").client.get(f"{PAGE}?weeks={raw}").text)
    assert doc.status().startswith("4 weeks, ")
    [four] = [a for a in doc.root.find_all("a") if a.text() == "4 weeks"]
    assert four.get("aria-current") == "true"


def test_a_weeks_value_in_range_is_the_window_and_its_link_is_current(
    look: LookWeb, htmlkit: Any
) -> None:
    doc = htmlkit.parse(look.world.web("bob").client.get(f"{PAGE}?weeks=8").text)
    assert doc.status().startswith("8 weeks, ")
    [eight] = [a for a in doc.root.find_all("a") if a.text() == "8 weeks"]
    assert eight.get("aria-current") == "true"
    keys = [present.weekly_text.line_key(x) for x in lines_of(look, "bob", weeks=8)]
    assert [r.get("data-number") for r in doc.log_rows()] == keys


def test_the_links_keep_the_schedule_and_pick_the_weeks(look: LookWeb, htmlkit: Any) -> None:
    doc = htmlkit.parse(look.world.web("bob").client.get(f"{PAGE}?weeks=8").text)
    hrefs = [href for href, _ in doc.links()]
    assert f"{PAGE}?schedule=MAIN&weeks=26" in hrefs
    assert f"{PAGE}?schedule=MAIN&weeks=4" in hrefs
    assert f"{PAGE}?schedule=MAIN&weeks=8" in hrefs


def test_an_unknown_schedule_and_an_unpublished_one_are_the_one_404(look: LookWeb) -> None:
    bob = look.world.web("bob").client
    unknown = bob.get(f"{PAGE}?schedule=NOPE")
    draft = bob.get(f"{PAGE}?schedule=DRAFT")
    assert unknown.status_code == draft.status_code == 404
    assert unknown.content == draft.content
    assert bob.get(f"{PAGE}?schedule=MAIN").status_code == 200


def test_no_published_schedule_says_so(look: LookWeb, htmlkit: Any) -> None:
    bob = look.world.web("bob").client
    with mock.patch.object(WebReadClient, "list_schedules", return_value=[]):
        page = bob.get(PAGE)
    assert page.status_code == 200
    doc = htmlkit.parse(page.text)
    assert doc.status() == present.weekly_text.NO_SCHEDULE
    assert doc.log_rows() == []


def test_the_panel_url_keeps_the_schedule_and_the_weeks_and_answers(
    look: LookWeb, htmlkit: Any
) -> None:
    bob = look.world.web("bob").client
    key = f"{OPEN_ACTIVITY}/{look.number['ok']}"
    doc = htmlkit.parse(bob.get(f"{PAGE}?schedule=MAIN&weeks=8").text)
    [row] = [r for r in doc.log_rows() if r.get("data-number") == key]
    url = row.get("hx-get")
    assert url.startswith(f"{PAGE}/panel/") and url.endswith("?schedule=MAIN&weeks=8")
    panel = bob.get(url)
    assert panel.status_code == 200
    expected = present.weekly_text.look_ahead_panel(line_of(look, "bob", key, weeks=8))
    assert expected in htmlkit.parse(panel.text).pre()


def test_no_button_in_the_panel_or_the_action_bar(look: LookWeb, htmlkit: Any) -> None:
    bob = look.world.web("bob").client
    doc = htmlkit.parse(bob.get(PAGE).text)
    for ident in ("log-panel", "log-actions"):
        region = doc.by_id(ident)
        assert region is not None, ident
        assert region.find_all("button") == [], ident
    partial = bob.get(f"{PAGE}/panel/{OPEN_ACTIVITY}/{look.number['ok']}")
    assert "<button" not in partial.text
