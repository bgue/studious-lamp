"""``/web/me/channels``: "My text and chat" (P2-FIELD T07a).

``GET`` shows the signed-in person's own bindings (adapter, kind word, masked tail, state word,
consent word) and the forms to change them. The ``POST`` routes run the six binding commands of
``tl_mod_channel`` as that person with source ``web``: the command's own checks decide, and a
refusal is raised and mapped by ``WebRoute``. No form names an account, an actor or an adapter
kind: the principal is the signed-in person, and the adapter's address kind is read from the
adapter. A wrong code (an empty ``ConfirmBinding`` result) answers the fixed ``MSG_BAD_CODE``. No
address, code or binding of another account is ever answered; the page holds no JavaScript.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from fastapi import Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from starlette.datastructures import FormData
from tl_api.auth import PRINCIPAL_KEY
from tl_api.commands import command_spec, run_command
from tl_core.auth.types import Principal
from tl_mod_channel.handlers import texts
from tl_mod_channel.handlers.common import services
from tl_mod_channel.handlers.relay import RelayResult
from tl_mod_channel.names import (
    ACTIVE,
    CONSENT_OPTED_IN,
    CONSENT_OPTED_OUT,
    ENDED,
    NOTICES_ONLY,
    PENDING,
)
from tl_mod_channel.views import BindingView, own_bindings

from tl_web import csrf
from tl_web.app import PROJECT_ID, render, request_person
from tl_web.webroute import not_found_page, status_fragment, web_router

if TYPE_CHECKING:
    from tl_core.channels import ChannelAdapter
    from tl_core.services.commands import CommandResult

log = logging.getLogger(__name__)

router = web_router()

PAGE = "/web/me/channels"
SOURCE = "web"
COMPANY = "company"
CHECK = "Check the form."
#: The words of the page (decision envelope): the kind, the state and the consent of a binding.
KIND_WORDS = {"phone_e164": "text number", "chat_user_id": "chat user"}
STATE_WORDS = {
    PENDING: "waiting for the code",
    ACTIVE: "active",
    NOTICES_ONLY: "notices only",
    ENDED: "ended",
}
CONSENT_WORDS = {"none": "not yet", "opted_in": "on", CONSENT_OPTED_OUT: "stopped"}
#: The button of each binding action: (path, label). The code form is the pending block's own.
LABELS = {
    "opt-out": "Stop notices",
    "opt-in": "Start again",
    "notices-only": "Notices only",
    "end": "End",
}


def _text(form: FormData, name: str) -> str:
    raw = form.get(name)
    return raw if isinstance(raw, str) else ""


def _buttons(view: BindingView) -> list[dict[str, str]]:
    """The actions that fit a binding's state (pending shows the code form instead)."""
    if view.state in (PENDING, ENDED):
        paths: list[str] = []
    elif view.consent == CONSENT_OPTED_OUT:
        paths = ["opt-in", "end"]
    else:
        paths = ["opt-out"] + (["notices-only"] if view.state == ACTIVE else []) + ["end"]
    key = view.key or ""
    return [
        {"path": path, "label": LABELS[path], "aria": f"{LABELS[path]} {key}".strip()}
        for path in paths
    ]


def _relay(view: BindingView) -> dict[str, str] | None:
    """The relay button of an active binding that has opted in to notices; its label says what the
    press does (the column is read back, so the page follows it)."""
    if view.state != ACTIVE or view.consent != CONSENT_OPTED_IN:
        return None
    if view.relay_opt_in:
        path, label = "/web/me/relay/off", "Turn off relay texts"
    else:
        path, label = "/web/me/relay/on", "Turn on relay texts"
    return {"path": path, "label": label, "aria": f"{label} {view.key or ''}".strip()}


def _block(view: BindingView) -> dict[str, Any]:
    return {
        "binding_id": view.binding_id,
        "key": view.key or "",
        "adapter": view.adapter,
        "kind": KIND_WORDS.get(view.address_kind, view.address_kind),
        "tail": view.masked_tail or "removed",
        "state": STATE_WORDS.get(view.state, view.state),
        "consent": CONSENT_WORDS.get(view.consent, view.consent),
        "pending": view.state == PENDING,
        "buttons": _buttons(view),
        "relay": _relay(view),
    }


def _adapters() -> Mapping[str, ChannelAdapter]:
    """The installed adapters by name. An adapter that does not load (a test double without the
    dev flag, a name claimed twice) is logged in full and offers nothing: the page says no service
    is set up, and the page never shows the loader's text."""
    try:
        return services().adapters()
    except Exception:
        log.exception("channel adapters did not load; the text and chat page offers none")
        return {}


def _offers() -> list[dict[str, str]]:
    """The adapters the form offers, by name, with the kind word of each."""
    found = _adapters()
    return [
        {"name": name, "kind": KIND_WORDS.get(adapter.capabilities.address_kind, "")}
        for name, adapter in sorted(found.items())
    ]


@router.get("/me/channels")
def channels_page(request: Request) -> Response:
    person = request_person(request)
    if person is None:  # unreachable: the middleware answers a person who is not signed in first
        return status_fragment(request, "Sign in first.", 401)
    with request.app.state.ctx.backend(readonly=True) as uow:
        views = own_bindings(uow.conn(), person)
    return render(request, "channels.html", blocks=[_block(v) for v in views], offers=_offers())


