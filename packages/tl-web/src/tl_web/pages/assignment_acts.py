"""Accept, report, mark done, decline, counter and answer a counter, and offer (P2-RT1 T2b, P2-RT2A
T3a and T3b).

``POST /web/p/{project}/assignments/{key}/accept`` and ``.../done`` run ``AcceptAssignment`` and
``MarkAssignmentDone``; ``.../decline``, ``.../counter`` and ``.../answer`` run
``DeclineAssignment``, ``CounterAssignment`` and ``AnswerCounter``; ``.../on-the-way``,
``.../on-site`` and ``.../missed`` run ``MarkOnTheWay``, ``MarkOnSite`` and ``MarkMissed``;
``.../cancel`` runs ``CancelAssignment``; ``GET`` and
``POST /web/p/{project}/travelers/{key}/offer`` show the offer form and run ``OfferAssignment``.
Every write goes through ``run_command`` (the commands' own checks decide); a refusal is raised
and ``WebRoute`` answers it as the status line. No access word is added: the routes are guarded
by ``assign.view``, the view word of the assignment module.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from starlette.datastructures import FormData
from tl_api.auth import PRINCIPAL_KEY, guard
from tl_api.commands import command_spec, run_command
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.types import Principal

from tl_web import csrf
from tl_web.app import render
from tl_web.reads import WebReadClient
from tl_web.webroute import status_fragment, web_router

router = web_router()

Reader = Annotated[str, Depends(guard("assign.view"))]
SOURCE = "web"
ACCEPTED = "Accepted"
MARKED_DONE = "Marked done"
OFFERED = "Work offered"
DECLINED = "Declined"
ON_THE_WAY = "On the way"
ON_SITE = "On site"
MISSED = "Marked missed"
CANCELLED = "Cancelled"
COUNTER_SENT = "Counter sent"
COUNTER_ACCEPTED = "Counter accepted"
COUNTER_REJECTED = "Counter rejected"
BAD_FORM = "fill in every marked field"
LOOK_AGAIN = "look at the page again, then answer"
MOVED = "the work has moved on: look at the page again"
NO_LINE = "check the dates and pick at least one step"


def _client(request: Request, principal: Principal) -> WebReadClient:
    return WebReadClient(request.app.state.ctx, principal, path=request.url.path)


def _active_crews(client: WebReadClient, project: str) -> list[dict[str, str]]:
    """The Active crews of the project the caller reads: key, name and record id (for the
    command only; no page holds the id). None for who may not read crews: the page opens as before
    and the command refuses."""
    try:
        page = client.list_register(project, "crews", limit=500)
    except ForbiddenError:
        return []
    return [
        {"key": r["key"], "name": r["title"], "id": r["id"]}
        for r in page.rows
        if r["state"] == "Active"
    ]


def _act(
    request: Request,
    project: str,
    key: str,
    command: str,
    label: str,
    *,
    bad: str = BAD_FORM,
    shown: str | None = None,
    **fields: Any,
) -> Response:
    """Run one assignment command on the assignment ``key`` as the reader. The assignment is read
    first (hidden or missing: the one 404). The ``fields`` are the form's, as the command takes
    them; with ``shown``, the state the page showed, an assignment in another one answers ``MOVED``
    (409) and nothing is run; a value the model refuses answers ``bad`` (422) and nothing is run.
    The reader's own refusal (not the assignee, the wrong state, a step not recorded) is raised,
    not caught."""
    principal: Principal = request.scope[PRINCIPAL_KEY]
    detail = _client(request, principal).get_assignment(project, key)
    if shown is not None and shown != detail.row.state:
        return status_fragment(request, MOVED, 409)
    spec = command_spec(command)
    assert spec is not None  # the module's commands are in the table
    try:
        built = spec.model.model_validate(
            {
                "actor": principal.actor,
                "source": SOURCE,
                "scope": f"project:{project}",
                "assignment_id": detail.row.id,
                **fields,
            }
        )
    except ValidationError:
        return status_fragment(request, bad, 422)  # fixed text: no value is echoed
    run_command(request.app.state.ctx, spec, built, principal=principal, path=request.url.path)
    done = status_fragment(request, label, error=False)
    done.headers["HX-Refresh"] = "true"  # the assignment and the lists follow what changed
    return done


@router.post("/p/{project}/assignments/{key}/accept", dependencies=[Depends(csrf.verify)])
async def accept(request: Request, project: str, key: str, _actor: Reader) -> Response:
    return await run_in_threadpool(_act, request, project, key, "AcceptAssignment", ACCEPTED)


@router.post("/p/{project}/assignments/{key}/done", dependencies=[Depends(csrf.verify)])
async def mark_done(request: Request, project: str, key: str, _actor: Reader) -> Response:
    return await run_in_threadpool(_act, request, project, key, "MarkAssignmentDone", MARKED_DONE)


@router.post("/p/{project}/assignments/{key}/on-the-way", dependencies=[Depends(csrf.verify)])
async def on_the_way(request: Request, project: str, key: str, _actor: Reader) -> Response:
    return await run_in_threadpool(_act, request, project, key, "MarkOnTheWay", ON_THE_WAY)


@router.post("/p/{project}/assignments/{key}/on-site", dependencies=[Depends(csrf.verify)])
async def on_site(request: Request, project: str, key: str, _actor: Reader) -> Response:
    return await run_in_threadpool(_act, request, project, key, "MarkOnSite", ON_SITE)


@router.post("/p/{project}/assignments/{key}/missed", dependencies=[Depends(csrf.verify)])
async def missed(request: Request, project: str, key: str, _actor: Reader) -> Response:
    """Mark the work missed with a ``reason``; an empty one is ``BAD_FORM`` and runs nothing."""
    form = await request.form()
    return await run_in_threadpool(
        _act, request, project, key, "MarkMissed", MISSED, reason=form.get("reason", "")
    )


@router.post("/p/{project}/assignments/{key}/cancel", dependencies=[Depends(csrf.verify)])
async def cancel(request: Request, project: str, key: str, _actor: Reader) -> Response:
    form = await request.form()
    return await run_in_threadpool(
        _act,
        request,
        project,
        key,
        "CancelAssignment",
        CANCELLED,
        shown=str(form.get("state", "")),
        reason=form.get("reason", ""),
    )


@router.post("/p/{project}/assignments/{key}/decline", dependencies=[Depends(csrf.verify)])
async def decline(request: Request, project: str, key: str, _actor: Reader) -> Response:
    form = await request.form()
    return await run_in_threadpool(
        _act, request, project, key, "DeclineAssignment", DECLINED, reason=form.get("reason", "")
    )


@router.post("/p/{project}/assignments/{key}/counter", dependencies=[Depends(csrf.verify)])
async def counter(request: Request, project: str, key: str, _actor: Reader) -> Response:
    form = await request.form()
    return await run_in_threadpool(
        _act,
        request,
        project,
        key,
        "CounterAssignment",
        COUNTER_SENT,
        window_start=form.get("window_start", ""),
        window_end=form.get("window_end", ""),
        shift=form.get("shift", "") or None,
        reason=form.get("reason", ""),
    )


@router.post("/p/{project}/assignments/{key}/answer", dependencies=[Depends(csrf.verify)])
async def answer(request: Request, project: str, key: str, _actor: Reader) -> Response:
    """Accept (``yes``) or reject (``no``) the proposed days. Any other ``accept``, and a missing
    or empty day, is ``LOOK_AGAIN`` and runs nothing: the command would take what stands."""
    form = await request.form()
    accept = {"yes": True, "no": False}.get(str(form.get("accept", "")))
    label = COUNTER_ACCEPTED if accept else COUNTER_REJECTED
    return await run_in_threadpool(
        _act,
        request,
        project,
        key,
        "AnswerCounter",
        label,
        bad=LOOK_AGAIN,
        accept=accept,
        window_start=form.get("window_start", ""),
        window_end=form.get("window_end", ""),
    )


@router.get("/p/{project}/travelers/{key}/offer")
def offer_page(request: Request, project: str, key: str, _actor: Reader) -> Response:
    """The offer form for one traveler: the people and Active crews of the project and the steps
    that can be offered now. The traveler is read first, so a hidden one is the one 404 page; so is
    the assignment ``?from=`` names, which the new offer replaces."""
    principal: Principal = request.scope[PRINCIPAL_KEY]
    client = _client(request, principal)
    detail = client.get_traveler(project, key)
    source = request.query_params.get("from", "")
    replaces = client.get_assignment(project, source).row.key if source else ""
    people = [{"actor": p.actor, "name": p.display_name} for p in client.project_people(project)]
    busy = client.open_step_keys(project, detail.row.id)
    steps = [
        {"key": step.step_key, "name": step.name}
        for step in detail.steps
        if step.state == "ready" and step.inspection_key is None and step.step_key not in busy
    ]
    crews = [{"key": c["key"], "name": c["name"]} for c in _active_crews(client, project)]
    return render(
        request,
        "offer.html",
        project=project,
        key=key,
        people=people,
        crews=crews,
        steps=steps,
        replaces=replaces,
    )


def _offer(request: Request, project: str, key: str, form: FormData) -> Response:
    principal: Principal = request.scope[PRINCIPAL_KEY]
    client = _client(request, principal)
    detail = client.get_traveler(project, key)
    replaced: dict[str, str] = {}
    if source := str(form.get("replaces", "")):  # a hidden one is the 404, like a made-up one
        replaced["reassigned_from"] = client.get_assignment(project, source).row.id
    known = {step.step_key for step in detail.steps}
    picked = [s for s in form.getlist("step") if isinstance(s, str) and s in known]
    kind, assignee = "person", form.get("assignee", "")
    if isinstance(assignee, str) and assignee.startswith("crew:"):
        kind, wanted = "crew", assignee.removeprefix("crew:")
        # no match: the key goes on as the id, and the command answers as for any unknown
        crews = _active_crews(client, project)
        assignee = next((c["id"] for c in crews if c["key"] == wanted), wanted)
    spec = command_spec("OfferAssignment")
    assert spec is not None  # the module's commands are in the table
    try:
        built = spec.model.model_validate(
            {
                "actor": principal.actor,
                "source": SOURCE,
                "scope": f"project:{project}",
                "assignee_kind": kind,
                "assignee_id": assignee,
                "window_start": form.get("window_start", ""),
                "window_end": form.get("window_end", ""),
                "shift": form.get("shift", "") or None,
                "place": form.get("place", "") or None,
                "lines": [
                    {"kind": "step", "traveler_id": detail.row.id, "step_key": step}
                    for step in picked
                ],
                **replaced,
            }
        )
    except ValidationError:
        return status_fragment(request, NO_LINE, 422)  # fixed text: no value is echoed
    result = run_command(
        request.app.state.ctx, spec, built, principal=principal, path=request.url.path
    )
    done = status_fragment(request, OFFERED, error=False)
    done.headers["HX-Redirect"] = f"/web/p/{project}/assignments/{result.key or result.stream_id}"
    return done


@router.post("/p/{project}/travelers/{key}/offer", dependencies=[Depends(csrf.verify)])
async def offer(request: Request, project: str, key: str, _actor: Reader) -> Response:
    form = await request.form()
    return await run_in_threadpool(_offer, request, project, key, form)
