"""The look-ahead on the web: ``GET /web/p/{project}/look-ahead?schedule=<code>&weeks=<n>`` (P2-WEB
B-T08, read only).

The look-ahead of a schedule's current snapshot, one row per activity and IWP, in the log standard
of ``tl_web.log``: the columns, cells, panel and summary come from ``tl_web.present`` (the
terminal's ``weekly_text``). The schedule is picked by ``code`` (the first published one when none
is given); ``weeks`` is 1 to 26, else 4. Links pick the schedule and the number of weeks; no row
action.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast
from urllib.parse import urlencode

from fastapi import Request, Response
from tl_api.errors import ApiError

from tl_web import present
from tl_web.log import WebLog, register
from tl_web.webroute import web_router

if TYPE_CHECKING:
    from tl_mod_awp.look_ahead_view import LookAheadView
    from tl_mod_schedule import views as schedule_views

    from tl_web.log import WebAction

router = web_router()

DEFAULT_WEEKS = 4
MAX_WEEKS = 26
#: The week counts the page offers as links.
SPAN_WEEKS = (4, 8, 13, 26)
#: The most IWPs one list asks for (the route's own maximum).
IWP_LIMIT = 500
ACTIVITIES_NOTE = "schedules and activities carry no confidentiality class"
IWP_CUT = " · IWPs past the first 500 by number are not joined"

Line = present.weekly_text.LookAheadLine


def weeks_of(raw: str) -> int:
    """``raw`` as a week count: ASCII digits in 1 to 26; anything else is the default (4)."""
    if len(raw) <= 2 and raw.isascii() and raw.isdigit() and 1 <= int(raw) <= MAX_WEEKS:
        return int(raw)
    return DEFAULT_WEEKS


class LookAheadWebLog(WebLog[Line]):
    LOG_NAME = "Look-ahead"
    LABEL_TYPES = ()
    HIDE_FORBIDDEN = True
    TEMPLATE = "look_ahead.html"
    _summary = ""
    _published: list[schedule_views.ScheduleView] | None = None
    _picked: schedule_views.ScheduleView | None = None
    _picked_set = False

    @property
    def weeks(self) -> int:
        return weeks_of(self.request.query_params.get("weeks", ""))

    def published(self) -> list[schedule_views.ScheduleView]:
        """The schedules with a published snapshot (the route answers 409 for the others)."""
        if self._published is None:
            listed = self.client.list_schedules(self.project)
            self._published = [s for s in listed if s.current_snapshot_number is not None]
        return self._published

    def picked(self) -> schedule_views.ScheduleView | None:
        """The schedule the page shows: by ``code`` when one is given (a code not published is the
        one 404), else the first published one, else none."""
        if not self._picked_set:
            code = self.request.query_params.get("schedule", "")
            listed = self.published()
            if code:
                found = [s for s in listed if s.code == code]
                if not found:
                    raise ApiError(404, "not_found", "no published schedule with that code")
                self._picked = found[0]
            else:
                self._picked = listed[0] if listed else None
            self._picked_set = True
        return self._picked

    # --- the log's hooks -------------------------------------------------------------------------

    def columns(self) -> tuple[str, ...]:
        return present.weekly_text.LOOK_AHEAD_COLUMNS

    def drop_order(self) -> tuple[str, ...]:
        return ("Blocking", "Ready", "Phase")

    def load_rows(self) -> list[Line]:
        schedule = self.picked()
        if schedule is None:
            self._summary = present.weekly_text.NO_SCHEDULE
            return []
        body = self.client.get_awp_look_ahead(self.project, schedule.code, weeks=self.weeks)
        view = cast("LookAheadView", body)
        summary = present.weekly_text.look_ahead_summary(view) + f" · schedule {schedule.code}"
        if len(self.client.list_iwps(self.project, limit=IWP_LIMIT)) == IWP_LIMIT:
            summary += IWP_CUT
        self._summary = f"{summary} · {ACTIVITIES_NOTE}"
        return present.weekly_text.look_ahead_lines(view)

    def row_key(self, row: Line) -> str:
        return present.weekly_text.line_key(row)

    def row_open_key(self, row: Line) -> str | None:
        return None if row.iwp is None else row.iwp.id

    def row_record(self, row: Line) -> tuple[str, str]:
        return (present.weekly_text.line_key(row), row.item.row.name)

    def row_cells(self, row: Line) -> tuple[str, ...]:
        return present.weekly_text.look_ahead_cells(row)

    def panel_text(self, row: Line | None) -> list[str]:
        if row is None:
            return ["Nothing here."]
        return present.weekly_text.look_ahead_panel(row).split("\n")

    def actions_for(self, row: Line) -> list[WebAction]:
        return []  # no row action: the look-ahead only reads

    def summary_text(self) -> str:
        return self._summary

    # --- the links -------------------------------------------------------------------------------

    def kept_query(self) -> dict[str, str]:
        schedule = self.picked()
        if schedule is None:
            return {}
        return {"schedule": schedule.code, "weeks": str(self.weeks)}

    def page_context(self) -> dict[str, Any]:
        chosen = self.picked()
        weeks = self.weeks
        schedules = [
            (
                f"{s.code} · {s.title}",
                self._url({"schedule": s.code, "weeks": str(weeks)}),
                chosen is not None and s.code == chosen.code,
            )
            for s in self.published()
        ]
        schedule_part = {} if chosen is None else {"schedule": chosen.code}
        spans = [
            (f"{w} weeks", self._url({**schedule_part, "weeks": str(w)}), w == weeks)
            for w in SPAN_WEEKS
        ]
        return {"schedules": schedules, "spans": spans}

    def _url(self, query: dict[str, str]) -> str:
        return f"{self.page_url()}?{urlencode(query)}"


register("look-ahead", LookAheadWebLog)


@router.get("/p/{project}/look-ahead")
def look_ahead_page(
    request: Request, project: str, q: str = "", sel: str = "", mode: str = ""
) -> Response:
    return LookAheadWebLog.page(request, project, q=q, sel=sel, mode=mode)
