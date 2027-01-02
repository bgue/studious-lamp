"""The proposals page: ``GET /web/p/{project}/proposals`` (P2-WEB B-T02), read only.

The agent proposals of the project that wait for a decision, in the log standard of ``tl_web.log``
(the model is the requisition log, ``tl_web.pages.requisitions``). The rows are what the read
gives the viewer: a proposal on a record the reader may not read is in no row and in no count, and
its panel is the one 404 page. ``?status=all`` lists every status; any other value is as if absent.
The page has no Accept, Reject or other button: a person decides a proposal on the command line,
in the API or in the terminal. The status line says the read is the oldest 500 filed, because the
read cuts before the viewer's class filter and the page cannot know how many it cut.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import Request, Response

from tl_web import present
from tl_web.log import WebLog, register
from tl_web.webroute import web_router

if TYPE_CHECKING:
    from collections.abc import Sequence

    from tl_core.proposals.types import ProposalView

    from tl_web.log import WebAction

router = web_router()

LIMIT = 500
ALL = "all"
NOT_AVAILABLE = "not available"  # the words of ``tl_core.intent`` for a hidden reference
COLUMNS = ("Number", "Summary", "State", "Agent")


class ProposalWebLog(WebLog["ProposalView"]):
    LOG_NAME = "Proposals"
    HIDE_FORBIDDEN = True  # a reader without ``proposal.read`` gets the one 404 page
    _summary = ""

    def columns(self) -> tuple[str, ...]:
        return COLUMNS

    def load_rows(self) -> list[ProposalView]:
        everything = self.request.query_params.get("status") == ALL
        rows = list(
            self.client.list_proposals(
                f"project:{self.project}",
                status="pending",
                all_statuses=everything,
                limit=LIMIT,
            )
        )
        self._summary = f"{len(rows)} proposals · from the oldest {LIMIT} filed"
        return rows

    def row_key(self, row: ProposalView) -> str:
        return row.proposal_id

    def row_open_key(self, row: ProposalView) -> None:
        return None  # a proposal has no record page: no Open link

    def row_record(self, row: ProposalView) -> tuple[str, str]:
        return (f"P{row.seq}", row.summary)

    def row_cells(self, row: ProposalView) -> tuple[str, ...]:
        return (
            f"P{row.seq}",
            row.summary,
            row.status.capitalize(),
            present.display.actor_label(self.labels, row.agent),
        )

    def _names(self, row: ProposalView) -> dict[str, str]:
        """The keys of the records the intent names, as the viewer may read them. The read has put
        "not available" for a hidden one; an id with no key to show reads the same."""
        if row.intent is None:
            return {}
        targets = [step.target for step in row.intent.next if step.target]
        if row.intent.toward is not None:
            targets.append(row.intent.toward.target)
        names: dict[str, str] = {}
        for target in targets:
            if target not in names:
                found = self.client.get_record_by_id(target)
                names[target] = str((found or {}).get("key") or NOT_AVAILABLE)
        return names

    def panel_text(self, row: ProposalView | None) -> list[str]:
        if row is None:
            return ["Nothing here."]
        decided = "-"
        if row.decided_by:
            decided = present.display.actor_label(self.labels, row.decided_by)
        lines = [
            f"P{row.seq} · {row.summary}",
            f"State: {row.status.capitalize()}",
            f"Agent: {present.display.actor_label(self.labels, row.agent)}",
            f"What: {present.display.humanize(row.command_type)}",
            f"Decided by: {decided}",
            f"Reason: {row.reason or '-'}",
        ]
        lines.extend(
            present.intent_text.intent_lines(
                row.intent, technical=self.technical, names=self._names(row)
            )
        )
        if row.status == "pending":
            lines.append("Accept or reject it with the command line.")
        if self.technical:
            lines.append(f"proposal_id: {row.proposal_id}")
            lines.append(f"tool: {row.tool}")
            lines.extend(f"{name}: {value}" for name, value in row.command.items())
        return lines

    def actions_for(self, row: ProposalView) -> Sequence[WebAction]:
        return []  # read only: a person decides a proposal on the command line

    def kept_query(self) -> dict[str, str]:
        if self.request.query_params.get("status") == ALL:
            return {"status": ALL}
        return {}

    def summary_text(self) -> str:
        return self._summary


register("proposals", ProposalWebLog)


@router.get("/p/{project}/proposals")
def proposal_log(
    request: Request, project: str, q: str = "", sel: str = "", mode: str = ""
) -> Response:
    return ProposalWebLog.page(request, project, q=q, sel=sel, mode=mode)
