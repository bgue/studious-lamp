"""The weekly plans on the web: ``GET /web/p/{project}/weeks`` (P2-WEB B-T03).

The weekly-plan log of the terminal, in the log standard of ``tl_web.log``: the columns and cells
come from ``tl_web.present`` (the terminal's ``weekly_text``). The rows are the plans the viewer may
read, the latest week first. The panel is the week in text: its PPC line, the week, then each
commitment of the week the viewer may read (a commitment whose IWP the viewer may not read is left
out by the read, and the panel says so). No row action yet: the week acts come with B-S2, and
``week_form`` and ``week_act`` below stay stubs until then.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import Depends, Request, Response

from tl_web import csrf, present
from tl_web.log import WebLog, register
from tl_web.webroute import not_found_page, web_router

if TYPE_CHECKING:
    from collections.abc import Sequence

    from tl_mod_awp import week_views

    from tl_web.log import WebAction

router = web_router()

ROW_LIMIT = 520  # the most plans one list asks for (the route's own maximum)


class WeekWebLog(WebLog["week_views.WeekRow"]):
    LOG_NAME = "Weekly plans"
    LABEL_TYPES = ("awp.IWP",)
    HIDE_FORBIDDEN = True
    _summary = ""

    def columns(self) -> tuple[str, ...]:
        return present.weekly_text.WEEK_COLUMNS

    def load_rows(self) -> list[week_views.WeekRow]:
        listed = list(self.client.list_weekly_plans(self.project, limit=ROW_LIMIT))
        count = len(listed)
        self._summary = f"{count} weekly plan" + ("" if count == 1 else "s")
        return listed

    def row_key(self, row: week_views.WeekRow) -> str:
        return row.id

    def row_record(self, row: week_views.WeekRow) -> tuple[str, str]:
        return (row.week, f"Week {row.week}")

    def row_cells(self, row: week_views.WeekRow) -> tuple[str, ...]:
        return present.weekly_text.week_cells(row)

    def panel_text(self, row: week_views.WeekRow | None) -> list[str]:
        assert row is not None  # the log asks for a panel of a selected row only
        detail = self.client.get_weekly_plan(self.project, row.week)
        blocks = [
            present.weekly_text.commitment_summary(detail),
            present.weekly_text.plan_panel(detail),
            *(
                present.weekly_text.commitment_panel(c, labels=self.labels)
                for c in detail.commitments
            ),
        ]
        return [line for block in blocks for line in block.splitlines()]

    def actions_for(self, row: week_views.WeekRow) -> Sequence[WebAction]:
        return []  # no row action yet: the week acts are B-S2's

    def summary_text(self) -> str:
        return self._summary


register("weeks", WeekWebLog)


@router.get("/p/{project}/weeks")
def weeks_page(
    request: Request, project: str, q: str = "", sel: str = "", mode: str = ""
) -> Response:
    return WeekWebLog.page(request, project, q=q, sel=sel, mode=mode)


@router.get("/p/{project}/weeks/{week}/do/{command}/form")
def week_form(request: Request, project: str, week: str, command: str) -> Response:
    return not_found_page(request)  # stub: B-S2 replaces it


@router.post("/p/{project}/weeks/{week}/do/{command}", dependencies=[Depends(csrf.verify)])
def week_act(request: Request, project: str, week: str, command: str) -> Response:
    return not_found_page(request)  # stub: B-S2 replaces it
