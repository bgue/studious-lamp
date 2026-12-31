"""Check, refuse and void on the web (P2-REGISTER S10): ``ConfirmStep``, ``RefuseStep`` and
``VoidTraveler``. The POSTs take the attempt, the seen fact ids and the reason from the form and
the traveler id from the server's own read, and run the command through ``run_command`` and nothing
else: who may act and the stale view are the command's. A hidden or unknown traveler is the one
404. ``travelers`` adds these routes to its own router.

The reconfigure page (P2-RT2A W6a) is the same shape: the GET shows ``preview_reconfiguration``, the
POST sends the ``target_version`` and ``delta_hash`` the page showed to ``ReconfigureTraveler``.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from tl_api.auth import guard
from tl_api.commands import command_spec, run_command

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


def _page(request: Request, project: str, key: str, step_key: str) -> Response:
    if PROJECT_ID.fullmatch(project) is None:
        return not_found_page(request)
    client, _principal = _client(request)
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
    return render(
        request,
        "step_confirm.html",
        key=key,
        step=step,
        waiting=step.state == RECORDED,
        seen=seen,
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
    if asked and not (asked.isascii() and asked.isdigit() and int(asked) >= 1):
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
    except ValidationError:
        return status_fragment(request, invalid, 422)
    run_command(request.app.state.ctx, spec, command, principal=principal, path=request.url.path)
    answer = status_fragment(request, done, error=False)
    answer.headers["HX-Redirect"] = f"/web/p/{project}/travelers/{quote(key, safe='')}"
    return answer


@router.get(STEP + "/confirm")
async def step_page(
    request: Request, project: str, key: str, step_key: str, _actor: Reader
) -> Response:
    return await run_in_threadpool(_page, request, project, key, step_key)


@router.post(STEP + "/confirm", dependencies=[Depends(csrf.verify)])
async def confirm_step(
    request: Request, project: str, key: str, step_key: str, _actor: Reader
) -> Response:
    form = await _form(request)
    fields = {
        "step_key": step_key,
        "attempt": form.get("attempt"),
        "seen_fact_event_ids": [i for i in form.get("seen", "").split(",") if i],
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


@router.get(RECONFIGURE)
async def reconfigure_page(
    request: Request, project: str, key: str, _actor: Reader, target_version: str = ""
) -> Response:
    return await run_in_threadpool(_reconfigure_page, request, project, key, target_version)


@router.post(RECONFIGURE, dependencies=[Depends(csrf.verify)])
async def apply_reconfiguration(
    request: Request, project: str, key: str, _actor: Reader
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
