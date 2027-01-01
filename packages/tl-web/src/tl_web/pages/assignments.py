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
from zoneinfo import ZoneInfo

from fastapi import Request, Response
from tl_api.auth import PRINCIPAL_KEY
from tl_api.routes.route import site_wall, site_zone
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


def _when(value: str, zone: ZoneInfo) -> str:
    """A timestamp as minutes on the site's clock, for the history list."""
    return site_wall(zone, value)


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


def _acts(detail: AssignmentDetail, project: str, acts: tuple[str, ...]) -> list[dict[str, Any]]:
    """What this page offers of the view's ``acts``, in card order: accept, decline and counter;
    answer a counter (with the proposed days, shift and reason); on the way, on site, mark done and
    mark missed; the confirm link once done; cancel; offer again once it ended."""
    base = f"/web/p/{project}/assignments/{detail.row.key}"
    shown: list[dict[str, Any]] = []
    if "accept" in acts:
        shown.append({"form": True, "action": f"{base}/accept", "label": "Accept"})
    if "decline" in acts:
        shown.append({"kind": "decline", "action": f"{base}/decline"})
    if "counter" in acts:
        shown.append({"kind": "counter", "action": f"{base}/counter"})
    if "answer" in acts:
        shown.append(
            {
                "kind": "answer",
                "action": f"{base}/answer",
                "start": detail.counter_start or "",
                "end": detail.counter_end or "",
                "shift": detail.counter_shift or detail.row.shift or "unchanged",
                "reason": detail.counter_reason or "",
            }
        )
    if "on_the_way" in acts:
        shown.append({"form": True, "action": f"{base}/on-the-way", "label": "On the way"})
    if "on_site" in acts:
        shown.append({"form": True, "action": f"{base}/on-site", "label": "On site"})
    if "done" in acts:
        shown.append({"form": True, "action": f"{base}/done", "label": "Mark done"})
    if "missed" in acts:
        shown.append({"kind": "missed", "action": f"{base}/missed"})
    if detail.row.state == "Done":
        shown.append({"form": False, "action": f"{base}/confirm", "label": "Confirm"})
    if "cancel" in acts:
        state = detail.row.state  # the work may have moved on since the page was shown
        shown.append({"kind": "cancel", "action": f"{base}/cancel", "state": state})
    if "offer_again" in acts:
        traveler = f"/web/p/{project}/travelers/{detail.row.traveler_key}"
        again = f"{traveler}/offer?from={detail.row.key}"
        shown.append({"form": False, "action": again, "label": "Offer again"})
    return shown


def _card(detail: AssignmentDetail, project: str, acts: tuple[str, ...]) -> dict[str, Any]:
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
        "acts": _acts(detail, project, acts),
    }


def _client(request: Request) -> WebReadClient:
    principal: Principal = request.scope[PRINCIPAL_KEY]
    return WebReadClient(request.app.state.ctx, principal, path=request.url.path)


@router.get("/p/{project}/my-work")
def my_work_page(request: Request, project: str, today: str = "") -> Response:
    """The caller's open assignments whose window holds ``today`` (the server date when absent)."""
    if not PROJECT_ID.fullmatch(project):
        return not_found_page(request)
    client = _client(request)
    found = client.my_work_today(project, today=_day(today))
    acts = client.assignment_acts(project, [detail.row for detail in found])
    return render(
        request,
        "my_work.html",
        project=project,
        cards=[_card(detail, project, acts.get(detail.row.key, ())) for detail in found],
    )


@router.get("/p/{project}/assignments/{key}")
def assignment_page(request: Request, project: str, key: str) -> Response:
    """One assignment with its lines and history; a hidden or missing key is the one 404."""
    if not PROJECT_ID.fullmatch(project):
        return not_found_page(request)
    client = _client(request)
    zone = site_zone(request.app.state.ctx, project)  # read once per request
    detail = client.get_assignment(project, key)
    names = {p.actor: p.display_name for p in client.project_people(project)}
    history: list[tuple[str, str]] = [("Offered by", names.get(detail.offered_by, STRANGER))]
    if detail.accepted_at:
        history.append(("Accepted", _when(detail.accepted_at, zone)))
    if detail.done_at:
        history.append(("Done", _when(detail.done_at, zone)))
    if detail.confirmed_by:
        history.append(("Confirmed by", names.get(detail.confirmed_by, STRANGER)))
    if detail.confirmed_at:
        history.append(("Confirmed", _when(detail.confirmed_at, zone)))
    if detail.cancel_reason:
        history.append(("Cancel reason", detail.cancel_reason))
    if detail.decline_reason:
        history.append(("Declined reason", detail.decline_reason))
    if detail.counter_start:
        history.append(("Proposed days", f"{detail.counter_start} to {detail.counter_end}"))
    if detail.counter_shift:
        history.append(("Proposed shift", detail.counter_shift))
    if detail.counter_reason:
        history.append(("Counter reason", detail.counter_reason))
    if detail.on_the_way_at:
        history.append(("On the way", _when(detail.on_the_way_at, zone)))
    if detail.on_site_at:
        history.append(("On site", _when(detail.on_site_at, zone)))
    if detail.missed_reason:
        history.append(("Missed reason", detail.missed_reason))
    if detail.reassigned_from_key:  # None for a reader who may not read the source
        history.append(("Replaces", detail.reassigned_from_key))
    return render(
        request,
        "assignment.html",
        project=project,
        card=_card(detail, project, client.assignment_acts(project, [detail.row]).get(key, ())),
        history=history,
    )
