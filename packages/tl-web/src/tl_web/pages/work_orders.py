"""The work order log on the web: ``GET /web/p/{project}/work-orders`` (P2-VP1-S1).

The work order backlog of the terminal (``tl_tui.widgets.work_order_backlog``), in the log standard
of ``tl_web.log``: the columns, cells, panel and summary come from ``tl_web.present`` (the
terminal's own functions, ``tl_tui.work_order_text``). The panel is the work order's page
(``wo_page``, panel form). A row opens the generic record page. ``?state=`` (a state of a work
order in the list) narrows the list; any other value means absent. No row action is offered.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import Request, Response

from tl_web import present
from tl_web.log import WebLog, register
from tl_web.webroute import web_router

if TYPE_CHECKING:
    from collections.abc import Sequence

    from tl_mod_requisitions.api import WorkOrderRow

    from tl_web.log import WebAction

router = web_router()


class WorkOrderWebLog(WebLog["WorkOrderRow"]):
    LOG_NAME = "Work orders"
    _summary = ""

    def columns(self) -> tuple[str, ...]:
        return present.work_order_text.WO_COLUMNS

    def drop_order(self) -> tuple[str, ...]:
        return present.work_order_text.WO_DROP

    def load_rows(self) -> list[WorkOrderRow]:
        listed = list(self.client.list_work_orders(self.project).rows)
        state = self.request.query_params.get("state")
        state = state if state in {row.state for row in listed} else None
        rows = [row for row in listed if state is None or row.state == state]
        self._summary = present.work_order_text.wo_summary(
            len(listed), len(rows), state=state, labels=self.labels
        )
        return rows

    def row_key(self, row: WorkOrderRow) -> str:
        return row.id

    def row_record(self, row: WorkOrderRow) -> tuple[str, str]:
        return (row.key, present.display.humanize(row.work_kind))

    def row_cells(self, row: WorkOrderRow) -> tuple[str, ...]:
        return present.work_order_text.wo_cells(row, self.labels)

    def panel_page(self, row: WorkOrderRow) -> present.Page:
        detail = self.client.get_work_order(self.project, row.key)
        return present.work_order_text.wo_page(
            detail, self.labels, technical=self.technical, panel=True
        )

    def actions_for(self, row: WorkOrderRow) -> Sequence[WebAction]:
        return []  # no row action yet: schedule, assign and the rest are the terminal's

    def summary_text(self) -> str:
        return self._summary


register("work-orders", WorkOrderWebLog)


@router.get("/p/{project}/work-orders")
def work_order_log(
    request: Request, project: str, q: str = "", sel: str = "", mode: str = ""
) -> Response:
    return WorkOrderWebLog.page(request, project, q=q, sel=sel, mode=mode)
