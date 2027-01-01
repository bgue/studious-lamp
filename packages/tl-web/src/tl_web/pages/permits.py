"""The live permits on the web: ``GET /web/p/{project}/permits`` (P2-WEB A-T04).

The permit register of the terminal (``tl_tui.permit_text``), in the log standard of
``tl_web.log``: the columns, cells, panel and summary come from ``tl_web.present``. The rows are
the live permits of the board (Lapsed, Suspended, Active, by area); ``?view=all`` lists the whole
list instead (``list_permits``, at most 500). A hidden permit is in no row and no count, and its
panel is the one 404 page (``HIDE_FORBIDDEN``). The panel is the permit's page with its gas tests;
a live permit offers a hand-back link when the server offers its hand-back form.

The clock is read before the permits: a permit that lapses between the two reads never reads
Active at a later time than the "as of" line says.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING
from urllib.parse import quote

from fastapi import Request, Response
from tl_api.errors import body_for
from tl_mod_permits.names import ACTIVE, LAPSED, SUSPENDED

from tl_web import present, webroute
from tl_web.log import WebLog, register
from tl_web.webroute import web_router

if TYPE_CHECKING:
    from tl_mod_permits.views import PermitDetail, PermitRow

    from tl_web.reads import WebReadClient

router = web_router()

#: The most rows the whole list returns (``list_permits``); a longer list says so in the summary.
LIMIT = 500
LIVE = (ACTIVE, LAPSED, SUSPENDED)
HAND_BACK = "hand_back"


def listed(
    client: WebReadClient, project: str, *, everything: bool
) -> tuple[list[PermitRow], bool]:
    """The rows of the page and whether the list was cut at ``LIMIT``. Not ``everything``: the
    live permits of the board, area by area, never cut. Else the whole list, cut when its total
    is more than the rows it returns."""
    if not everything:
        board = client.get_permit_board(project)
        return [row for area in board.areas for row in area.rows], False
    page = client.list_permits(project, limit=LIMIT)
    return list(page.rows), page.total > len(page.rows)


def summary_line(rows: list[PermitRow], cut: bool, now: datetime) -> str:
    """The counts, then ``as of`` the clock read before the permits, then ``first 500 shown`` when
    the list was cut."""
    line = present.permit_text.permit_summary(rows, len(rows), len(rows))
    line += f" · as of {now.astimezone(UTC):%Y-%m-%d %H:%M} UTC"
    return line + (f" · first {LIMIT} shown" if cut else "")


class PermitWebLog(WebLog["PermitRow"]):
    LOG_NAME = "Permits"
    HIDE_FORBIDDEN = True

    def __init__(self, request: Request, project: str, *, technical: bool = False) -> None:
        super().__init__(request, project, technical=technical)
        self._summary = ""
        self._details: dict[str, PermitDetail] = {}

    def columns(self) -> tuple[str, ...]:
        return present.permit_text.PERMIT_COLUMNS

    def drop_order(self) -> tuple[str, ...]:
        return present.permit_text.PERMIT_DROP

    def kept_query(self) -> dict[str, str]:
        return {"view": "all"} if self.request.query_params.get("view") == "all" else {}

    def load_rows(self) -> list[PermitRow]:
        now = webroute.page_now()  # the clock first, then the permits
        rows, cut = listed(self.client, self.project, everything=bool(self.kept_query()))
        self._summary = summary_line(rows, cut, now)
        return rows

    def row_key(self, row: PermitRow) -> str:
        return row.id

    def row_record(self, row: PermitRow) -> tuple[str, str]:
        return (row.key, row.subject)

    def row_cells(self, row: PermitRow) -> tuple[str, ...]:
        return present.permit_text.permit_cells(row, self.labels)

    def _detail(self, row: PermitRow) -> PermitDetail:
        """The permit's detail, read once per request."""
        if row.key not in self._details:
            self._details[row.key] = self.client.get_permit(self.project, row.key)
        return self._details[row.key]

    def panel_page(self, row: PermitRow) -> present.Page:
        gas_tests = self.client.list_gas_tests(self.project, row.key)
        return present.permit_text.permit_page(
            self._detail(row), gas_tests, labels=self.labels, technical=self.technical, panel=True
        )

    def row_version(self, row: PermitRow) -> int | None:
        return self._detail(row).version

    def panel_links(self, row: PermitRow) -> list[tuple[str, str]]:
        if row.state not in LIVE:
            return []
        try:
            binding = self.client.get_form_for_record(self.project, row.key, HAND_BACK)
        except Exception as exc:
            if body_for(exc) is not None:
                return []
            raise
        if not binding.available:
            return []
        url = f"/web/forms/for/{quote(row.key, safe='')}?project={self.project}&stage={HAND_BACK}"
        return [(url, "Hand back")]

    def summary_text(self) -> str:
        return self._summary


register("permits", PermitWebLog)


@router.get("/p/{project}/permits")
def permits_page(
    request: Request, project: str, q: str = "", sel: str = "", mode: str = ""
) -> Response:
    return PermitWebLog.page(request, project, q=q, sel=sel, mode=mode)
