"""My work and one assignment (P2-RT1 T2a): two plain pages that read the assignment routes.

``GET /web/p/{project}/my-work`` lists the caller's own open assignments whose window holds the day;
``GET /web/p/{project}/assignments/{key}`` shows one with its history. People are named by display
name (an actor not on the project is "someone"); no record id is printed. The act forms (accept,
mark done, confirm) are offered by state and come from ``assignment_acts.html``; their routes are
not on this page.
"""

from __future__ import annotations

import re
from datetime import date
from typing import TYPE_CHECKING, Any

from fastapi import Request, Response
from tl_api.auth import PRINCIPAL_KEY
from tl_core.auth.types import Principal

from tl_web.app import PROJECT_ID, render
from tl_web.reads import WebReadClient
from tl_web.webroute import not_found_page, web_router

if TYPE_CHECKING:
    from tl_api.routes.assign import AssignmentDetail

router = web_router()

STRANGER = "someone"
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def _day(value: str) -> date | None:
    """The ``today`` of the query, or ``None`` (the server date) when it is not a calendar date."""
    if not DAY.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _when(value: str) -> str:
    """A timestamp as minutes, for the history list."""
    return value[:16].replace("T", " ")


def _line(line: Any, project: str) -> dict[str, Any]:
    if line.kind == "step":
        href = f"/web/p/{project}/travelers/{line.traveler_key}" if line.traveler_key else None
        return {
            "step": True,
            "name": line.step_name or line.step_key or "",
            "state": line.step_state or "",
            "traveler": line.traveler_key or "",
            "href": href,
        }
    return {
        "step": False,
        "text": line.text or "",
        "qty": line.qty or "",
        "unit": line.unit or "",
    }


def _acts(detail: AssignmentDetail, project: str, principal: Principal) -> list[dict[str, Any]]:
    """The acts this reader may use now: the assignee's forms, and the confirm link once done."""
    row = detail.row
    base = f"/web/p/{project}/assignments/{row.key}"
    mine = principal.actor == row.assignee_id
    if row.state == "Offered" and mine:
        return [{"form": True, "action": f"{base}/accept", "label": "Accept"}]
    if row.state == "Accepted" and mine:
        return [{"form": True, "action": f"{base}/done", "label": "Mark done"}]
    if row.state == "Done":
        return [{"form": False, "action": f"{base}/confirm", "label": "Confirm"}]
    return []


def _card(detail: AssignmentDetail, project: str, principal: Principal) -> dict[str, Any]:
    """The block both pages show for one assignment: key, window, shift, place, state, lines."""
    row = detail.row
    return {
        "key": row.key,
        "href": f"/web/p/{project}/assignments/{row.key}",
        "window": f"{row.window_start} to {row.window_end}",
        "shift": row.shift or "",
        "place": row.place or "",
        "state": row.state,
        "lines": [_line(line, project) for line in detail.lines],
        "acts": _acts(detail, project, principal),
    }


def _client(request: Request) -> tuple[WebReadClient, Principal]:
    principal: Principal = request.scope[PRINCIPAL_KEY]
    return WebReadClient(request.app.state.ctx, principal, path=request.url.path), principal


@router.get("/p/{project}/my-work")
def my_work_page(request: Request, project: str, today: str = "") -> Response:
    """The caller's open assignments whose window holds ``today`` (the server date when absent)."""
    if not PROJECT_ID.fullmatch(project):
        return not_found_page(request)
    client, principal = _client(request)
    found = client.my_work_today(project, today=_day(today))
    return render(
        request,
        "my_work.html",
        cards=[_card(detail, project, principal) for detail in found],
    )


@router.get("/p/{project}/assignments/{key}")
def assignment_page(request: Request, project: str, key: str) -> Response:
    """One assignment with its lines and history; a hidden or missing key is the one 404."""
    if not PROJECT_ID.fullmatch(project):
        return not_found_page(request)
    client, principal = _client(request)
    detail = client.get_assignment(project, key)
    names = {p.actor: p.display_name for p in client.project_people(project)}
    history: list[tuple[str, str]] = [("Offered by", names.get(detail.offered_by, STRANGER))]
    if detail.accepted_at:
        history.append(("Accepted", _when(detail.accepted_at)))
    if detail.done_at:
        history.append(("Done", _when(detail.done_at)))
    if detail.confirmed_by:
        history.append(("Confirmed by", names.get(detail.confirmed_by, STRANGER)))
    if detail.confirmed_at:
        history.append(("Confirmed", _when(detail.confirmed_at)))
    if detail.cancel_reason:
        history.append(("Cancel reason", detail.cancel_reason))
    return render(
        request,
        "assignment.html",
        card=_card(detail, project, principal),
        history=history,
    )
