"""``POST /web/p/{project}/viewer/open``: a fragment in, the open packet out (ADR-0033, 1, 2, 4).

The bridge posts the form field ``fragment`` with ``X-CSRF-Token``. The order is fixed: the CSRF
check, then the count (every call is counted before anything is resolved, a refused one too, and
never refunded), then ``pane_for`` (off for any reason is the refusal), then the Models view word
``models.view`` (a reader without it is the refusal, as for ``GET /models``), then
``resolve_fragment`` as the signed-in reader, then ``build_open_packet``. Every refusal, whatever
the cause (pane off, no ``models.view``, malformed, hidden, missing, unknown, another project, a
stored drawing, a retired model, a packet that cannot be built, no public address to sign for) is
ONE answer: 404, ``REFUSAL_TEXT``, the same headers; the route writes nothing. Over the limit is one
429 with a fixed text and ``Retry-After``, the same for any fragment.
``POST /p/{project}/viewer/records`` (the bridge's list, ADR-0033 decision 9) follows the same
order with its own counter and answers the first page of the records that sit at the fragment's
model, or the one refusal.

The packet is the JSON the bridge hands to the viewer unchanged. Each stored source is a signed
address ``<api.public_base_url>/viewer-bytes/<token>`` (the request's own base URL in dev and test
when the setting is unset). The key is ``app.state.viewer_bytes_key``, made once at mount. The log
holds the actor, project, model, file, expiry and ``token_id`` of an issue, never the token.
"""

from __future__ import annotations

import logging
import time
from dataclasses import replace

from fastapi import Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, PlainTextResponse
from tl_api.auth import PRINCIPAL_KEY, TOKEN_KEY
from tl_api.ratelimit import client_key
from tl_api.routes.locations import FragmentNotAvailable
from tl_api.routes.viewer_bytes import bytes_max_size, bytes_ttl, may_view_models, public_base_url
from tl_core.auth.errors import ForbiddenError
from tl_core.confidentiality import viewer_for
from tl_core.locators.contract import BadCursor, LocatorUnavailable
from tl_core.viewer.bytes_token import issue_token, token_id
from tl_core.viewer.pane import in_dev, navigation_visible
from tl_mod_models.packet import PacketError, build_open_packet
from tl_mod_models.resolve import REFUSAL_TEXT, resolve_fragment

from tl_web import csrf, scan_limit
from tl_web.app import PROJECT_ID, pane_for, render, request_person
from tl_web.reads import WebReadClient
from tl_web.webroute import web_router

log = logging.getLogger(__name__)

router = web_router()

#: Calls per session and per client address in ``scan_limit.WINDOW_S`` (10 minutes). A person
#: opens a place once a click and the viewer asks again only when a packet runs out, so 60 is
#: generous for one session; the address limit is four times that because a site office shares one
#: address among several people behind one proxy (it stays a second layer behind the session).
OPEN_LIMIT_SESSION = 60
OPEN_LIMIT_ADDRESS = 240
LIMITED_TEXT = "Too many requests. Wait a few minutes and try again."
NO_STORE = {"Cache-Control": "no-store"}
CAPABILITY = "navigate"


def counter_of(request: Request) -> scan_limit.MissCounter:
    """The app's open counter (made on first use; tests may set ``app.state.viewer_opens``)."""
    state = request.app.state
    found = getattr(state, "viewer_opens", None)
    if found is None:
        found = scan_limit.MissCounter(
            session_limit=OPEN_LIMIT_SESSION, address_limit=OPEN_LIMIT_ADDRESS
        )
        state.viewer_opens = found
    return found  # type: ignore[no-any-return]


def records_counter_of(request: Request) -> scan_limit.MissCounter:
    """The records counter: the same two limits as the open counter, its own budget."""
    state = request.app.state
    found = getattr(state, "viewer_records", None)
    if found is None:
        found = scan_limit.MissCounter(
            session_limit=OPEN_LIMIT_SESSION, address_limit=OPEN_LIMIT_ADDRESS
        )
        state.viewer_records = found
    return found  # type: ignore[no-any-return]


def refusal() -> Response:
    """The one answer to every refusal."""
    return PlainTextResponse(REFUSAL_TEXT, status_code=404, headers=NO_STORE)


def limited(wait: int) -> Response:
    return PlainTextResponse(
        LIMITED_TEXT, status_code=429, headers={**NO_STORE, "Retry-After": str(wait)}
    )


