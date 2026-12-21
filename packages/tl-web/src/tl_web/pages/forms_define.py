"""Define a form in the browser: ``/web/forms/define`` (P2-SITEFORMS T1).

A signed-in person pastes a format 3 template as JSON, presses Check (the problems, by question id,
or "No problems"; nothing is written), Save draft (``DraftFormTemplate``, company scope) and then
Publish on the saved draft (``PublishFormTemplate``). Each command is the module's own and carries
its own access word; a refusal is the status line with the command's own text, and no pasted value
is put in a status line, a log or a redirect. The page is a plain form POST that re-renders the
page with the result; it holds no script.
"""

from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from tl_api.auth import PRINCIPAL_KEY, guard
from tl_api.commands import command_spec, run_command
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.types import Principal
from tl_mod_forms.errors import (
    FormsError,
    FormStateError,
    RecordNotFoundError,
    StaleVersionError,
)
from tl_mod_forms.question_check import question_problems

from tl_web import csrf
from tl_web.app import render
from tl_web.webroute import web_router

router = web_router()
Reader = Annotated[str, Depends(guard("forms.read"))]

SOURCE = "web"
#: Under the app's /web body cap (``tl_api.auth.BODY_LIMITS``, 64 KiB), as ``MAX_ANSWERS_JSON``.
MAX_TEMPLATE_JSON = 60_000
#: The longest key name the page echoes back (a longer one is cut to this).
MAX_KEY_NAME = 80
TOO_LONG = "the template did not come through; reload the page and try again"
NOT_A_TEMPLATE = "the template is not a JSON object with a title and a list of fields"
#: One text for a template that is missing, hidden from this person, or of another scope.
NO_TEMPLATE = "no such template"
#: The keys of ``DraftFormTemplate`` a person may send (the command's own envelope is not one).
TEMPLATE_KEYS = (
    "title",
    "format_version",
    "fields",
    "form_code",
    "bound_record_type",
    "answer_class",
    "intake",
    "purpose",
    "accepts_as",
    "numbering_code",
    "channels",
)


def _page(
    request: Request,
    raw: str,
    code: int = 200,
    *,
    message: str | None = None,
    error: bool = False,
    problems: list[str] | None = None,
    template_id: str = "",
    key: str = "",
    expected_version: str = "",
) -> Response:
    """The definition page with the pasted text (escaped by the template), the result, and the
    publish form when a saved draft is on the page (with the version the draft was saved at)."""
    return render(
        request,
        "forms/define.html",
        code,
        template_json=raw,
        message=message,
        error=error,
        problems=problems,
        template_id=template_id,
        key=key,
        expected_version=expected_version,
    )


def _refusal(
    request: Request,
    raw: str,
    exc: Exception,
    *,
    template_id: str = "",
    key: str = "",
    expected_version: str = "",
) -> Response:
    """The command's refusal as the status line: its fixed text, never a pasted value. A missing
    template answers the one text whether it is absent or hidden."""
    if isinstance(exc, RecordNotFoundError):
        code, text = 422, NO_TEMPLATE
    elif isinstance(exc, FormStateError | StaleVersionError):
        code, text = 409, str(exc)
    elif isinstance(exc, ForbiddenError):
        code, text = 403, str(exc)
    else:
        code, text = 422, str(exc)
    return _page(
        request,
        raw,
        code,
        message=text,
        error=True,
        template_id=template_id,
        key=key,
        expected_version=expected_version,
    )


def _model(request: Request, raw: str) -> tuple[Any, str | None]:
    """The ``DraftFormTemplate`` built from the pasted template: ``(model, None)``, or
    ``(None, line)`` with the status line that refuses the paste (its shape, an unknown key, or
    the command model's first error text, which never names the input)."""
    try:
        found = json.loads(raw)
    except (ValueError, RecursionError):  # not JSON, or nested past the parser's depth
        return None, NOT_A_TEMPLATE
    if not isinstance(found, dict):
        return None, NOT_A_TEMPLATE
    for key in found:  # pyright: ignore[reportUnknownVariableType]
        if key not in TEMPLATE_KEYS:
            shown = str(key)[:MAX_KEY_NAME]  # pyright: ignore[reportUnknownArgumentType]
            return None, f"the template has a key the page does not know: {shown}"
    body: dict[str, Any] = {k: v for k, v in found.items() if v is not None}  # pyright: ignore[reportUnknownVariableType]
    fields = body.get("fields")
    if not isinstance(body.get("title"), str) or not isinstance(fields, list):
        return None, NOT_A_TEMPLATE
    if not all(isinstance(f, dict) for f in fields):  # pyright: ignore[reportUnknownVariableType]
        return None, NOT_A_TEMPLATE
    spec = command_spec("DraftFormTemplate")
    assert spec is not None  # the module's commands are in the table
    principal: Principal = request.scope[PRINCIPAL_KEY]
    try:
        model = spec.model.model_validate(
            {"actor": principal.actor, "source": SOURCE, "scope": "company", **body}
        )
    except ValidationError as exc:
        return None, str(exc.errors()[0]["msg"])
    return model, None


