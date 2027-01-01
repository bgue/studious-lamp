"""The project's tags on the web: ``GET /web/p/{project}/tags`` (P2-WEB B-T06).

The tag register of the terminal, in the log standard of ``tl_web.log``: the columns, cells and
panel come from ``tl_web.present.tag_text`` (the terminal's own functions). The list holds the tags
that are not ended, by number. The page has no buttons: the tag acts are on the record page.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from fastapi import Request, Response

from tl_web import present
from tl_web.log import WebLog, register
from tl_web.webroute import web_router

if TYPE_CHECKING:
    from collections.abc import Sequence

    from tl_api.routes.engineering import TagOut
    from tl_mod_engineering.views import TagView

    from tl_web.log import WebAction

router = web_router()

LIST_LIMIT = 5000
TAGS_NOTE = "tags carry no confidentiality class"


def summary_of(count: int) -> str:
    """``N tags · tags carry no confidentiality class``; at the limit, the list is cut off."""
    noun = "tag" if count == 1 else "tags"
    line = f"{count} {noun} · {TAGS_NOTE}"
    if count >= LIST_LIMIT:
        line += f" · the first {LIST_LIMIT} by number"
    return line


class TagsWebLog(WebLog["TagOut"]):
    LOG_NAME = "Tags"
    HIDE_FORBIDDEN = True
    _summary = ""

    def columns(self) -> tuple[str, ...]:
        return present.tag_text.COLUMNS

    def drop_order(self) -> tuple[str, ...]:
        return present.tag_text.DROP

    def load_rows(self) -> list[TagOut]:
        rows = self.client.list_tags(self.project, limit=LIST_LIMIT)
        self._summary = summary_of(len(rows))
        return rows

    def row_key(self, row: TagOut) -> str:
        return row.id

    def row_record(self, row: TagOut) -> tuple[str, str]:
        return (row.number, row.title)

    def row_cells(self, row: TagOut) -> tuple[str, ...]:
        return present.tag_text.row_cells(cast("TagView", row), self.labels)

    def panel_page(self, row: TagOut) -> present.Page | None:
        view = cast("TagView", self.client.get_tag(self.project, row.number))
        return present.tag_text.tag_page(view, self.labels, technical=self.technical)

    def actions_for(self, row: TagOut) -> Sequence[WebAction]:
        return []  # the tag acts are on the record page, not in this log

    def summary_text(self) -> str:
        return self._summary


register("tags", TagsWebLog)


@router.get("/p/{project}/tags")
def tags_page(
    request: Request, project: str, q: str = "", sel: str = "", mode: str = ""
) -> Response:
    return TagsWebLog.page(request, project, q=q, sel=sel, mode=mode)
