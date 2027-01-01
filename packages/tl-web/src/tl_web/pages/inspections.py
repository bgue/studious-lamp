"""The inspection log on the web: ``GET /web/p/{project}/inspections`` (P2-WEB A-T03).

The web twin of the terminal's inspection log (``tl_tui.widgets.inspection_log``), in the log
standard of ``tl_web.log``: the columns, cells, panel and summary come from ``tl_web.present`` (the
terminal's own functions, ``tl_tui.inspection_text``). The rows are what ``list_inspections`` gives
the viewer, so a hidden inspection is not among them and not in the count. ``?state=`` (a state of
an inspection), ``?mine=true`` (the viewer's own) and ``?day=today`` (Scheduled, scheduled on or
before the site's today, overdue ones too) narrow the list; any other value means absent. The panel
is the inspection's page (``inspection_page``, panel form). "Record result" is offered only when the
server offers ``RecordInspectionResult``. No "new" button: planning is not on this page in A.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from fastapi import Request, Response
from tl_api.routes.route import site_today

from tl_web import present
from tl_web.log import WebLog, register
from tl_web.webroute import web_router

if TYPE_CHECKING:
    from collections.abc import Sequence

    from tl_mod_quality.insp_views import InspectionDetail, InspectionRow

    from tl_web.log import WebAction

router = web_router()

STATES = present.inspection_text.STATES
LIMIT = 500
CUT = " · first 500 shown"
#: The day filter runs after the cut, so a due one can be past it.
CUT_TODAY = " · more than 500 scheduled, some due may be missing"
RECORD = "RecordInspectionResult"
RECORD_LABEL = "Record result"


def listed(
    client: Any,
    project: str,
    *,
    actor: str,
    mine: bool,
    today: str | None,
    state: str | None = None,
) -> tuple[list[InspectionRow], bool]:
    """The rows of the log and whether the list was cut at ``LIMIT``. ``mine`` takes the viewer's
    own (the inspector is ``actor``). With ``today`` (an ISO day) the list is the Scheduled ones
    scheduled on or before that day; the ``state`` of the page is not used then."""
    if today is not None:
        state = "Scheduled"
    page = client.list_inspections(
        project, state=state, inspector=actor if mine else None, limit=LIMIT
    )
    rows = list(page.rows)
    if today is not None:
        rows = [r for r in rows if r.scheduled_for and str(r.scheduled_for)[:10] <= today]
    return rows, page.total > len(page.rows)


class InspectionWebLog(WebLog["InspectionRow"]):
    LOG_NAME = "Inspections"
    HIDE_FORBIDDEN = True  # a reader without the word gets the one 404 page, not a 403

    def __init__(self, request: Request, project: str, *, technical: bool = False) -> None:
        super().__init__(request, project, technical=technical)
        self._summary = ""
        self._cut = False
        self._details: dict[str, InspectionDetail] = {}

    def columns(self) -> tuple[str, ...]:
        return present.inspection_text.INSPECTION_COLUMNS

    def drop_order(self) -> tuple[str, ...]:
        return present.inspection_text.INSPECTION_DROP

    def kept_query(self) -> dict[str, str]:
        params = self.request.query_params
        kept = {"mine": "true"} if params.get("mine") == "true" else {}
        if params.get("day") == "today":
            return kept | {"day": "today"}
        state = params.get("state", "")
        return kept | ({"state": state} if state in STATES else {})

    def load_rows(self) -> list[InspectionRow]:
        kept = self.kept_query()
        state = kept.get("state")
        ctx = self.request.app.state.ctx
        today = site_today(ctx, self.project).isoformat() if "day" in kept else None
        rows, self._cut = listed(
            self.client,
            self.project,
            actor=self.principal.actor,
            mine="mine" in kept,
            today=today,
            state=state,
        )
        self._summary = present.inspection_text.inspection_summary(
            rows, len(rows), len(rows), state=state
        )
        return rows

    def row_key(self, row: InspectionRow) -> str:
        return row.id

    def row_record(self, row: InspectionRow) -> tuple[str, str]:
        return (row.key, row.title)

    def row_cells(self, row: InspectionRow) -> tuple[str, ...]:
        return present.inspection_text.inspection_cells(row, self.labels)

    def _detail(self, row: InspectionRow) -> InspectionDetail:
        """One ``get_inspection`` read per row, kept on the instance."""
        found = self._details.get(row.key)
        if found is None:
            found = self.client.get_inspection(self.project, row.key)
            self._details[row.key] = found
        return found

    def panel_page(self, row: InspectionRow) -> present.Page:
        return present.inspection_text.inspection_page(
            self._detail(row), self.labels, technical=self.technical, panel=True
        )

    def row_version(self, row: InspectionRow) -> int | None:
        return self._detail(row).version

    def panel_links(self, row: InspectionRow) -> list[tuple[str, str]]:
        offered = {a.command for a in self._detail(row).actions or []}
        if RECORD not in offered:
            return []
        url = f"/web/forms/for/{quote(row.key, safe='')}?project={self.project}"
        return [(url, RECORD_LABEL)]

    def actions_for(self, row: InspectionRow) -> Sequence[WebAction]:
        return []  # no row action in A: the terminal and the API act on an inspection

    def _create_views(self) -> list[dict[str, Any]]:
        return []  # no "new" button: planning an inspection is not on this page in A

    def summary_text(self) -> str:
        if not self._cut:
            return self._summary
        return self._summary + (CUT_TODAY if "day" in self.kept_query() else CUT)


register("inspections", InspectionWebLog)


@router.get("/p/{project}/inspections")
def inspection_log(
    request: Request, project: str, q: str = "", sel: str = "", mode: str = ""
) -> Response:
    return InspectionWebLog.page(request, project, q=q, sel=sel, mode=mode)
