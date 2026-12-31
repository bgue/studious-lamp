"""The traveler pages (P2-RT1 T1a): the list and one traveler.

``GET /web/p/{project}/travelers`` lists the travelers the reader may see;
``GET /web/p/{project}/travelers/{key}`` shows one with its steps. The pages read only
``WebReadClient.list_travelers`` and ``get_traveler``, so they show nothing the JSON route would
not. A traveler has no record page, so these are plain
pages, not logs (D32). A hidden, missing or other-project key answers the one 404 page: the route's
not-found refusal is mapped by ``WebRoute``. The record form posts to T1b's route; its action path
is built here from the key and the step key only. No record id is printed (``row.id`` is for
commands only).
"""

from __future__ import annotations

import secrets
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from fastapi import Request, Response
from tl_api.auth import PRINCIPAL_KEY
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.types import Principal

from tl_web.app import PROJECT_ID, render
from tl_web.pages import step_confirm
from tl_web.reads import WebReadClient
from tl_web.webroute import not_found_page, web_router

if TYPE_CHECKING:
    from tl_api.routes.assign import AssignmentDetail
    from tl_api.routes.route import TravelerRow

router = web_router()
router.routes.extend(step_confirm.router.routes)  # check, refuse and void (P2-REGISTER S10)

LIMIT = 200
TRAVELER_STATES = frozenset({"Open", "In progress", "Complete", "Closed", "Void"})
OPEN_STATES = frozenset({"Open", "In progress"})
#: The assignment states the record command accepts (``RecordStep`` checks a worked line).
WORKING_STATES = frozenset({"Accepted", "On the way", "On site"})
#: How many submissions of a step's form are read, and how many the picker offers.
SUBMISSIONS_READ = 500
MAX_OPTIONS = 50


def _path(project: str, key: str) -> str:
    return f"/web/p/{project}/travelers/{quote(key, safe='')}"


def _list_row(project: str, row: TravelerRow) -> dict[str, Any]:
    return {
        "href": _path(project, row.key),
        "key": row.key,
        "subject_key": row.subject_key or "",
        "subject_title": row.subject_title or "",
        "route": row.route_id,
        "version": row.route_version,
        "state": row.state,
        "steps": f"{row.steps_confirmed} of {row.steps_total}",
    }


def _quantity_text(quantity: str | None, planned: str | None, unit: str | None) -> str:
    if planned is None:
        return quantity or ""
    have = quantity if quantity is not None else "0"
    return " ".join(part for part in (have, "of", planned, unit or "") if part)


def _my_assignment(mine: list[AssignmentDetail], key: str, step_key: str) -> str | None:
    """The key of the viewer's working assignment with a line for this step of this traveler, if
    any. The record form offers it (D38): ``StepRow.assignment_key`` is a display fact only."""
    for detail in mine:
        if detail.row.state not in WORKING_STATES:
            continue
        for line in detail.lines:
            if line.traveler_key == key and line.step_key == step_key:
                return detail.row.key
    return None


def takes_only_its_own(subject: dict[str, Any] | None) -> bool:
    """Whether the sheets of a step are those about the traveler or its subject and no others, as
    the record command asks of these subjects."""
    return subject is not None and subject["type"] in ("completions.System", "engineering.Tag")


def evidence_options(
    client: WebReadClient,
    project: str,
    form: str,
    version: int,
    about: set[str],
    only: bool = False,
) -> list[tuple[str, str]]:
    """The ``(key, label)`` of the submissions a step of ``form`` version ``version`` may cite, for
    this reader: the list the forms route gives them (hidden and voided ones are not in it, and a
    draft or a discarded one has no submitted date), newest first by ``(submitted_on, id)``, those
    about a record of ``about`` ahead of the rest (``only``: no others), at most ``MAX_OPTIONS``. A
    reader the forms read refuses gets none. No id, actor or count."""
    try:
        listed = client.list_form_submissions(project, form_code=form, limit=SUBMISSIONS_READ)
    except ForbiddenError:
        return []
    rows = [r for r in listed.rows if r.key and r.submitted_on and r.template_version == version]
    rows = [r for r in rows if not only or r.subject_id in about]
    rows.sort(key=lambda r: (r.submitted_on, r.id), reverse=True)
    rows.sort(key=lambda r: r.subject_id not in about)  # stable: newest first within each
    return [(r.key, f"{r.key}, submitted {r.submitted_on[:10]}") for r in rows[:MAX_OPTIONS]]