def _submit(
    request: Request, name: str, fields: dict[str, Any], *, scope: str = COMPANY
) -> CommandResult | None:
    """Run one command as the signed-in person; ``None`` when the form does not build it.

    The principal's actor is the only account; a field the form sends that is not one of ``fields``
    is never read. A refusal of the command is raised, not caught: ``WebRoute`` answers it."""
    principal: Principal = request.scope[PRINCIPAL_KEY]
    spec = command_spec(name)
    assert spec is not None  # the module's commands are in the table
    try:
        built = spec.model.model_validate(
            {"actor": principal.actor, "source": SOURCE, "scope": scope, **fields}
        )
    except ValidationError:
        return None  # the error is not read: no value is echoed
    return run_command(
        request.app.state.ctx, spec, built, principal=principal, path=request.url.path
    )


def _start(request: Request, form: FormData) -> Response:
    name = _text(form, "adapter")
    adapter = _adapters().get(name)
    if adapter is None:
        return status_fragment(request, texts.MSG_ADAPTER, 422)
    result = _submit(
        request,
        "StartBinding",
        {
            "address_kind": adapter.capabilities.address_kind,
            "address": _text(form, "address"),
            "adapter_instance": name,
        },
    )
    if result is None:
        return status_fragment(request, CHECK, 422)
    return RedirectResponse(PAGE, status_code=303)


def _confirm(request: Request, form: FormData) -> Response:
    result = _submit(request, "ConfirmBinding", {"code": _text(form, "code")})
    if result is None:
        return status_fragment(request, CHECK, 422)
    if not result.events:  # a wrong, expired or voided code: the same reply for every cause
        return status_fragment(request, texts.MSG_BAD_CODE, 422)
    return RedirectResponse(PAGE, status_code=303)


def _by_binding(request: Request, form: FormData, name: str, *, optional: bool) -> Response:
    """Run a command on one binding named in the form. ``optional`` lets the id be absent (the
    command then acts on every live binding of the person)."""
    binding_id = _text(form, "binding_id") or None
    if binding_id is None and not optional:
        return status_fragment(request, CHECK, 422)
    if _submit(request, name, {"binding_id": binding_id}) is None:
        return status_fragment(request, CHECK, 422)
    return RedirectResponse(PAGE, status_code=303)


@router.post("/me/channels/start", dependencies=[Depends(csrf.verify)])
async def start(request: Request) -> Response:
    form = await request.form()
    return await run_in_threadpool(_start, request, form)


@router.post("/me/channels/confirm", dependencies=[Depends(csrf.verify)])
async def confirm(request: Request) -> Response:
    form = await request.form()
    return await run_in_threadpool(_confirm, request, form)


@router.post("/me/channels/opt-out", dependencies=[Depends(csrf.verify)])
async def opt_out(request: Request) -> Response:
    form = await request.form()
    return await run_in_threadpool(_by_binding, request, form, "OptOut", optional=True)


@router.post("/me/channels/opt-in", dependencies=[Depends(csrf.verify)])
async def opt_in(request: Request) -> Response:
    form = await request.form()
    return await run_in_threadpool(_by_binding, request, form, "OptIn", optional=True)


@router.post("/me/channels/end", dependencies=[Depends(csrf.verify)])
async def end(request: Request) -> Response:
    form = await request.form()
    return await run_in_threadpool(_by_binding, request, form, "EndBinding", optional=False)


@router.post("/me/channels/notices-only", dependencies=[Depends(csrf.verify)])
async def notices_only(request: Request) -> Response:
    form = await request.form()
    return await run_in_threadpool(_by_binding, request, form, "SetNoticesOnly", optional=False)


@router.post("/me/relay/on", dependencies=[Depends(csrf.verify)])
async def relay_on(request: Request) -> Response:
    form = await request.form()
    return await run_in_threadpool(_by_binding, request, form, "OptInRelay", optional=False)


@router.post("/me/relay/off", dependencies=[Depends(csrf.verify)])
async def relay_off(request: Request) -> Response:
    form = await request.form()
    return await run_in_threadpool(_by_binding, request, form, "OptOutRelay", optional=False)


def _relay_thread(request: Request, project: str, record_id: str, message_id: str) -> Response:
    """Send one of the viewer's messages as text; the tab answers with the counts. A refusal is
    raised (``WebRoute`` shows the command's fixed text). A bad project name is the 404 page."""
    if not PROJECT_ID.fullmatch(project):
        return not_found_page(request)
    result = _submit(
        request,
        "RelayThreadMessage",
        {"record_id": record_id, "message_id": message_id},
        scope=f"project:{project}",
    )
    if result is None:
        return status_fragment(request, CHECK, 422)
    sent = notsent = 0
    if isinstance(result, RelayResult):
        sent = sum(result.by_route.values())
        notsent = sum(result.not_sent.values())
    target = f"/web/p/{project}/records/{quote(record_id)}"
    return RedirectResponse(f"{target}?tab=thread&sent={sent}&notsent={notsent}", status_code=303)


@router.post(
    "/p/{project}/records/{record_id}/thread/{message_id}/relay",
    dependencies=[Depends(csrf.verify)],
)
async def relay_thread(request: Request, project: str, record_id: str, message_id: str) -> Response:
    return await run_in_threadpool(_relay_thread, request, project, record_id, message_id)
