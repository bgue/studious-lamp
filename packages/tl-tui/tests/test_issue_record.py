"""An issue in the terminal's record view (P2-QUAL Q3b): its status is shown once, in Details, and
no ``—`` stands for the workflow status it does not have. The screen and the panel of a log draw
the same rows."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

import pytest
from textual.app import App, ComposeResult
from textual.pilot import Pilot
from textual.widgets import Static
from tl_core.services.errors import RecordNotFoundError
from tl_testkit.tui.fakes import SCOPE, FakeClient
from tl_testkit.tui.helpers import run_pilot
from tl_tui.details import details_for, rows_page
from tl_tui.display import DisplayMode, Labels
from tl_tui.layout import render
from tl_tui.record_text import header_parts
from tl_tui.widgets.record_view import RecordView

KEY = "P123-NCR-0001"
ISSUE: dict[str, Any] = {
    "id": "01J0ISSUE", "key": KEY, "title": "Cracked slab", "type": "quality.Issue",
    "scope": SCOPE, "status": None, "version": 2, "voided": False, "conformance": "ok",
    "description": None, "effective_schema_hash": None,
    "created_at": "2026-10-09T09:00:00Z", "updated_at": "2026-10-09T09:00:00Z",
}  # fmt: skip


class IssueClient(FakeClient):
    may_view = True

    def get_record(self, scope: str, key: str) -> Any:
        return dict(ISSUE)

    def get_register_record(
        self, project: str, slug: str, key: str, *, sections: bool = True
    ) -> Any:
        assert (project, slug, key) == ("P123", "issues", KEY)
        if not self.may_view:
            raise RecordNotFoundError("no record with that id")
        return SimpleNamespace(row={"issue_status": "Open"})


def issue_client() -> IssueClient:
    return cast("IssueClient", IssueClient.with_valve_example())


def shown(mode: DisplayMode, client: IssueClient, *, panel: bool) -> list[str]:
    rows = details_for(client, "P123", dict(ISSUE), Labels(), mode)
    page = rows_page(rows, technical=mode.technical, panel=panel)
    return render(page, identity=False).plain.splitlines()


@pytest.mark.parametrize("technical", [False, True])
@pytest.mark.parametrize("panel", [False, True])
def test_the_rows_of_an_issue_name_its_status_once(technical: bool, panel: bool) -> None:
    mode = DisplayMode()
    mode.technical = technical
    lines = shown(mode, issue_client(), panel=panel)
    status = [x.split() for x in lines if x.startswith("Status")]
    assert status == [["Status", "Open"]]
    assert header_parts(dict(ISSUE), technical=technical).status == ""


def test_a_reader_without_the_register_sees_no_status_rather_than_a_dash() -> None:
    client = issue_client()
    client.may_view = False
    assert not [x for x in shown(DisplayMode(), client, panel=False) if x.startswith("Status")]


def test_another_record_keeps_its_status_in_the_header() -> None:
    assert header_parts({**ISSUE, "type": "core.Record"}, technical=False).status == "—"


class Host(App[None]):
    def __init__(self) -> None:
        super().__init__()
        self.client = issue_client()
        self.display_mode = DisplayMode()

    def compose(self) -> ComposeResult:
        yield RecordView(self.client, SCOPE, KEY, id="record")


def test_the_header_of_the_record_view_starts_with_no_dash() -> None:
    app = Host()

    async def scenario(pilot: Pilot[Any]) -> None:
        await pilot.pause()
        header = str(app.query_one("#rv-header", Static).render()).splitlines()
        assert header == [f"{KEY} · Cracked slab", "✓ ok"]

    run_pilot(app, scenario, size=(120, 40))