def _step_dict(project: str, key: str, step: Any, mine: str | None) -> dict[str, Any]:
    """One step of the detail page; ``step`` is a ``StepRow`` (its class is not re-exported)."""
    return {
        "name": step.name,
        "instruction": step.instruction,
        "state": "not ready" if step.state == "not_ready" else step.state,
        "quantity": _quantity_text(step.quantity, step.quantity_planned, step.unit),
        "done_at": step.done_at or "",
        "recorders": step.recorders,
        "disagrees": step.disagrees,
        "held_reason": step.held_reason or "",
        "refused_reason": step.refused_reason or "",
        "assignment_key": step.assignment_key,
        "my_assignment": mine,
        "inspection_key": step.inspection_key or "",
        "unit": step.unit,
        "evidence": step.evidence,
        "record_form": step.state == "ready" and step.inspection_key is None,
        "action": f"{_path(project, key)}/steps/{quote(step.step_key, safe='')}/record",
        "check": f"{_path(project, key)}/steps/{quote(step.step_key, safe='')}/confirm"
        if step.state == step_confirm.RECORDED
        else None,
    }


@router.get("/p/{project}/travelers")
def travelers_page(request: Request, project: str, state: str = "", subject: str = "") -> Response:
    """The travelers the reader may see, narrowed by ``state`` and by ``subject`` (a key)."""
    if not PROJECT_ID.fullmatch(project):
        return not_found_page(request)
    principal: Principal = request.scope[PRINCIPAL_KEY]
    client = WebReadClient(request.app.state.ctx, principal, path=request.url.path)
    listed = client.list_travelers(
        project,
        state=state if state in TRAVELER_STATES else None,
        subject_key=subject or None,
        limit=LIMIT,
    )
    rows = [_list_row(project, row) for row in listed.rows]
    return render(request, "travelers.html", rows=rows, capped=len(listed.rows) >= LIMIT)


@router.get("/p/{project}/travelers/{key}")
def traveler_page(request: Request, project: str, key: str) -> Response:
    """One traveler with its steps in file order; a hidden or missing key is the one 404."""
    if not PROJECT_ID.fullmatch(project):
        return not_found_page(request)
    principal: Principal = request.scope[PRINCIPAL_KEY]
    client = WebReadClient(request.app.state.ctx, principal, path=request.url.path)
    detail = client.get_traveler(project, key)
    mine = client.my_work_today(project)
    row = detail.row
    subject = client.get_record_by_id(row.subject_id)
    issue = subject is not None and subject["type"] == "quality.Issue"  # no assignment of one
    about = {row.id, row.subject_id}
    only = takes_only_its_own(subject)
    read: dict[tuple[str, int], list[tuple[str, str]]] = {}  # one list read per form and version
    steps = []
    for step in detail.steps:
        shown = _step_dict(project, row.key, step, _my_assignment(mine, row.key, step.step_key))
        need = step.evidence
        if shown["record_form"]:
            shown["idempotency_key"] = secrets.token_urlsafe(18)  # one per form and render
            if need is not None:
                wanted = (need.form, need.version)
                if wanted not in read:
                    read[wanted] = evidence_options(client, project, *wanted, about, only=only)
                shown["submissions"] = read[wanted]
        steps.append(shown)
    offered = row.state in OPEN_STATES and not issue
    return render(
        request,
        "traveler.html",
        key=row.key,
        subject_key=row.subject_key or "",
        subject_title=row.subject_title or "",
        route=row.route_id,
        version=row.route_version,
        state=row.state,
        offer=f"{_path(project, row.key)}/offer" if offered else None,
        void=f"{_path(project, row.key)}/void" if row.state in OPEN_STATES else None,
        steps=steps,
        upload_url=f"/web/uploads/p/{project}",
        my_forms=f"/web/forms/my?project={project}",
    )
