"""Check, refuse and void on the web (P2-REGISTER S10): ``ConfirmStep``, ``RefuseStep`` and
``VoidTraveler``. The POSTs take the attempt, the seen fact ids and the reason from the form and
the traveler id from the server's own read, and run the command through ``run_command`` and nothing
else: who may act and the stale view are the command's. A hidden or unknown traveler is the one
404. ``travelers`` adds these routes to its own router.

The reconfigure page (P2-RT2A W6a) is the same shape: the GET shows ``preview_reconfiguration``, the
POST sends the ``target_version`` and ``delta_hash`` the page showed to ``ReconfigureTraveler``.
The due list (P2-RT2A W6c) lists the travelers behind their route, each linking to its preview; the
page reads ``list_reconfiguration_due`` and shows no count.
"""

from __future__ import annotations

import re
from fractions import Fraction
from typing import Annotated, Any
from urllib.parse import quote, urlencode

from fastapi import Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from tl_api.auth import guard
from tl_api.commands import command_spec, run_command
from tl_api.errors import MSG_RECORD_ID
from tl_api.routes.route import site_wall, site_zone

from tl_web import csrf
from tl_web.app import PROJECT_ID, render
from tl_web.pages.assignment_confirm import (
    _client,  # pyright: ignore[reportPrivateUsage]
    _fact_ids,  # pyright: ignore[reportPrivateUsage]
    _form,  # pyright: ignore[reportPrivateUsage]
    _step_of,  # pyright: ignore[reportPrivateUsage]
)
from tl_web.webroute import not_found_page, status_fragment, web_router

router = web_router()
Reader = Annotated[str, Depends(guard("route.view"))]
#: The preview, the due list and the apply: an action no agent has, as on the API routes (the
#: word is the route module's ``RECONFIGURATION_ACTION``; a test holds the two equal).
ReconfigurationReader = Annotated[str, Depends(guard("route.reconfiguration.read"))]

#: The step state a step is confirmed or refused from (shown as recorded).
RECORDED = "done"
REFUSED_FORM = "look at the page again, then confirm"
BAD_REASON = "give a reason of one line, at most 300 characters"
STEP = "/p/{project}/travelers/{key}/steps/{step_key}"
VOID = "/p/{project}/travelers/{key}/void"
RECONFIGURE = "/p/{project}/travelers/{key}/reconfiguration"
#: The words of a kept step's ``why`` (the preview's ``KeptStep.why``).
WHY = {
    "work": "work was recorded",
    "assignment": "it was assigned",
    "inspection": "it has an inspection",
    "linked": "another record is linked to it",
}
RECONFIGURE_REFUSED = (
    "look at the preview again and give a reason of one line, at most 300 characters"
)
BAD_VERSION = "the version is a whole number of one or more"
#: Where the carried thing is (P2-RT2A W6b): a place of one line, the form's field ``location``.
LOCATION = "/p/{project}/travelers/{key}/location"
PLACE_INVALID = "give a place of one line, at most 40 characters"
#: The due list (P2-RT2A W6c): a page of travelers, its key, and the words of each ``why``.
DUE = "/p/{project}/reconfiguration-due"
DUE_LIMIT = 50
AFTER_LONG = "the page key is longer than 200 characters; start the list again"
DUE_WHY = {
    "version": "a newer route version",
    "values": "the item changed",
    "unavailable": "cannot be read now",
}


def mode_of(mode: str) -> str:
    """The query a link carries on: ``mode=technical`` or nothing."""
    return "mode=technical" if mode == "technical" else ""


def evidence_links(project: str, key: str, step: Any, mode: str) -> dict[str, Any]:
    """The places what was done on ``step`` of traveler ``key`` opens: ``None`` where the read
    gave the reader nothing."""
    base = f"/web/p/{project}"
    tail = mode_of(mode)

    def url(path: str, query: str = "") -> str:
        joined = "&".join(q for q in (query, tail) if q)
        return f"{base}/{path}?{joined}" if joined else f"{base}/{path}"

    def record(found: str | None) -> str | None:
        return url(f"records/{quote(found, safe='')}") if found else None

    return {
        "sheets": [(s.key, url("submissions", urlencode({"sel": s.key}))) for s in step.sheets],
        "files_url": url(f"records/{quote(key, safe='')}", "tab=files") if step.files else None,
        "inspection_url": record(step.inspection_key),
        "assignment_url": record(step.assignment_key),
    }