def _open(request: Request, project: str, fragment: str | None) -> Response:
    token = request.scope.get(TOKEN_KEY)
    app = request.app
    wait, _ = counter_of(request).reserve(
        token if isinstance(token, str) else "",
        client_key(request.scope, app.state.ctx.settings.trusted_proxy_header),
    )  # counted first, never refunded
    if wait > 0:
        return limited(wait)
    person = request_person(request)
    principal = request.scope.get(PRINCIPAL_KEY)
    if (
        fragment is None
        or principal is None
        or not PROJECT_ID.fullmatch(project)
        or not pane_for(app, project, person)
    ):
        return refusal()
    now = int(time.time())
    key = app.state.viewer_bytes_key
    with app.state.ctx.backend(readonly=True) as uow:
        # "same word, same read" (ADR-0023): the Models view word, as ``GET /models`` asks it
        if not may_view_models(app.state.ctx, uow.conn(), principal, project):
            return refusal()
        resolved = resolve_fragment(
            uow, f"project:{project}", fragment, viewer=viewer_for(principal)
        )
        if resolved is None:
            return refusal()
        conn = uow.conn()
        cap = bytes_max_size(conn)
        # a file the bytes route would refuse (over the cap) is left out before any token is issued
        resolved = replace(
            resolved, stored_files=tuple(f for f in resolved.stored_files if f.size <= cap)
        )
        ttl = bytes_ttl(conn)
        base = public_base_url(conn) or (str(request.base_url).rstrip("/") if in_dev() else "")
        capabilities = (CAPABILITY,) if navigation_visible(conn, project, person) else ()

    def sign(file_id: str) -> str:
        if not base:
            raise PacketError
        signed = issue_token(
            key,
            file_id=file_id,
            project=project,
            account=principal.account_id,
            issued_at=now,
            ttl_seconds=ttl,
        )
        log.info(
            "viewer open: actor=%s project=%s model=%s file=%s expires=%d token_id=%s",
            principal.actor,
            project,
            resolved.model.id,
            file_id,
            now + ttl,
            token_id(signed),
        )
        return f"{base}/viewer-bytes/{signed}"

    try:
        packet = build_open_packet(resolved, sign=sign, capabilities=capabilities, ttl_seconds=ttl)
    except PacketError:
        return refusal()
    return JSONResponse(packet, headers=NO_STORE)


def _records(request: Request, project: str, fragment: str | None) -> Response:
    token = request.scope.get(TOKEN_KEY)
    app = request.app
    wait, _ = records_counter_of(request).reserve(
        token if isinstance(token, str) else "",
        client_key(request.scope, app.state.ctx.settings.trusted_proxy_header),
    )  # counted first, never refunded
    if wait > 0:
        return limited(wait)
    person = request_person(request)
    principal = request.scope.get(PRINCIPAL_KEY)
    if (
        fragment is None
        or principal is None
        or not PROJECT_ID.fullmatch(project)
        or not pane_for(app, project, person)
    ):
        return refusal()
    with app.state.ctx.backend(readonly=True) as uow:
        # navigation off for any reason: the one refusal, and the read is never called
        if not navigation_visible(uow.conn(), project, person):
            return refusal()
    client = WebReadClient(
        app.state.ctx,
        principal,
        path=request.url.path,
        referrers_key=getattr(app.state, "referrers_cursor_key", None),
    )
    try:
        body = client.referrers(project, fragment)
    except (ForbiddenError, FragmentNotAvailable, LocatorUnavailable, BadCursor):
        return refusal()  # malformed included: FragmentMalformed is a FragmentNotAvailable
    # only server-built links reach the viewer's list; a row whose link is not a record page is
    # dropped
    rows = [row for row in body.rows if row.link.startswith("/web/p/")]
    page = render(
        request,
        "viewer_records.html",
        rows=rows,
        message=body.message,
        more=body.next_cursor is not None,
    )
    page.headers["Cache-Control"] = "no-store"
    return page


async def _fragment(request: Request) -> str | None:
    try:
        raw = (await request.form()).get("fragment")
    except Exception:  # a body that is not a form is a fragment that is not there
        return None
    return raw if isinstance(raw, str) else None


@router.post("/p/{project}/viewer/open", dependencies=[Depends(csrf.verify)])
async def viewer_open(request: Request, project: str) -> Response:
    fragment = await _fragment(request)
    return await run_in_threadpool(_open, request, project, fragment)


@router.post("/p/{project}/viewer/records", dependencies=[Depends(csrf.verify)])
async def viewer_records(request: Request, project: str) -> Response:
    fragment = await _fragment(request)
    return await run_in_threadpool(_records, request, project, fragment)
