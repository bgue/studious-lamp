"""The web upload route: one image from a browser, held until a record claims it (P2-VP2 S8).

``POST /web/uploads/p/{project}`` takes one multipart ``file`` (and the optional text fields
``sha256`` and ``kind``) and answers an upload id that only the same account can attach later
(``tl_core.files.uploads``). ADR-0033 decisions 7 and 7a. Answers are JSON ``{"error", "message"}``;
success is 201 ``{"upload_id", "sha256", "size", "media_type", "repeated"}``; every answer carries
``Cache-Control: private, no-store``. The route is a script's (the uploader of S9), so no page.

The order of refusals, each before the next costs more:

a. a body over 16 MiB: 413 ``payload_too_large`` (``BodyLimitMiddleware``, before anything here);
b. CSRF: 403 ``csrf_refused`` from the ``X-CSRF-Token`` header only, before any body is read (the
   shared ``csrf.verify`` would parse the form to look for a field);
c. a project id that is not one, or a person who holds no ``user`` word on ``project:<id>`` (the
   access the ``file.upload`` action stands for): the one 404 page, so the word is not revealed; an
   agent token behind the cookie is the existing 401;
d. the rate (``web.upload.rate_per_10min``, read on each request): 429 ``rate_limited`` with
   ``Retry-After``; every request that passes (c) counts, repeats included;
e. the form (422 ``bad_upload``), then the store's own refusals: 413 ``file_too_large``, 422
   ``empty`` / ``not_an_image`` / ``kind_not_supported`` / ``hash_mismatch``, 429 ``held_full``
   with ``Retry-After``; for kind ``snapshot`` also 422 ``snapshot_type`` (not a PNG or JPEG) and
   ``image_refused`` (the server's re-encode refused the picture), and the bound is 2 MiB.

A snapshot is re-encoded by the server in a bounded child (``tl_api.preview.snapshot``) before it
is held: what the client gets back (``sha256``, ``size``) and what is stored is the copy.

The media type comes from the bytes (``tl_core.files.imagesig``), never from the client's header or
file name; the file name is never read, stored or logged.
"""

from __future__ import annotations

import hmac
from typing import Annotated, Any

from fastapi import Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException
from tl_api.auth import PRINCIPAL_KEY, TOKEN_KEY, guard
from tl_api.errors import ApiError
from tl_api.preview.snapshot import reencode_snapshot
from tl_core.auth.module_roles import holder_for_principal, holds_word
from tl_core.auth.types import Principal
from tl_core.files.uploads import (
    KIND_PHOTO,
    KIND_SNAPSHOT,
    PendingUploads,
    Received,
    UploadRefused,
    rate_per_10min,
)

from tl_web import csrf, upload_limit
from tl_web.app import PROJECT_ID
from tl_web.webroute import not_found_page, web_router

router = web_router()

PATH = "/uploads/p/{project}"
UPLOAD_WORD = "user"  # the table word behind ``file.upload``: it creates and works records
ANY_MODULE = "*"
FORM_FIELDS = frozenset({"file", "sha256", "kind"})
NO_STORE = {"Cache-Control": "private, no-store"}
#: refusal reason of the store -> (status, code); ``held_full`` also answers ``Retry-After``
ANSWERS: dict[str, tuple[int, str]] = {
    "too_large": (413, "file_too_large"),
    "empty": (422, "empty"),
    "not_an_image": (422, "not_an_image"),
    "kind_not_supported": (422, "kind_not_supported"),
    "hash_mismatch": (422, "hash_mismatch"),
    "snapshot_type": (422, "snapshot_type"),
    "image_refused": (422, "image_refused"),
    "held_full": (429, "held_full"),
}
MESSAGES = {
    "bad_upload": "send one image as the multipart field file",
    "rate_limited": "too many uploads; try again later",
    "unavailable": "file storage is not configured on this server",
}


def counter_of(request: Request) -> upload_limit.StartCounter:
    """The app's start counter (made on first use; tests may set ``app.state.upload_starts``)."""
    state = request.app.state
    found = getattr(state, "upload_starts", None)
    if found is None:
        found = upload_limit.StartCounter()
        state.upload_starts = found
    return found


async def verify_header(request: Request) -> None:
    """403 ``csrf_refused`` unless the request is ours and carries this session's token in the
    ``X-CSRF-Token`` header. The same origin and token checks as ``csrf.verify``, without its
    fall-back to a form field: that would parse the whole multipart body before refusing."""
    session_token = request.scope.get(TOKEN_KEY)
    supplied = request.headers.get("x-csrf-token")
    if isinstance(session_token, str) and supplied is not None and csrf.origin_matches(request):
        expected = csrf.csrf_token(session_token, request.app.state.web_secret)
        if hmac.compare_digest(supplied.encode("utf-8"), expected.encode("ascii")):
            return
    raise ApiError(403, "csrf_refused", "the request was refused")