def _page(request: Request, project: str, key: str, step_key: str, mode: str) -> Response:
    if PROJECT_ID.fullmatch(project) is None:
        return not_found_page(request)
    client, _principal = _client(request)
    zone = site_zone(request.app.state.ctx, project)  # read once per request
    detail = client.get_traveler(project, key)  # a hidden or missing one is the 404 page
    step = _step_of(detail, step_key)
    if step is None:
        return not_found_page(request)
    seen = ""
    if step.state == RECORDED:
        seen = ",".join(_fact_ids(client, detail.row.id, step_key, step.attempt))
        # shown as read after the ids: a fact recorded in between is on the page but not among the
        # ids, so the command refuses; the other order would sign a fact the page never showed
        step = _step_of(client.get_traveler(project, key), step_key)
    back = f"/web/p/{project}/travelers/{quote(key, safe='')}"
    query = f"?{mode_of(mode)}" if mode_of(mode) else ""
    return render(
        request,
        "step_confirm.html",
        links=evidence_links(project, key, step, mode),
        query=query,
        key=key,
        step=step,
        waiting=step.state == RECORDED,
        seen=seen,
        done_at=site_wall(zone, step.done_at),
        back=back,
        base=f"{back}/steps/{quote(step_key, safe='')}",
    )


def _name(detail: Any, step_key: str) -> str:
    """The step's name on the traveler, or the key when the traveler has no such step."""
    step = _step_of(detail, step_key)
    return step_key if step is None else step.name


def _percent(fraction: str | None) -> str:
    """A fraction of the route's credit as a percent; ``-`` when there is none to show."""
    if fraction is None:
        return "-"
    return f"{float(Fraction(fraction) * 100):g}%"


def _reconfigure_page(request: Request, project: str, key: str, target_version: str) -> Response:
    if PROJECT_ID.fullmatch(project) is None:
        return not_found_page(request)
    asked = target_version.strip()
    if asked and re.fullmatch(r"[1-9][0-9]{0,8}", asked) is None:
        return status_fragment(request, BAD_VERSION, 422)
    client, _principal = _client(request)
    # a hidden or missing one is the 404 page; a refused plan is the command's text as a status line
    preview = client.preview_reconfiguration(project, key, int(asked) if asked else None)
    detail = client.get_traveler(project, key)
    back = f"/web/p/{project}/travelers/{quote(key, safe='')}"
    return render(
        request,
        "reconfigure.html",
        key=key,
        back=back,
        base=f"{back}/reconfiguration",
        version=preview.target_version,
        package=preview.route_package,
        added=[_name(detail, k) for k in preview.added],
        dropped=[_name(detail, k) for k in preview.dropped],
        changed=[_name(detail, k) for k in preview.changed],
        route_changes=[
            f"{c.what} {c.before or '-'} to {c.after or '-'}" for c in preview.route_changes
        ],
        differences=[
            f"{_name(detail, d.step_key)} ({', '.join(d.parts)})" for d in preview.differences
        ],
        quantities=[
            f"{_name(detail, q.step_key)} {q.before or '-'} to {q.after or '-'} {q.unit or ''}"
            for q in preview.quantities
        ],
        kept=[f"{_name(detail, k.step_key)} ({WHY.get(k.why, k.why)})" for k in preview.kept],
        to_plan=[_name(detail, k) for k in preview.inspections_to_plan],
        to_cancel=list(preview.inspections_to_cancel),
        before=_percent(preview.earned_before),
        after=_percent(preview.earned_after),
        completes=preview.completes,
        delta_hash=preview.delta_hash,
    )


def _send(
    request: Request,
    project: str,
    key: str,
    name: str,
    fields: dict[str, Any],
    done: str,
    invalid: str,
) -> Response:
    """Run command ``name`` on the traveler ``key`` with ``fields``; ``invalid`` is the answer to
    fields the command's model refuses (nothing of the input is echoed)."""
    if PROJECT_ID.fullmatch(project) is None:
        return not_found_page(request)
    client, principal = _client(request)
    detail = client.get_traveler(project, key)  # a hidden or missing one is the 404 page
    spec = command_spec(name)
    assert spec is not None  # the command table carries it once the route module is loaded
    try:
        command = spec.model.model_validate(
            {
                **fields,
                "traveler_id": detail.row.id,
                "actor": principal.actor,
                "source": "web",
                "scope": f"project:{project}",
            }
        )
    except ValidationError as exc:  # a typed record id says so (P2-READY S3b, F9)
        said = MSG_RECORD_ID if MSG_RECORD_ID in str(exc) else invalid
        return status_fragment(request, said, 422)
    run_command(request.app.state.ctx, spec, command, principal=principal, path=request.url.path)
    answer = status_fragment(request, done, error=False)
    answer.headers["HX-Redirect"] = f"/web/p/{project}/travelers/{quote(key, safe='')}"
    return answer


