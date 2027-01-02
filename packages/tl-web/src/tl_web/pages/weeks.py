"""The weekly plans on the web: ``GET /web/p/{project}/weeks`` (P2-WEB B-T03).

The weekly-plan log of the terminal, in the log standard of ``tl_web.log``: the columns and cells
come from ``tl_web.present`` (the terminal's ``weekly_text``). The rows are the plans the viewer may
read, the latest week first. The panel is the week in text: its PPC line, the week, then each
commitment of the week the viewer may read (a commitment whose IWP the viewer may not read is left
out by the read, and the panel says so).

The week acts (B-S2) are the terminal's: open this week, commit an IWP, judge it done or missed,
close. Every form names the week and holds the plan version shown; every POST of a commit or an
outcome names the IWP by its number, chosen in the form. A
number is resolved to an id only among what the viewer reads for that act (the commitments of that
week; for a commit, the picker's list), and the command runs through ``run_command`` with
``expected_version``. Hiding a button is never the control.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, urlencode

from fastapi import Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from tl_api.auth import PRINCIPAL_KEY
from tl_api.commands import command_spec, run_command
from tl_api.routes.route import site_today
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import command_index, holder_for_principal, holds_word
from tl_core.auth.types import Principal
from tl_mod_awp.commands import CloseWeek, CommitIwpToWeek, OpenWeeklyPlan, RecordWeekOutcome
from tl_mod_awp.handlers.week import iso_week
from tl_mod_awp.names import IWP_IN_PROGRESS, IWP_ISSUED, WEEK_CLOSED_STATE

from tl_web import csrf, present
from tl_web.actions import MAX_VERSION_DIGITS, field_views
from tl_web.app import PROJECT_ID, render
from tl_web.log import WebLog, register
from tl_web.reads import WebReadClient
from tl_web.webroute import not_found_page, status_fragment, web_router

if TYPE_CHECKING:
    from collections.abc import Sequence

    from tl_mod_awp import iwp_views, week_views

    from tl_web.log import WebAction

router = web_router()

ROW_LIMIT = 520  # the most plans one list asks for (the route's own maximum)

OPEN = "OpenWeeklyPlan"
COMMIT = "CommitIwpToWeek"
OUTCOME = "RecordWeekOutcome"
CLOSE = "CloseWeek"
COMMANDS = (OPEN, COMMIT, OUTCOME, CLOSE)
OUTCOMES = {"done": "Done", "missed": "Missed"}
PICKABLE = (IWP_ISSUED, IWP_IN_PROGRESS)
PICK_LIMIT = 500
WEEK = re.compile(r"[0-9]{4}-W[0-9]{2}")

STALE = "the week changed since this was shown; look again"
LOOK_AGAIN = "look at the page again"
ALREADY_OPEN = "A week is open already."
THIS_WEEK_CLOSED = "This week is closed already."


class WeekWebLog(WebLog["week_views.WeekRow"]):
    LOG_NAME = "Weekly plans"
    LABEL_TYPES = ("awp.IWP",)
    HIDE_FORBIDDEN = True
    TEMPLATE = "weeks.html"
    _summary = ""

    def __init__(self, request: Request, project: str, *, technical: bool = False) -> None:
        super().__init__(request, project, technical=technical)
        self._listed: list[week_views.WeekRow] = []
        self._details: dict[str, week_views.WeekDetail] = {}  # by plan id

    def columns(self) -> tuple[str, ...]:
        return present.weekly_text.WEEK_COLUMNS

    def load_rows(self) -> list[week_views.WeekRow]:
        listed = list(self.client.list_weekly_plans(self.project, limit=ROW_LIMIT))
        self._listed = listed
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
        detail = self._detail(row)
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
        return []  # a week is not a register record: ``_action_views`` makes the buttons

    def _detail(self, row: week_views.WeekRow) -> week_views.WeekDetail:
        """The week's detail, read once per request: the panel, the buttons and the version in
        their addresses are of the same read."""
        if row.id not in self._details:
            self._details[row.id] = self.client.get_weekly_plan(self.project, row.week)
        return self._details[row.id]

    def row_version(self, row: week_views.WeekRow) -> int:
        return self._detail(row).version

    def _action_views(
        self, record_id: str, actions: Sequence[WebAction], version: int | None
    ) -> list[dict[str, Any]]:
        plan = self._details[record_id]  # read by ``row_version``
        if plan.state == WEEK_CLOSED_STATE:
            return []
        views = [self._button(plan, COMMIT, "Commit")]
        if self._may_close():
            views.append(self._button(plan, CLOSE, "Close week"))
        if plan.commitments:  # one button each, however many: the form asks the IWP
            for outcome, word in OUTCOMES.items():
                views.append(self._button(plan, OUTCOME, word, {"outcome": outcome}))
        return views

    def _button(
        self,
        plan: week_views.WeekDetail,
        command: str,
        label: str,
        asked: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        url = _act_url(self.project, plan.week, command)
        query = urlencode({"version": plan.version, **(asked or {})})
        return {
            "key": "",
            "key_label": "",
            "label": label,
            "command": command,
            "asks": True,
            "url": url,
            "form_url": f"{url}/form?{query}",
        }

    def _may_close(self) -> bool:
        module, word = command_index()[CLOSE]
        with self.request.app.state.ctx.backend(True) as uow:
            return holds_word(
                uow.conn(),
                holder_for_principal(self.principal),
                scope=f"project:{self.project}",
                module=module,
                word=word,
            )

    def page_context(self) -> dict[str, Any]:
        """The "Open this week" button of the page, when no listed week is open and this week has
        no plan yet (a closed one is final)."""
        week = iso_week(site_today(self.request.app.state.ctx, self.project))[1]
        if any(row.week == week or row.state != WEEK_CLOSED_STATE for row in self._listed):
            return {"open_week_url": ""}
        return {"open_week_url": f"{_act_url(self.project, week, OPEN)}/form"}

    def summary_text(self) -> str:
        return self._summary


register("weeks", WeekWebLog)


@router.get("/p/{project}/weeks")
def weeks_page(
    request: Request, project: str, q: str = "", sel: str = "", mode: str = ""
) -> Response:
    return WeekWebLog.page(request, project, q=q, sel=sel, mode=mode)


def _act_url(project: str, week: str, command: str) -> str:
    return f"/web/p/{project}/weeks/{quote(week, safe='')}/do/{command}"


def _monday(week: str) -> date | None:
    """The Monday of ``YYYY-Www``; ``None`` for text that names no ISO week."""
    if not WEEK.fullmatch(week):
        return None
    try:
        return date.fromisocalendar(int(week[:4]), int(week[6:]), 1)
    except ValueError:
        return None


@dataclass
class _Act:
    """One week act that passed the checks of the form and of the POST alike."""

    client: WebReadClient
    monday: date
    plan: week_views.WeekDetail | None = None  # ``None`` only for an open
    pickable: Sequence[iwp_views.IwpRow] = ()  # a commit: what the picker offers
    iwp: str = ""  # a judged commitment: the IWP's number
    iwp_id: str = ""
    outcome: str = ""


def _pickable(
    client: WebReadClient, project: str, plan: week_views.WeekDetail
) -> list[iwp_views.IwpRow]:
    """The Issued and In progress IWPs the viewer reads, less those the week shows already (a
    second commit would replace the first and clear its outcome)."""
    taken = {c.iwp_key for c in plan.commitments}
    return [
        row
        for state in PICKABLE
        for row in client.list_iwps(project, state=state, limit=PICK_LIMIT)
        if row.number not in taken
    ]


def _checked(
    request: Request,
    project: str,
    week: str,
    command: str,
    values: dict[str, str],
    *,
    sent: bool,
) -> _Act | Response:
    """The act asked for, or the answer that refuses it. ``sent``: the POST, which names the IWP
    of a commit or an outcome (their forms only ask for it)."""
    monday = _monday(week)
    if not PROJECT_ID.fullmatch(project) or command not in COMMANDS or monday is None:
        return not_found_page(request)
    ctx = request.app.state.ctx
    client = WebReadClient(ctx, request.scope[PRINCIPAL_KEY], path=request.url.path)
    act = _Act(client, monday)
    try:
        if command == OPEN:
            # the read first: a reader without the view word gets the 404 for every week
            listed = client.list_weekly_plans(project, limit=ROW_LIMIT)
            if week != iso_week(site_today(ctx, project))[1]:
                return status_fragment(request, LOOK_AGAIN, 409)
            if any(row.week == week and row.state == WEEK_CLOSED_STATE for row in listed):
                return status_fragment(request, THIS_WEEK_CLOSED, 409)
            if any(row.state != WEEK_CLOSED_STATE for row in listed):
                return status_fragment(request, ALREADY_OPEN, 409)
            return act
        plan = act.plan = client.get_weekly_plan(project, week)
        shown = values.get("version", "")
        readable = len(shown) <= MAX_VERSION_DIGITS and shown.isascii() and shown.isdigit()
        if not readable or int(shown) != plan.version:
            return status_fragment(request, STALE, 409)
        if command == COMMIT:
            act.pickable = _pickable(client, project, plan)
            if sent:
                ids = {row.number: row.id for row in act.pickable}
                key = values.get("iwp", "")
                if key not in ids:
                    return not_found_page(request)
                act.iwp_id = ids[key]
        elif command == OUTCOME:
            act.outcome = values.get("outcome", "")
            if act.outcome not in OUTCOMES:
                return not_found_page(request)
            if sent:
                ids = {c.iwp_key: c.iwp_id for c in plan.commitments}
                act.iwp = values.get("iwp", "")
                if act.iwp not in ids:
                    return not_found_page(request)
                act.iwp_id = ids[act.iwp]
    except ForbiddenError:  # a reader without the view word: nothing tells the module is there
        return not_found_page(request)
    return act


def _label(command: str, act: _Act) -> str:
    if command == OUTCOME:
        return f"{OUTCOMES[act.outcome]} {act.iwp}".rstrip()
    return {OPEN: "Open this week", COMMIT: "Commit", CLOSE: "Close week"}[command]


def _questions(
    request: Request, project: str, week: str, command: str, act: _Act
) -> tuple[str, list[present.FormField], dict[str, list[tuple[str, str]]]]:
    """``(confirm text, fields, the options of each picker)`` of the form of ``command``."""
    field = present.FormField
    if command == OPEN:
        return f"Open week {week}? It cannot be undone.", [], {}
    if command == CLOSE:
        return f"Close {week}? Its PPC is written and the week is final.", [], {}
    if command == COMMIT:
        offered = [(row.number, f"{row.number} · {row.title}") for row in act.pickable]
        fields = [
            field("iwp", "IWP", kind="record"),
            field("hours", "Hours"),
            field("foreman", "Foreman (user:name; empty: the IWP's own)", required=False),
        ]
        return "A commitment cannot be withdrawn.", fields, {"iwp": offered}
    assert act.plan is not None  # only an open has none
    fields = [field("iwp", "IWP", kind="record")]
    picks = {"iwp": [_judged(c) for c in act.plan.commitments]}
    if act.outcome == "missed":
        labels = present.weekly_text.reason_labels(act.client.list_miss_reasons(project))
        fields.append(field("reason", "Reason", kind="record"))
        picks["reason"] = [(key, label) for label, key in labels.items()]
    return "", fields, picks


def _judged(commitment: week_views.CommitmentRow) -> tuple[str, str]:
    """A commitment as the picker of Done and Missed offers it: its outcome, else its state."""
    cells = present.weekly_text.commitment_cells(commitment)  # IWP, state, ..., outcome, reason
    word = cells[4] if commitment.outcome else cells[1]
    return commitment.iwp_key, f"{commitment.iwp_key} · {word}"


@router.get("/p/{project}/weeks/{week}/do/{command}/form")
def week_form(request: Request, project: str, week: str, command: str) -> Response:
    """The form of a week act for the panel. It names its week and holds the plan version the
    person was shown."""
    values = dict(request.query_params)
    act = _checked(request, project, week, command, values, sent=False)
    if isinstance(act, Response):
        return act
    try:
        confirm, fields, options = _questions(request, project, week, command, act)
    except ForbiddenError:
        return not_found_page(request)
    hidden: list[tuple[str, str]] = []
    if act.plan is not None:
        hidden.append(("version", str(act.plan.version)))
    if command == OUTCOME:
        hidden.append(("outcome", act.outcome))
    return render(
        request,
        "action_form.html",
        label=_label(command, act),
        about=f"Week {week}",
        confirm=confirm,
        fields=field_views(fields, options),
        hidden=hidden,
        url=_act_url(project, week, command),
    )


def _run(
    request: Request, project: str, week: str, command: str, values: dict[str, str]
) -> Response:
    act = _checked(request, project, week, command, values, sent=True)
    if isinstance(act, Response):
        return act
    principal: Principal = request.scope[PRINCIPAL_KEY]
    envelope: dict[str, Any] = {
        "actor": principal.actor,
        "source": "web",
        "scope": f"project:{project}",
    }
    if act.plan is None:
        built = OpenWeeklyPlan(week_start=act.monday, **envelope)
    else:
        envelope |= {"plan_id": act.plan.id, "expected_version": act.plan.version}
        if command == COMMIT:
            built = CommitIwpToWeek(
                iwp_id=act.iwp_id,
                committed_hours=values.get("hours", "").strip(),
                foreman=values.get("foreman", "").strip() or None,
                **envelope,
            )
        elif command == OUTCOME:
            reason = values.get("reason", "") if act.outcome == "missed" else None
            built = RecordWeekOutcome.model_validate(
                {"iwp_id": act.iwp_id, "outcome": act.outcome, "miss_reason": reason, **envelope}
            )
        else:
            built = CloseWeek(**envelope)
    spec = command_spec(command)
    assert spec is not None  # every name of COMMANDS is a command
    run_command(request.app.state.ctx, spec, built, principal=principal, path=request.url.path)
    answer = status_fragment(request, f"{_label(command, act)}: done", error=False)
    answer.headers["HX-Refresh"] = "true"  # the rows, the panel and the buttons follow the week
    return answer


@router.post("/p/{project}/weeks/{week}/do/{command}", dependencies=[Depends(csrf.verify)])
async def week_act(request: Request, project: str, week: str, command: str) -> Response:
    form = await request.form()
    values = {k: v for k, v in form.items() if isinstance(v, str)}
    return await run_in_threadpool(_run, request, project, week, command, values)
