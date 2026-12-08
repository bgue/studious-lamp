"""The requisition log on the web: ``GET /web/p/{project}/requisitions`` (P2-VP1-S1).

The requisition log of the terminal (``tl_tui.widgets.requisition_register``), in the log
standard of ``tl_web.log``: the columns, cells, panel and summary come from ``tl_web.present``
(the terminal's own functions, ``tl_tui.requisition_text``). The panel is the requisition's page
(``req_page``, panel form). A row opens the generic record page. ``?kind=`` (a kind code:
``labor``, ``material``, ``general``, ``scaffold``) and ``?state=`` (a state of a requisition in
the list) narrow the list; any other value means absent. The page offers no row action (approve,
assign and the rest are the terminal's, the CLI's and the API's for now); the create forms it
offers are the rows of ``present.CREATE_UI`` whose ``page`` is ``requisitions``
(``tl_web.create``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import Request, Response

from tl_web import present
from tl_web.log import WebLog, register
from tl_web.webroute import web_router

if TYPE_CHECKING:
    from collections.abc import Sequence

    from tl_mod_requisitions.api import RequisitionRow

    from tl_web.log import WebAction

router = web_router()

KINDS = tuple(present.requisition_text.KIND_WORDS)


class RequisitionWebLog(WebLog["RequisitionRow"]):
    LOG_NAME = "Requisitions"
    _summary = ""

    def columns(self) -> tuple[str, ...]:
        return present.requisition_text.REQ_COLUMNS

    def drop_order(self) -> tuple[str, ...]:
        return present.requisition_text.REQ_DROP

    def load_rows(self) -> list[RequisitionRow]:
        listed = list(self.client.list_requisitions(self.project).rows)
        params = self.request.query_params
        kind = params.get("kind")
        kind = kind if kind in KINDS else None
        state = params.get("state")
        state = state if state in {row.state for row in listed} else None
        rows = [
            row
            for row in listed
            if (kind is None or row.kind == kind) and (state is None or row.state == state)
        ]
        self._summary = present.requisition_text.req_summary(
            len(listed), len(rows), kind=kind, state=state
        )
        return rows

    def row_key(self, row: RequisitionRow) -> str:
        return row.id

    def row_record(self, row: RequisitionRow) -> tuple[str, str]:
        return (row.key, row.subject)

    def row_cells(self, row: RequisitionRow) -> tuple[str, ...]:
        return present.requisition_text.req_cells(row, self.labels)

    def panel_page(self, row: RequisitionRow) -> present.Page:
        detail = self.client.get_requisition(self.project, row.key)
        return present.requisition_text.req_page(
            detail, self.labels, technical=self.technical, panel=True
        )

    def actions_for(self, row: RequisitionRow) -> Sequence[WebAction]:
        return []  # no row action yet: approve, assign and the rest are the terminal's

    def summary_text(self) -> str:
        return self._summary


register("requisitions", RequisitionWebLog)


@router.get("/p/{project}/requisitions")
def requisition_log(
    request: Request, project: str, q: str = "", sel: str = "", mode: str = ""
) -> Response:
    return RequisitionWebLog.page(request, project, q=q, sel=sel, mode=mode)