async def _text(request: Request) -> tuple[str, str, str]:
    """``(template_json, template_id, expected_version)`` of the form; a field that is not text
    is empty."""
    values = await request.form()
    fields = [values.get(name, "") for name in ("template_json", "template_id", "expected_version")]
    raw, template_id, expected = (v if isinstance(v, str) else "" for v in fields)
    return raw, template_id, expected


def _check(request: Request, raw: str) -> Response:
    model, line = _model(request, raw)
    if model is None:
        return _page(request, raw, 422, message=line, error=True)
    problems = question_problems(
        model.fields,
        fmt=model.format_version,
        answer_class=model.answer_class,
        message="message" in model.channels,
    )
    return _page(request, raw, problems=problems)


def _draft(request: Request, raw: str) -> Response:
    model, line = _model(request, raw)
    if model is None:
        return _page(request, raw, 422, message=line, error=True)
    spec = command_spec("DraftFormTemplate")
    assert spec is not None
    principal: Principal = request.scope[PRINCIPAL_KEY]
    try:
        result = run_command(
            request.app.state.ctx, spec, model, principal=principal, path=request.url.path
        )
    except (FormsError, ForbiddenError, RecordNotFoundError) as exc:
        return _refusal(request, raw, exc)
    key = result.key or result.stream_id
    version = "" if result.version is None else str(result.version)
    return _page(
        request,
        raw,
        message=f"Saved {key} as a draft",
        template_id=str(result.stream_id),
        key=key,
        expected_version=version,
    )


def _publish(request: Request, raw: str, template_id: str, expected: str) -> Response:
    spec = command_spec("PublishFormTemplate")
    assert spec is not None
    principal: Principal = request.scope[PRINCIPAL_KEY]
    version = int(expected) if expected.isdigit() else None
    try:
        command = spec.model.model_validate(
            {
                "actor": principal.actor,
                "source": SOURCE,
                "scope": "company",
                "template_id": template_id,
                "expected_version": version,
            }
        )
    except ValidationError as exc:
        return _page(
            request,
            raw,
            422,
            message=str(exc.errors()[0]["msg"]),
            error=True,
            template_id=template_id,
            expected_version=expected,
        )
    try:
        result = run_command(
            request.app.state.ctx, spec, command, principal=principal, path=request.url.path
        )
    except (FormsError, ForbiddenError, RecordNotFoundError) as exc:
        return _refusal(request, raw, exc, template_id=template_id, expected_version=expected)
    key = result.key or result.stream_id
    return _page(request, raw, message=f"Published {key}", key=key)


@router.get("/forms/define")
async def define_page(request: Request, _actor: Reader) -> Response:
    return _page(request, "")


@router.post("/forms/define/check", dependencies=[Depends(csrf.verify)])
async def check(request: Request, _actor: Reader) -> Response:
    raw, _template_id, _expected = await _text(request)
    if len(raw) > MAX_TEMPLATE_JSON:
        return _page(request, "", 422, message=TOO_LONG, error=True)
    return _check(request, raw)


@router.post("/forms/define/draft", dependencies=[Depends(csrf.verify)])
async def save_draft(request: Request, _actor: Reader) -> Response:
    raw, _template_id, _expected = await _text(request)
    if len(raw) > MAX_TEMPLATE_JSON:
        return _page(request, "", 422, message=TOO_LONG, error=True)
    return await run_in_threadpool(_draft, request, raw)


@router.post("/forms/define/publish", dependencies=[Depends(csrf.verify)])
async def publish(request: Request, _actor: Reader) -> Response:
    raw, template_id, expected = await _text(request)
    if len(raw) > MAX_TEMPLATE_JSON:
        return _page(request, "", 422, message=TOO_LONG, error=True)
    return await run_in_threadpool(_publish, request, raw, template_id, expected)
