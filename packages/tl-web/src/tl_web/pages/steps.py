"""Record a step from the traveler page (P2-RT1 T1b).

``POST /web/p/{project}/travelers/{key}/steps/{step_key}/record``: the form of T1a posts three
fields, ``csrf``, ``quantity`` (optional) and ``assignment`` (optional, an assignment key). The
command is built by name from the command table, as ``pages/forms.py`` does, and run by
``run_command``: every refusal reaches the page as the status line ``! <text>`` (``WebRoute``).
No evidence is taken here (D32): a step that needs a form and photos is recorded by the CLI, the
QR card or the driver. ``recorded_by`` is stamped from the actor by the handler; no form value
reaches it.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from tl_api.auth import PRINCIPAL_KEY, guard
from tl_api.commands import command_spec, run_command
from tl_core.auth.types import Principal

from tl_web import csrf
from tl_web.app import PROJECT_ID
from tl_web.reads import WebReadClient
from tl_web.webroute import not_found_page, status_fragment, web_router

router = web_router()

PATH = "/p/{project}/travelers/{key}/steps/{step_key}/record"
DONE = "Step recorded"
BAD_QUANTITY = "the quantity must be a number such as 12.5"


def _record(
    request: Request,
    project: str,
    key: str,
    step_key: str,
    quantity: str,
    assignment: str,
) -> Response:
    if not PROJECT_ID.fullmatch(project):
        return not_found_page(request)
    principal: Principal = request.scope[PRINCIPAL_KEY]
    client = WebReadClient(request.app.state.ctx, principal, path=request.url.path)
    detail = client.get_traveler(project, key)  # hidden or missing: the one 404 (WebRoute)
    if step_key not in {step.step_key for step in detail.steps}:
        return not_found_page(request)
    assignment_id = client.get_assignment(project, assignment).row.id if assignment else None
    spec = command_spec("RecordStep")
    assert spec is not None  # the module's commands are in the table
    try:
        command = spec.model.model_validate(
            {
                "actor": principal.actor,
                "source": "web",
                "scope": f"project:{project}",
                "traveler_id": detail.row.id,
                "step_key": step_key,
                "quantity": quantity or None,
                "assignment_id": assignment_id,
            }
        )
    except ValidationError:
        return status_fragment(request, BAD_QUANTITY, 422)  # the value is never echoed
    run_command(request.app.state.ctx, spec, command, principal=principal, path=request.url.path)
    done = status_fragment(request, DONE, error=False)
    done.headers["HX-Refresh"] = "true"  # the traveler page follows what the step changed
    return done


@router.post(PATH, dependencies=[Depends(csrf.verify)])
async def record_step(
    request: Request,
    project: str,
    key: str,
    step_key: str,
    _actor: Annotated[str, Depends(guard("route.view"))],
) -> Response:
    form = await request.form()
    quantity = form.get("quantity", "")
    assignment = form.get("assignment", "")
    quantity = quantity.strip() if isinstance(quantity, str) else ""
    assignment = assignment.strip() if isinstance(assignment, str) else ""
    return await run_in_threadpool(_record, request, project, key, step_key, quantity, assignment)