@router.get(STEP + "/confirm")
async def step_page(
    request: Request, project: str, key: str, step_key: str, _actor: Reader, mode: str = ""
) -> Response:
    return await run_in_threadpool(_page, request, project, key, step_key, mode)


@router.post(STEP + "/confirm", dependencies=[Depends(csrf.verify)])
async def confirm_step(
    request: Request, project: str, key: str, step_key: str, _actor: Reader
) -> Response:
    form = await _form(request)
    fields = {
        "step_key": step_key,
        "attempt": form.get("attempt"),
        "seen_fact_event_ids": [i for i in form.get("seen", "").split(",") if i],
        "attest_hash": form.get("code") or None,  # the sign code the page showed
    }
    return await run_in_threadpool(
        _send, request, project, key, "ConfirmStep", fields, "Confirmed", REFUSED_FORM
    )


@router.post(STEP + "/refuse", dependencies=[Depends(csrf.verify)])
async def refuse_step(
    request: Request, project: str, key: str, step_key: str, _actor: Reader
) -> Response:
    form = await _form(request)
    fields = {"step_key": step_key, "attempt": form.get("attempt"), "reason": form.get("reason")}
    return await run_in_threadpool(
        _send, request, project, key, "RefuseStep", fields, "Refused", BAD_REASON
    )


@router.post(VOID, dependencies=[Depends(csrf.verify)])
async def void_traveler(request: Request, project: str, key: str, _actor: Reader) -> Response:
    form = await _form(request)
    fields = {"reason": form.get("reason")}
    return await run_in_threadpool(
        _send, request, project, key, "VoidTraveler", fields, "Voided", BAD_REASON
    )


def _due_page(request: Request, project: str, after: str) -> Response:
    if PROJECT_ID.fullmatch(project) is None:
        return not_found_page(request)
    if len(after) > 200:
        return status_fragment(request, AFTER_LONG, 422)
    client, _principal = _client(request)
    page = client.list_reconfiguration_due(project, after=after or None, limit=DUE_LIMIT)
    rows = [
        {
            "href": f"/web/p/{project}/travelers/{quote(row.key, safe='')}/reconfiguration",
            "key": row.key,
            "subject_key": row.subject_key or "",
            "version": row.route_version,
            "why": DUE_WHY.get(row.why, row.why),
        }
        for row in page.rows
    ]
    more = None
    if page.next is not None:
        more = f"/web/p/{project}/reconfiguration-due?{urlencode({'after': page.next})}"
    return render(request, "reconfiguration_due.html", rows=rows, more=more)


@router.post(LOCATION, dependencies=[Depends(csrf.verify)])
async def set_location(request: Request, project: str, key: str, _actor: Reader) -> Response:
    form = await _form(request)
    fields = {"location_ref": form.get("location")}
    return await run_in_threadpool(
        _send,
        request,
        project,
        key,
        "SetTravelerLocation",
        fields,
        "Location set",
        PLACE_INVALID,
    )


@router.get(DUE)
async def reconfiguration_due(
    request: Request, project: str, _actor: ReconfigurationReader, after: str = ""
) -> Response:
    return await run_in_threadpool(_due_page, request, project, after)


@router.get(RECONFIGURE)
async def reconfigure_page(
    request: Request,
    project: str,
    key: str,
    _actor: ReconfigurationReader,
    target_version: str = "",
) -> Response:
    return await run_in_threadpool(_reconfigure_page, request, project, key, target_version)


@router.post(RECONFIGURE, dependencies=[Depends(csrf.verify)])
async def apply_reconfiguration(
    request: Request, project: str, key: str, _actor: ReconfigurationReader
) -> Response:
    form = await _form(request)
    fields = {
        "target_version": form.get("target_version"),
        "delta_hash": form.get("delta_hash"),
        "reason": form.get("reason"),
    }
    return await run_in_threadpool(
        _send,
        request,
        project,
        key,
        "ReconfigureTraveler",
        fields,
        "Reconfigured",
        RECONFIGURE_REFUSED,
    )
