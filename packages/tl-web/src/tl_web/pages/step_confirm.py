"""Check, refuse and void on the web (P2-REGISTER S10): ``ConfirmStep``, ``RefuseStep`` and
``VoidTraveler``. The POSTs take the attempt, the seen fact ids and the reason from the form and
the traveler id from the server's own read, and run the command through ``run_command`` and nothing
else: who may act and the stale view are the command's. A hidden or unknown traveler is the one
404. ``travelers`` adds these routes to its own router.
"""

from __future__ import annotations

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
