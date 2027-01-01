"""Record a step from the traveler page (P2-RT1 T1b, P2-RT2A U5).

``POST /web/p/{project}/travelers/{key}/steps/{step_key}/record``: the form of the traveler page
posts ``csrf``, ``attempt`` and ``route_hash`` (what the page showed; without them, or with other
values, nothing is written), ``quantity``, ``assignment`` (an assignment key) and
``idempotency_key`` (the header wins); a step that needs a form also posts ``submission`` (a
submission key, resolved through the list the page offered this reader) and ``upload_ids`` (photos
already uploaded). The command is built by name from the command table, as ``pages/forms.py`` does,
and run by ``run_command``: every refusal reaches the page as the status line ``! <text>``
(``WebRoute``). The photos are attached to the traveler in the command's own unit of work
(``photo_attach.evidence_hooks``); when a photo is no longer available the answer also swaps a
fresh, empty photo field into the step. ``done_on`` (offered on every step with a record form)
is the site's wall clock, posted as ``done_at``; left empty, none is.
``recorded_by`` is stamped from the actor; no form value reaches it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, Any, cast

from fastapi import Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from tl_api.auth import PRINCIPAL_KEY, guard
from tl_api.commands import command_spec, run_command
from tl_api.routes.route import site_instant
from tl_core.auth.types import Principal
from tl_core.confidentiality import viewer_for
from tl_core.files.photo_attach import UploadMissing, evidence_hooks

from tl_web import csrf
from tl_web.app import PROJECT_ID, render
from tl_web.create import MAX_UPLOADS, REFUSAL_STATUS, UNAVAILABLE, UPLOAD_ID
from tl_web.pages.travelers import evidence_options, takes_only_its_own
from tl_web.reads import WebReadClient
from tl_web.webroute import not_found_page, status_fragment, web_router

if TYPE_CHECKING:  # the annotations only
    from tl_core.services.commands import Command

router = web_router()

PATH = "/p/{project}/travelers/{key}/steps/{step_key}/record"
DONE = "Step recorded"
BAD_QUANTITY = "the quantity must be a number such as 12.5"
#: The handler's ``MSG_EVIDENCE`` (``tl-web`` does not depend on the route module; a test holds
#: the two equal).
MSG_EVIDENCE = "the evidence is missing or does not fit the step"
BAD_PHOTOS = "add the photos again"
BAD_DONE_ON = "that is not a date and time"
#: The handler's ``MSG_ROUTE_MOVED`` (a test holds the two equal). The page's answer to a form that
#: does not name the attempt and the traveler hash it was rendered with.
MSG_ROUTE_MOVED = "the route of this traveler changed; look at it again"


def _add_fresh_photo_field(request: Request, answer: Response, project: str, number: int) -> None:
    """Swap an empty photo field over step ``number``'s (out of band), so a dead upload id leaves
    the form; the rest of the form, the chosen submission with it, stays."""
    field = render(
        request,
        "photo_field.html",
        f={"name": f"photo-{number}"},
        upload_url=f"/web/uploads/p/{project}",
    )
    swap = f'<span id="photos-{number}" hx-swap-oob="true">'.encode()
    answer.body = bytes(answer.body) + swap + bytes(field.body) + b"</span>"
    answer.headers["content-length"] = str(len(answer.body))


def _record(
    request: Request,
    project: str,
    key: str,
    step_key: str,
    quantity: str,
    assignment: str,
    submission: str,
    uploads: list[str],
    idempotency_key: str,
    done_on: str,
    attempt: str,
    route_hash: str,
) -> Response:
    if not PROJECT_ID.fullmatch(project):
        return not_found_page(request)
    principal: Principal = request.scope[PRINCIPAL_KEY]
    client = WebReadClient(request.app.state.ctx, principal, path=request.url.path)
    detail = client.get_traveler(project, key)  # hidden or missing: the one 404 (WebRoute)
    step = next((s for s in detail.steps if s.step_key == step_key), None)
    if step is None:
        return not_found_page(request)
    if attempt != str(step.attempt) or route_hash != detail.route_hash:
        return status_fragment(request, MSG_ROUTE_MOVED, 409)
    evidence: dict[str, Any] | None = None
    need = step.evidence
    if need is None:
        uploads = []  # a step without a form takes neither a submission nor a photo
    elif submission or uploads:
        if len(uploads) > MAX_UPLOADS or not all(UPLOAD_ID.fullmatch(u) for u in uploads):
            return status_fragment(request, BAD_PHOTOS, 422)
        submission_id = None
        if submission:  # resolved through the list this reader was offered, and nothing else
            about = {detail.row.id, detail.row.subject_id}
            subject = client.get_record_by_id(detail.row.subject_id)
            only = takes_only_its_own(subject)
            offered = evidence_options(client, project, need.form, need.version, about, only=only)
            if submission not in {value for value, _ in offered}:
                return status_fragment(request, MSG_EVIDENCE, 422)
            submission_id = client.get_form_submission(project, submission).row.id
        # The sorted upload ids stand where the file ids go until the hook puts those there: the
        # idempotency key's body hash is taken in between, so one more photo is another request.
        evidence = {"submission_id": submission_id, "file_ids": sorted(set(uploads))}
    ctx = request.app.state.ctx
    if uploads and (ctx.files is None or ctx.objects is None):
        return status_fragment(request, UNAVAILABLE, 503)
    done_at = site_instant(ctx, project, done_on) if done_on else None
    if done_on and done_at is None:
        return status_fragment(request, BAD_DONE_ON, 422)  # the value is never echoed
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
                "evidence": evidence,
                "done_at": done_at,
                # the handler asks again, in the transaction that writes
                "attempt": step.attempt,
                "route_hash": route_hash,
            }
        )
    except ValidationError:
        return status_fragment(request, BAD_QUANTITY, 422)  # the value is never echoed
    key_given = request.headers.get("idempotency-key") or idempotency_key
    if key_given:  # a bad key is ``run_command``'s refusal (the text names no key)
        command = command.model_copy(update={"idempotency_key": key_given})
    hooks = None
    if uploads:

        def attached(built: Command, file_ids: list[str]) -> None:
            cast(Any, built).evidence.file_ids = file_ids

        hooks = evidence_hooks(
            ctx.files,
            ctx.objects,
            actor=principal.actor,
            source="web",
            project=project,
            record_id=detail.row.id,
            upload_ids=uploads,
            viewer=viewer_for(principal),
            attached=attached,
        )
    try:
        run_command(
            ctx,
            spec,
            command,
            principal=principal,
            path=request.url.path,
            before=None if hooks is None else hooks.before,
            after=None if hooks is None else hooks.after,
        )
    except UploadMissing as refusal:
        answer = status_fragment(request, str(refusal), REFUSAL_STATUS[refusal.reason])
        answer.headers["X-Refusal-Reason"] = refusal.reason
        _add_fresh_photo_field(request, answer, project, detail.steps.index(step) + 1)
        return answer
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
    quantity, assignment, submission, idempotency_key, done_on, attempt, route_hash = (
        value.strip() if isinstance(value := form.get(name, ""), str) else ""
        for name in (
            "quantity",
            "assignment",
            "submission",
            "idempotency_key",
            "done_on",
            "attempt",
            "route_hash",
        )
    )
    uploads = [v for v in form.getlist("upload_ids") if isinstance(v, str)]
    return await run_in_threadpool(
        _record,
        request,
        project,
        key,
        step_key,
        quantity,
        assignment,
        submission,
        uploads,
        idempotency_key,
        done_on,
        attempt,
        route_hash,
    )
