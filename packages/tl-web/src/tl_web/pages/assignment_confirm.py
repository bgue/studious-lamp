"""Confirm a done assignment on the web (P2-RT1 T2c).

``GET /web/p/{project}/assignments/{key}/confirm`` shows what the confirmer saw: for each step
line the traveler's step, its quantity, how many accounts recorded it, and the fact events of the
attempt the confirmer saw (hidden inputs only). ``POST`` takes the attempt and the seen ids of each
step line from the form, by line number; the traveler and the step of each line come from the
server's own read. It runs ``ConfirmAssignment`` through ``run_command`` and nothing else: the two
words, the doer and assignee rules and the stale-view check are the command's, and a refusal is
raised to ``WebRoute``.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from tl_api.auth import PRINCIPAL_KEY, guard
from tl_api.commands import command_spec, run_command
from tl_api.routes.route import site_wall, site_zone
from tl_core.auth.types import Principal

from tl_web import csrf
from tl_web.app import PROJECT_ID, render
from tl_web.reads import WebReadClient
from tl_web.webroute import not_found_page, status_fragment, web_router

router = web_router()
Reader = Annotated[str, Depends(guard("assign.view"))]

SOURCE = "web"
COMMAND = "ConfirmAssignment"
#: The state an assignment is confirmed from.
DONE = "Done"
#: The fact events a step is recorded by (the payload carries ``step_key`` and ``attempt``).
FACT_EVENT = "Step.Recorded"
#: The fixed text of a form that does not say what the page asked (nothing of the input is echoed).
REFUSED_FORM = "look at the page again, then confirm"


async def _form(request: Request) -> dict[str, str]:
    values = await request.form()
    return {k: v for k, v in values.items() if isinstance(v, str)}


def _client(request: Request) -> tuple[WebReadClient, Principal]:
    principal: Principal = request.scope[PRINCIPAL_KEY]
    return WebReadClient(request.app.state.ctx, principal, path=request.url.path), principal


def _step_lines(detail: Any) -> list[Any]:
    """The step lines of an assignment that name a traveler and a step (what the form covers)."""
    return [
        line for line in detail.lines if line.kind == "step" and line.traveler_key and line.step_key
    ]


def _step_of(traveler: Any, step_key: str) -> Any:
    return next((s for s in traveler.steps if s.step_key == step_key), None)


def _fact_ids(client: WebReadClient, traveler_id: str, step_key: str, attempt: int) -> list[str]:
    """The ids of the fact events of one attempt of one step, oldest first."""
    return [
        e.event_id
        for e in client.history(traveler_id)
        if e.event_type == FACT_EVENT
        and e.payload.get("step_key") == step_key
        and e.payload.get("attempt") == attempt
    ]


def _page(request: Request, project: str, key: str) -> Response:
    if PROJECT_ID.fullmatch(project) is None:
        return not_found_page(request)
    client, _principal = _client(request)
    zone = site_zone(request.app.state.ctx, project)  # read once per request
    detail = client.get_assignment(project, key)  # a hidden or missing one is the 404 page
    if detail.row.state != DONE:
        return render(request, "confirm.html", project=project, key=key, waiting=False, lines=[])
    wanted = _step_lines(detail)
    keys = {line.traveler_key for line in wanted}
    first = {k: client.get_traveler(project, k) for k in keys}
    seen: dict[int, list[str]] = {}
    for line in wanted:
        traveler = first[line.traveler_key]
        step = _step_of(traveler, line.step_key)
        attempt = step.attempt if step is not None else 0
        seen[line.line_no] = _fact_ids(client, traveler.row.id, line.step_key, attempt)
    # shown as read after the ids: a fact recorded in between is on the page but not among the ids,
    # so the command refuses; the other order would sign a fact the page never showed
    travelers = {k: client.get_traveler(project, k) for k in keys}
    lines: list[dict[str, Any]] = []
    for line in wanted:
        step = _step_of(travelers[line.traveler_key], line.step_key)
        lines.append(
            {
                "no": line.line_no,
                "name": line.step_name or line.step_key,
                "traveler": line.traveler_key,
                "state": line.step_state,
                "qty": step.quantity if step is not None else None,
                "unit": step.unit if step is not None else None,
                "recorders": step.recorders if step is not None else 0,
                "disagrees": bool(step is not None and step.disagrees),
                "done_at": site_wall(zone, step.done_at if step is not None else None),
                "attempt": step.attempt if step is not None else 0,
                "seen": ",".join(seen[line.line_no]),
            }
        )
    return render(request, "confirm.html", project=project, key=key, waiting=True, lines=lines)


def _post(request: Request, project: str, key: str, form: dict[str, str]) -> Response:
    if PROJECT_ID.fullmatch(project) is None:
        return not_found_page(request)
    client, principal = _client(request)
    detail = client.get_assignment(project, key)  # a hidden or missing one is the 404 page
    lines = _step_lines(detail)
    travelers = {
        line.traveler_key: client.get_traveler(project, line.traveler_key).row.id for line in lines
    }
    seen: list[dict[str, Any]] = []
    try:
        for line in lines:
            no = line.line_no
            seen.append(
                {
                    "traveler_id": travelers[line.traveler_key],
                    "step_key": line.step_key,
                    "attempt": int(form[f"attempt_{no}"]),
                    "seen_fact_event_ids": [i for i in form[f"seen_{no}"].split(",") if i],
                }
            )
    except (KeyError, ValueError):
        return status_fragment(request, REFUSED_FORM, 422)
    spec = command_spec(COMMAND)
    assert spec is not None  # the command table carries it once the assign module is loaded
    try:
        command = spec.model.model_validate(
            {
                "assignment_id": detail.row.id,
                "seen": seen,
                "actor": principal.actor,
                "source": SOURCE,
                "scope": f"project:{project}",
            }
        )
    except ValidationError:
        return status_fragment(request, REFUSED_FORM, 422)
    run_command(request.app.state.ctx, spec, command, principal=principal, path=request.url.path)
    done = status_fragment(request, "Confirmed", error=False)
    done.headers["HX-Redirect"] = f"/web/p/{project}/assignments/{key}"
    return done


@router.get("/p/{project}/assignments/{key}/confirm")
async def confirm_page(request: Request, project: str, key: str, _actor: Reader) -> Response:
    return await run_in_threadpool(_page, request, project, key)


@router.post("/p/{project}/assignments/{key}/confirm", dependencies=[Depends(csrf.verify)])
async def confirm_post(request: Request, project: str, key: str, _actor: Reader) -> Response:
    form = await _form(request)
    return await run_in_threadpool(_post, request, project, key, form)
