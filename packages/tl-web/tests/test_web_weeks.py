"""The weekly plans page: ``GET /web/p/{project}/weeks`` (P2-WEB B-T03, read only).

The week world (``build_week_world`` of ``tl_testkit.awp.progress_world``) is made on the module's
ledger: a closed week with two commitments (one of a restricted IWP) and an open week after it.
The rows are what ``WebReadClient.list_weekly_plans`` gives the viewer, the panel is the text of
``weekly_text``. No date is compared with the clock: the weeks are fixed data of the world.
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
from tl_core.auth.errors import ForbiddenError
from tl_core.modules import ConfidentialSource
from tl_testkit.awp import awp_world
from tl_testkit.awp.progress_world import build_week_world
from tl_web import present, routers
from tl_web.log import LOGS
from tl_web.reads import WebReadClient

P = "/web/p/P123"
PAGE = f"{P}/weeks"
CLOSED = "2026-W44"
OPEN = "2026-W46"
CLASS_TABLE = "p2web_b3_class"
UNKNOWN = "2026-W01"


@dataclass
class WeekWeb:
    world: Any
    plan: dict[str, str] = field(default_factory=dict)  # closed, open -> record id
    iwp: dict[str, str] = field(default_factory=dict)  # ok, restricted -> record id
    iwp_key: dict[str, str] = field(default_factory=dict)  # -> the IWP's number


@pytest.fixture(scope="module")
def wk(world: Any, monkeypatch_module: pytest.MonkeyPatch) -> WeekWeb:
    """The week world on the module's ledger, and the restricted IWP's class (read last)."""
    aw = awp_world.World(world.target)
    aw.people()  # ada, vera, uma, sue
    aw.editions()
    ww = build_week_world(aw)
    out = WeekWeb(world)
    out.iwp["ok"] = ww.issued()
    out.iwp["restricted"] = ww.issued()
    out.plan["closed"] = ww.open("2026-10-26")
    ww.commit(out.plan["closed"], out.iwp["ok"], hours="40.0")
    ww.commit(out.plan["closed"], out.iwp["restricted"], hours="16.0")
    ww.outcome(out.plan["closed"], out.iwp["ok"], "done")
    ww.outcome(out.plan["closed"], out.iwp["restricted"], "done")
    ww.close(out.plan["closed"])
    out.plan["open"] = ww.open("2026-11-09")
    for name, record in out.iwp.items():
        out.iwp_key[name] = str(
            aw.rows("SELECT key FROM cur_core_record WHERE id = :i", i=record)[0]["key"]
        )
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


def test_the_page_is_mounted_and_registered() -> None:
    import tl_web.pages.weeks as weeks

    assert any(r is weeks.router for r in routers.page_routers())
    assert LOGS["weeks"].SLUG == "weeks"


def test_seven_regions_and_the_week_columns(wk: WeekWeb, htmlkit: Any) -> None:
    page = wk.world.web("bob").client.get(PAGE)
    assert page.status_code == 200
    doc = htmlkit.parse(page.text)
    assert doc.regions() == list(htmlkit.LOG_REGIONS)
    assert doc.headers("log-table") == list(present.weekly_text.WEEK_COLUMNS)
    assert doc.status() == "2 weekly plans"


@pytest.mark.parametrize("reader", ["bob", "ctl"])
def test_the_rows_are_latest_first_with_the_terminals_cells(
    wk: WeekWeb, htmlkit: Any, reader: str
) -> None:
    w = wk.world
    doc = htmlkit.parse(w.web(reader).client.get(PAGE).text)
    listed = list(w.reads(reader).list_weekly_plans("P123", limit=520))
    assert [row.week for row in listed] == [OPEN, CLOSED]
    assert [r.get("data-number") for r in doc.log_rows()] == [OPEN, CLOSED]
    full = [present.weekly_text.week_cells(row) for row in listed]
    assert doc.rows("log-table") == htmlkit.project_cells(
        doc.headers("log-table"), present.weekly_text.WEEK_COLUMNS, full
    )


def test_the_panel_of_a_closed_week_reads_its_ppc_and_an_open_one_reads_no_ppc(
    wk: WeekWeb, htmlkit: Any
) -> None:
    bob = wk.world.web("bob").client
    reader = wk.world.reads("bob")
    closed = htmlkit.parse(bob.get(f"{PAGE}/panel/{CLOSED}").text)
    opened = htmlkit.parse(bob.get(f"{PAGE}/panel/{OPEN}").text)
    summary = present.weekly_text.commitment_summary(reader.get_weekly_plan("P123", CLOSED))
    assert summary in closed.pre()
    assert "PPC 100.0%" in summary
    open_summary = present.weekly_text.commitment_summary(reader.get_weekly_plan("P123", OPEN))
    assert open_summary.endswith("PPC —")
    assert open_summary in opened.pre()


def test_a_restricted_iwp_is_absent_from_a_plain_readers_panel_and_count(
    wk: WeekWeb, htmlkit: Any
) -> None:
    bob = wk.world.web("bob").client
    ctl = wk.world.web("ctl").client
    plain = htmlkit.parse(bob.get(f"{PAGE}/panel/{CLOSED}").text).pre()
    full = htmlkit.parse(ctl.get(f"{PAGE}/panel/{CLOSED}").text).pre()
    assert wk.iwp_key["restricted"] not in plain
    assert wk.iwp_key["ok"] in plain
    assert wk.iwp_key["restricted"] in full
    assert "· 1 commitment ·" in plain and "· 2 commitments ·" in full
    assert "some commitments not shown" in plain
    assert "some commitments not shown" not in full


def test_an_unknown_week_and_a_reader_without_the_view_word_get_the_same_404(wk: WeekWeb) -> None:
    """A reader the read refuses (``ForbiddenError``: no view word) gets the page of an unknown
    week, and no read of the week's rows or detail is answered to that reader."""
    bob = wk.world.web("bob").client
    unknown = bob.get(f"{PAGE}/panel/{UNKNOWN}")
    assert unknown.status_code == 404
    assert bob.get(f"{PAGE}/panel/{CLOSED}").status_code == 200
    refused = mock.Mock(side_effect=ForbiddenError("no view word"))
    with (
        mock.patch.object(WebReadClient, "list_weekly_plans", refused),
        mock.patch.object(WebReadClient, "get_weekly_plan", refused),
    ):
        panel = bob.get(f"{PAGE}/panel/{CLOSED}")
        listing = bob.get(PAGE)
    assert panel.status_code == listing.status_code == 404
    assert panel.content == listing.content == unknown.content


def test_a_closed_week_has_no_button_in_the_panel_or_the_action_bar(
    wk: WeekWeb, htmlkit: Any
) -> None:
    """The buttons of an open week are the week acts (``test_web_weeks_acts.py``)."""
    bob = wk.world.web("bob").client
    partial = bob.get(f"{PAGE}/panel/{CLOSED}")
    assert partial.status_code == 200
    doc = htmlkit.parse(partial.text)
    bar = doc.by_id("log-actions")
    assert bar is not None and bar.find_all("button") == []
    assert "<button" not in partial.text
    page = htmlkit.parse(bob.get(PAGE).text)
    panel = page.by_id("log-panel")
    assert panel is not None and panel.find_all("button") == []
    assert page.root.find_all("button", **{"data-command": "OpenWeeklyPlan"}) == []
