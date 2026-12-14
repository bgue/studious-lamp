"""``POST /web/p/{project}/records/{record_id}/attach-view``: the place a fragment names goes on the
record of the page shown (P2-MOD3 T4e; ADR-0033 decision 3).

The record id comes from the path, the server-rendered page, never from the posted body. The
command is ``AttachView``: its ``xref`` is replaced by the place and a viewpoint is saved, one unit
of work. A hidden, missing or other-project record answers the one 404 page (the same check
``actions._gate`` makes for a record). A refusal of the command is the status line ``! <text>``
that ``WebRoute`` shows. CSRF is S1's ``csrf.verify`` as a router dependency.
"""

from __future__ import annotations

from fastapi import Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from tl_api.auth import PRINCIPAL_KEY
from tl_api.commands import command_spec, run_command
from tl_core.auth.types import Principal
from tl_mod_models.create_from_fragment import AttachView, ViewpointInput

from tl_web import csrf, present
from tl_web.app import PROJECT_ID
from tl_web.create import UPLOAD_ID
from tl_web.reads import WebReadClient
from tl_web.webroute import not_found_page, status_fragment, web_router

router = web_router()

PATH = "/p/{project}/records/{record_id}/attach-view"


def _readable(request: Request, project: str, record_id: str) -> bool:
    """The record is read as this viewer: a hidden, missing or other-project record is not."""
    principal: Principal = request.scope[PRINCIPAL_KEY]
    client = WebReadClient(request.app.state.ctx, principal, path=request.url.path)
    record = client.get_record_by_id(record_id)
    return record is not None and record["scope"] == f"project:{project}"


def _run(request: Request, project: str, record_id: str, values: dict[str, str]) -> Response:
    if not PROJECT_ID.fullmatch(project) or not _readable(request, project, record_id):
        return not_found_page(request)
    fragment = values.get("fragment", "").strip()
    if not fragment:
        return status_fragment(request, "the place is required", 422)
    viewpoint: ViewpointInput | None = None
    if values.get("viewpoint"):
        try:
            viewpoint = ViewpointInput.model_validate_json(values["viewpoint"])
        except ValidationError:
            return status_fragment(request, "the view could not be read", 422)
    snapshot = values.get("snapshot_upload_id") or None
    if snapshot is not None and UPLOAD_ID.fullmatch(snapshot) is None:
        return status_fragment(request, "add the snapshot again", 422)
    spec = command_spec("AttachView")
    assert spec is not None  # the models module declares it
    principal: Principal = request.scope[PRINCIPAL_KEY]
    # the record id is the path's; a model refusal (``ValidationError``) is shown by ``WebRoute``
    built = AttachView.model_validate(
        {
            # the placeholder envelope (``present.stamp`` puts the real actor and scope on it)
            "actor": "",
            "source": "tui",
            "scope": "company",
            "record_id": record_id,
            "fragment": fragment,
            "viewpoint": viewpoint,
            "snapshot_upload_id": snapshot,
        }
    )
    stamped = present.stamp(built, actor=principal.actor, scope=f"project:{project}")
    key = request.headers.get("idempotency-key") or values.get("idempotency_key", "")
    if key:  # the header wins over the field, as on the create route
        stamped = stamped.model_copy(update={"idempotency_key": key})
    run_command(
        request.app.state.ctx,
        spec,
        stamped,
        principal=principal,
        path=request.url.path,
    )
    done = status_fragment(request, "View attached", error=False)
    done.headers["HX-Refresh"] = "true"  # the record page shows the new place
    return done


@router.post(PATH, dependencies=[Depends(csrf.verify)])
async def attach_view(request: Request, project: str, record_id: str) -> Response:
    form = await request.form()
    values = {k: v for k, v in form.items() if isinstance(v, str)}
    return await run_in_threadpool(_run, request, project, record_id, values)
