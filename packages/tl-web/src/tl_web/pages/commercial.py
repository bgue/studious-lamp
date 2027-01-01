"""The Commercial register on the web: ``GET /web/p/{project}/commercial`` (P2-WEB B-T04).

The web twin of the terminal's Commercial register: the columns, cells, panel and summary are the
terminal's own (``tl_web.present.commercial_text``), in the log standard of ``tl_web.log``. The
rows are what ``list_commercial`` gives the viewer, so a hidden notice is not among them, not in
the count and not in a link; its panel is the one 404 page. ``?open=true`` keeps the open notices
and ``?bars=true`` the notices with a time bar; any other value means absent. There is no button:
a notice's acts stay on its record page, which the Open link goes to.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import Request, Response

from tl_web import present
from tl_web.log import WebLog, register
from tl_web.webroute import web_router

if TYPE_CHECKING:
    from collections.abc import Sequence

    from tl_mod_correspondence.reports_commercial import CommercialLine

    from tl_web.log import WebAction

router = web_router()

LIMIT = 5000
#: The time bar filter and the totals run after the cut, so they are of the newest rows only.
CUT = " | of the newest 5000"


class CommercialWebLog(WebLog["CommercialLine"]):
    LOG_NAME = "Commercial register"
    LABEL_TYPES = ("correspondence.Correspondence",)
    HIDE_FORBIDDEN = True  # a reader without the word gets the one 404 page, not a 403

    def __init__(self, request: Request, project: str, *, technical: bool = False) -> None:
        super().__init__(request, project, technical=technical)
        self._summary = ""
        self._cut = False

    def columns(self) -> tuple[str, ...]:
        return present.commercial_text.COMMERCIAL_COLUMNS

    def drop_order(self) -> tuple[str, ...]:
        return present.commercial_text.COMMERCIAL_DROP

    def kept_query(self) -> dict[str, str]:
        params = self.request.query_params
        return {name: "true" for name in ("open", "bars") if params.get(name) == "true"}

    def load_rows(self) -> list[CommercialLine]:
        kept = self.kept_query()
        only_open = "open" in kept
        time_bars_only = "bars" in kept
        found = self.client.list_commercial(
            self.project,
            only_open=only_open,
            time_bars_only=time_bars_only,
            limit=LIMIT,
        )
        self._summary = (
            present.commercial_text.commercial_summary(
                found, only_open=only_open, time_bars_only=time_bars_only
            )
            + f" | as of {found.as_of}"
        )
        self._cut = len(found.lines) >= LIMIT
        return list(found.lines)

    def row_key(self, row: CommercialLine) -> str:
        return row.id

    def row_record(self, row: CommercialLine) -> tuple[str, str]:
        return (row.number, row.subject)

    def row_cells(self, row: CommercialLine) -> tuple[str, ...]:
        return present.commercial_text.commercial_cells(row, self.labels, technical=self.technical)

    def panel_page(self, row: CommercialLine) -> present.Page:
        view = self.client.get_commercial(self.project, row.number)
        return present.commercial_text.commercial_page(
            view,
            self.labels,
            technical=self.technical,
            client=present.as_client(self.client),
        )

    def actions_for(self, row: CommercialLine) -> Sequence[WebAction]:
        return []  # no row action: a notice's acts are on its record page

    def summary_text(self) -> str:
        return self._summary + (CUT if self._cut else "")


register("commercial", CommercialWebLog)


@router.get("/p/{project}/commercial")
def commercial_page(
    request: Request, project: str, q: str = "", sel: str = "", mode: str = ""
) -> Response:
    return CommercialWebLog.page(request, project, q=q, sel=sel, mode=mode)
