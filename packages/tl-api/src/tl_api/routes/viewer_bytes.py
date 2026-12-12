"""``GET /viewer-bytes/{token}``: the bytes of a stored model, for the viewer's origin (ADR-0033).

The route is outside ``/web``, so the session cookie is never sent and none is set. The token in
the path is the only credential: ``verify_token`` checks signature and expiry, then the class
filter runs again AS THE ISSUING ACCOUNT (``Claims.account``). An account that is disabled, an
agent that is stopped, a file the account can no longer read, a file of another project than the
token's, a reader without the Models view word ``models.view`` now (the word is read again at
redemption, so a token issued before it was revoked fails), a file over ``viewer.bytes_max_size``
or one that is not ``available`` is the same 404 as a bad token. The 404 has one status, one body
and one header set, with and without ``Range``.

Every answer, the 404 included, carries the same CORS and cache headers (``common_headers``): the
viewer origin exactly (none when no origin is mounted), ``Vary: Origin``, never credentials and
never ``*``. ``OPTIONS`` is the same for every token and reads none. One range per request.

The route is included by ``create_app`` only when the web is mounted, and the middleware opens the
path only then. The key is ``app.state.viewer_bytes_key``, computed once by ``tl_web.app.mount``.
The access log never holds the token (``tl_api.main`` redacts the path); this module logs only
``token_id``.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Iterator, MutableMapping
from dataclasses import dataclass
from typing import Any, BinaryIO

from fastapi import APIRouter, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import Connection
from starlette.types import Receive, Scope, Send
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_principal, normalise_word, require_word
from tl_core.auth.queries import find_account
from tl_core.auth.sessions import demo_usable, principal_of
from tl_core.auth.types import Principal
from tl_core.confidentiality import Viewer, use_viewer, viewer_for
from tl_core.files.queries import FileInfo, get_file
from tl_core.services.agent_stop import is_stopped
from tl_core.services.errors import ServiceError
from tl_core.settings import value_of
from tl_core.viewer.bytes_token import (
    MAX_TTL_SECONDS,
    MIN_TTL_SECONDS,
    Claims,
    token_id,
    verify_token,
)
from tl_mod_models.names import VIEW

from tl_api.auth import Forbidden

log = logging.getLogger("tl_api.viewer_bytes")

router = APIRouter(include_in_schema=False)

PATH = "/viewer-bytes/{token:path}"
KEY_TTL = "viewer.bytes_ttl_seconds"
KEY_MAX_SIZE = "viewer.bytes_max_size"
KEY_PUBLIC_BASE_URL = "api.public_base_url"
DEFAULT_TTL = 300
DEFAULT_MAX_SIZE = 2_147_483_648
MAX_SIZE_BOUND = 8_589_934_592
CHUNK = 1024 * 1024
#: The one body of every refusal.
NOT_FOUND = b"not found"
EXPOSE = "Accept-Ranges, Content-Length, Content-Range"
_RANGE = re.compile(r"bytes=(\d*)-(\d*)")


def bytes_ttl(conn: Connection) -> int:
    """``viewer.bytes_ttl_seconds`` read now; a missing or out-of-bounds value is the default."""
    value: Any = value_of(conn, KEY_TTL)
    ok = type(value) is int and MIN_TTL_SECONDS <= value <= MAX_TTL_SECONDS
    return value if ok else DEFAULT_TTL


def bytes_max_size(conn: Connection) -> int:
    """``viewer.bytes_max_size`` read now; a missing or out-of-bounds value is the default."""
    value: Any = value_of(conn, KEY_MAX_SIZE)
    ok = type(value) is int and 1 <= value <= MAX_SIZE_BOUND
    return value if ok else DEFAULT_MAX_SIZE


def public_base_url(conn: Connection) -> str:
    """``api.public_base_url`` without a trailing slash, or ``""`` when it is unset."""
    value: Any = value_of(conn, KEY_PUBLIC_BASE_URL)
    return value.rstrip("/") if isinstance(value, str) else ""


def principal_of_account(conn: Connection, account_id: str) -> Principal | None:
    """The principal the account was when it signed in, read now, or ``None`` when it cannot
    read: an unknown or disabled account, an unusable demo account or a stopped agent."""
    found = find_account(conn, account_id=account_id)
    if found is None or found.status != "active" or not demo_usable(found.username):
        return None
    via = "agent_token" if found.kind == "agent" else "session"
    principal = principal_of(found.account_id, found.username, found.kind, found.roles, via)
    if principal.kind == "agent" and is_stopped(conn, principal.actor):
        return None
    return principal


def viewer_of_account(conn: Connection, account_id: str) -> Viewer | None:
    """The viewer the account was when it signed in, read now, or ``None`` when it cannot read
    (``principal_of_account``). The viewer is the one ``AuthenticationMiddleware`` uses
    (``viewer_for`` of the account's principal)."""
    principal = principal_of_account(conn, account_id)
    return None if principal is None else viewer_for(principal)


def may_view_models(ctx: Any, conn: Connection, principal: Principal, project: str) -> bool:
    """Whether the principal holds the Models view word ``models.view`` on the project: the same
    checks ``GET /models`` makes (the authorizer and the legacy hook for the action, then
    ``require_word``). "Same word, same read" (ADR-0023 as amended): ``viewer/open`` and this route
    read a model's bytes only for a reader who may list the model."""
    resource = f"/web/p/{project}/viewer/open"  # a fixed path: the token never reaches a hook
    try:
        ctx.authorizer.authorize(principal, VIEW, resource)
        ctx.authorize(principal.actor, VIEW, resource)
        require_word(
            conn,
            holder_for_principal(principal),
            scope=f"project:{project}",
            module="models",
            word=normalise_word(VIEW),
            what=VIEW,
        )
    except (ForbiddenError, Forbidden):  # ``Forbidden`` is the legacy hook's refusal
        return False
    return True


def origin_of(request: Request) -> str:
    """The viewer origin the policy header was built from (``tl_web.app`` keeps it on
    ``app.state.viewer``), else ``""``."""
    return str(getattr(getattr(request.app.state, "viewer", None), "origin", "") or "")


def common_headers(origin: str) -> dict[str, str]:
    """The headers of every answer of the route."""
    headers = {
        "Vary": "Origin",
        "Access-Control-Expose-Headers": EXPOSE,
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Type": "application/octet-stream",
        "Accept-Ranges": "bytes",
    }
    if origin:
        headers["Access-Control-Allow-Origin"] = origin
    return headers


class Unsatisfiable(Exception):
    """The ``Range`` header names no byte of the file, or more than one range."""


def parse_range(header: str | None, size: int) -> tuple[int, int] | None:
    """``(first, last)`` of the one range asked, ``None`` for no range (or one to ignore, such as
    another unit or a malformed spec); ``Unsatisfiable`` for several ranges or one past the end."""
    if header is None or not header.lower().startswith("bytes="):
        return None
    if "," in header:
        raise Unsatisfiable
    found = _RANGE.fullmatch(header.strip().lower())
    if found is None:
        return None
    first, last = found.groups()
    if first == "" and last == "":
        return None
    if first == "":  # a suffix: the last n bytes
        count = int(last)
        if count == 0 or size == 0:
            raise Unsatisfiable
        return max(size - count, 0), size - 1
    start = int(first)
    end = size - 1 if last == "" else min(int(last), size - 1)
    if last != "" and int(last) < start:
        return None  # not a range at all
    if start >= size:
        raise Unsatisfiable
    return start, end


def _refusal(origin: str, status: int = 404) -> Response:
    return Response(NOT_FOUND, status_code=status, headers=common_headers(origin))


@dataclass
class _Plan:
    info: FileInfo
    span: tuple[int, int] | None  # the one range asked, else the whole file
    data: BinaryIO | None  # open for a GET that will be served
    unsatisfiable: bool = False


def _plan(request: Request, claims: Claims, *, want_data: bool) -> _Plan | None:
    """Read the file as the issuing account, or ``None`` for every refusal."""
    ctx = request.app.state.ctx
    service = ctx.files
    if service is None:
        return None
    with ctx.backend(True) as uow:
        principal = principal_of_account(uow.conn(), claims.account)
        # the word is read again at redemption: a token issued before it was revoked fails
        if principal is None or not may_view_models(ctx, uow.conn(), principal, claims.project):
            return None
        viewer = viewer_for(principal)
        scope = f"project:{claims.project}"
        with use_viewer(viewer):
            try:
                info = get_file(uow, scope, claims.file_id)
            except ServiceError:
                return None
            if info.status != "available" or info.size > bytes_max_size(uow.conn()):
                return None
            try:
                span = parse_range(request.headers.get("range"), info.size)
            except Unsatisfiable:
                return _Plan(info, None, None, unsatisfiable=True)
            data = None
            if want_data:
                try:
                    data = service.open_file(uow, scope, claims.file_id, actor=viewer.actor).data
                except ServiceError:
                    return None
    return _Plan(info, span, data)


def _slice(data: BinaryIO, first: int, count: int, tid: str) -> Iterator[bytes]:
    sent = 0
    try:
        if first and data.seekable():
            data.seek(first)
        else:
            skip = first
            while skip > 0 and (chunk := data.read(min(CHUNK, skip))):
                skip -= len(chunk)
        while sent < count and (chunk := data.read(min(CHUNK, count - sent))):
            sent += len(chunk)
            yield chunk
    finally:
        data.close()
        log.info("viewer bytes: token_id=%s status=served bytes=%d", tid, sent)


class _ClosingStream(StreamingResponse):
    """A stream that closes the open object however the response ends: the generator closes it
    only once it has started, and a client that goes away before the first chunk never starts it."""

    def __init__(
        self,
        data: BinaryIO,
        content: Iterator[bytes],
        *,
        status_code: int,
        headers: MutableMapping[str, str],
    ) -> None:
        super().__init__(content, status_code=status_code, headers=headers)
        self._data = data

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._data.close()  # idempotent: the generator's own close may have run


@router.options(PATH)
def preflight(request: Request, token: str) -> Response:
    """The same answer for every token: the path value is never read."""
    headers = common_headers(origin_of(request))
    headers["Access-Control-Allow-Methods"] = "GET, HEAD"
    headers["Access-Control-Allow-Headers"] = "Range"
    headers["Access-Control-Max-Age"] = "600"
    return Response(status_code=204, headers=headers)


@router.api_route(PATH, methods=["GET", "HEAD"])
def serve(request: Request, token: str) -> Response:
    origin = origin_of(request)
    tid = token_id(token)
    key = request.app.state.viewer_bytes_key
    claims = verify_token(key, token, now=int(time.time()))
    plan = None if claims is None else _plan(request, claims, want_data=request.method == "GET")
    if plan is None:
        log.info("viewer bytes: token_id=%s status=404 bytes=0", tid)
        return _refusal(origin)
    size = plan.info.size
    headers = common_headers(origin)
    if plan.unsatisfiable:  # several ranges, or one past the end
        headers["Content-Range"] = f"bytes */{size}"
        log.info("viewer bytes: token_id=%s status=416 bytes=0", tid)
        return Response(status_code=416, headers=headers)
    first, last = plan.span if plan.span is not None else (0, size - 1)
    count = last - first + 1 if size else 0
    status = 200 if plan.span is None else 206
    headers["Content-Length"] = str(count)
    if plan.span is not None:
        headers["Content-Range"] = f"bytes {first}-{last}/{size}"
    if request.method == "HEAD" or plan.data is None:
        log.info("viewer bytes: token_id=%s status=%d bytes=0", tid, status)
        return Response(status_code=status, headers=headers)
    return _ClosingStream(
        plan.data, _slice(plan.data, first, count, tid), status_code=status, headers=headers
    )


__all__ = [
    "bytes_max_size",
    "bytes_ttl",
    "may_view_models",
    "principal_of_account",
    "public_base_url",
    "router",
    "viewer_of_account",
]