def answer(status: int, error: str, message: str, retry_after: int | None = None) -> JSONResponse:
    headers = dict(NO_STORE)
    if retry_after is not None:
        headers["Retry-After"] = str(retry_after)
    return JSONResponse({"error": error, "message": message}, status_code=status, headers=headers)


def _admit(request: Request, project: str) -> Response | None:
    """Steps c and d: the 404 page, the 429 for the rate, or ``None`` to go on."""
    principal: Principal = request.scope[PRINCIPAL_KEY]
    if not PROJECT_ID.fullmatch(project):
        return not_found_page(request)
    with request.app.state.ctx.backend(True) as uow:
        conn = uow.conn()
        holds = holds_word(
            conn,
            holder_for_principal(principal),
            scope=f"project:{project}",
            module=ANY_MODULE,
            word=UPLOAD_WORD,
        )
        limit = rate_per_10min(uow) if holds else 0
    if not holds:
        return not_found_page(request)
    wait = counter_of(request).reserve(principal.actor, limit)
    if wait:
        return answer(429, "rate_limited", MESSAGES["rate_limited"], wait)
    return None


async def _read_form(request: Request) -> tuple[UploadFile, dict[str, str]] | None:
    """The one file and the text fields, or ``None`` for anything that is not that.

    Starlette spools a file part to disk past 1 MiB, so the bytes are never wholly in memory.
    """
    if not request.headers.get("content-type", "").lower().startswith("multipart/form-data"):
        return None
    try:
        form = await request.form(max_files=1, max_fields=2)
    except HTTPException as exc:
        if exc.status_code == 413:  # the body limit counts as the form is read
            raise
        return None  # a second file, too many fields, a part that is too big, a broken form
    files: list[UploadFile] = []
    fields: dict[str, str] = {}
    for name, value in form.multi_items():
        if name not in FORM_FIELDS or name in fields:
            return None
        if name == "file":
            if not isinstance(value, UploadFile) or files:
                return None
            files.append(value)
        elif isinstance(value, str):
            fields[name] = value
        else:
            return None
    if not files:
        return None
    return files[0], fields


def _receive(request: Request, project: str, upload: UploadFile, fields: dict[str, str]) -> Any:
    """Store the upload (own unit of work); a refusal is returned, not raised, so that the sweep
    of the account's expired rows that ``receive`` did first is kept."""
    ctx = request.app.state.ctx
    principal: Principal = request.scope[PRINCIPAL_KEY]
    held = PendingUploads(ctx.objects)
    kind = fields.get("kind", KIND_PHOTO)
    source, declared = upload.file, fields.get("sha256")
    if kind == KIND_SNAPSHOT:  # the re-encode runs before the unit of work: it may take seconds
        try:
            source = held.prepare_snapshot(
                upload.file, declared_sha256=declared, reencode=reencode_snapshot
            )
        except UploadRefused as refused:
            return refused
        declared = None  # the client's hash was compared with the bytes it sent
    with ctx.backend(False) as uow:
        try:
            return held.receive(
                uow,
                actor=principal.actor,
                project=project,
                source=source,
                declared_sha256=declared,
                kind=kind,
            )
        except UploadRefused as refused:
            return refused


@router.post(PATH, dependencies=[Depends(verify_header)])
async def upload(
    request: Request,
    project: str,
    _actor: Annotated[str, Depends(guard("file.upload"))],
) -> Response:
    """Take one image: ``POST /web/uploads/p/{project}``."""
    refusal = await run_in_threadpool(_admit, request, project)
    if refusal is not None:
        return refusal
    if request.app.state.ctx.objects is None:
        return answer(503, "unavailable", MESSAGES["unavailable"])
    form = await _read_form(request)
    if form is None:
        return answer(422, "bad_upload", MESSAGES["bad_upload"])
    upload_file, fields = form
    try:
        result = await run_in_threadpool(_receive, request, project, upload_file, fields)
    finally:
        await upload_file.close()
    if isinstance(result, UploadRefused):
        status, code = ANSWERS[result.reason]
        return answer(status, code, str(result), result.retry_after)
    received: Received = result
    return JSONResponse(
        {
            "upload_id": received.upload_id,
            "sha256": received.sha256,
            "size": received.size,
            "media_type": received.media_type,
            "repeated": received.repeated,
        },
        status_code=201,
        headers=NO_STORE,
    )
