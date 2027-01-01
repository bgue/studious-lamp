"""``mount(app)``: the ``/web`` routes, static files and security headers (spec web-client-i1).

Every answer under ``/web`` carries the same headers (CSP without inline script or style,
``nosniff``, ``Referrer-Policy``, ``Cache-Control: no-store`` unless a handler set its own). The
middleware is pure ASGI and wraps the whole middleware stack (``mount`` wraps
``build_middleware_stack``), so a 303 or 401 from the authentication middleware, a 413 from the
body limit, a 404 from the router and a 500 answered by Starlette's outermost error middleware are
covered too, with the one header set below (P2-Q10).
"""

from __future__ import annotations

import logging
import mimetypes
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, FastAPI, Form, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from tl_api.auth import PRINCIPAL_KEY, TOKEN_KEY, WEB_SIGN_IN, guard
from tl_api.context import ApiContext, get_ctx
from tl_api.errors import body_for
from tl_api.routes import auth as auth_routes
from tl_core.auth import sessions
from tl_core.auth.env import current_env
from tl_core.auth.errors import AuthBusyError
from tl_core.viewer.bytes_token import derive_key
from tl_core.viewer.pane import configured_entry_path, origin_status, pane_visible
from tl_mod_models.referrers import derive_cursor_key

from tl_web import csrf, session
from tl_web.routers import page_routers

log = logging.getLogger(__name__)
HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"

#: The policy of the spec (section 5): no inline script, no inline style, no framing of us. Its one
#: variable part is ``frame-src`` (ADR-0033 decision 5): the viewer's origin, or nothing.
CSP_BASE = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "worker-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
    "form-action 'self'"
)


def build_csp(origin: str | None) -> str:
    """The policy for a viewer ``origin`` (``frame-src <origin>``), or without one (``'none'``).

    Nothing else in the policy depends on it: no record, model, locator or request adds an origin,
    and a page gains no ``connect-src`` or ``img-src`` host.
    """
    return f"{CSP_BASE}; frame-src {origin}" if origin else f"{CSP_BASE}; frame-src 'none'"


#: The policy of an app with no viewer origin (the default).
CSP = build_csp(None)
SECURITY_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"content-security-policy", CSP.encode("ascii")),
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"same-origin"),
)
#: The scan area: its own referrer policy.
SCAN_AREA = "/web/q"
#: The only addresses a sign-in may return to, each a full match (gate A-G2: a closed list).
_P = r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}"  # a project id
_K = _P  # a record key or template id
NEXT_PATTERNS = (
    re.compile(r"/web/q/[A-Z0-9]{16}"),
    re.compile(rf"/web/p/{_P}/records/{_K}"),
    re.compile(rf"/web/p/{_P}/today"),
    re.compile(rf"/web/p/{_P}/my-work"),
    re.compile(rf"/web/p/{_P}/assignments/{_K}"),
    re.compile(rf"/web/p/{_P}/travelers/{_K}"),
    re.compile(rf"/web/forms/my\?project={_P}"),
    re.compile(rf"/web/forms/t/{_K}\?project={_P}(&fill=[0-9a-f]{{20}})?"),
    re.compile(rf"/web/forms/for/{_K}\?project={_P}(&stage=[a-z_]{{1,32}})?"),
)
NO_REFERRER = (b"referrer-policy", b"no-referrer")
#: A page that hosts a form sends ``strict-origin``: no path or query leaves, and the browser's
#: POST keeps its real ``Origin`` (under ``no-referrer`` it is ``null``: the origin check refuses).
STRICT_ORIGIN = (b"referrer-policy", b"strict-origin")
PROJECT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")

# the platform's table may not know module scripts; the worker and pdf.js are .mjs
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("text/javascript", ".js")

_templates = Environment(
    loader=FileSystemLoader(HERE / "templates"), autoescape=True, trim_blocks=False
)


def is_web_path(path: str) -> bool:
    return path == "/web" or path.startswith("/web/")


def is_scan_path(path: str) -> bool:
    return path == SCAN_AREA or path.startswith(SCAN_AREA + "/")


def referrer_policy(path: str, query: bytes = b"", method: str = "GET") -> tuple[bytes, bytes]:
    """The ``Referrer-Policy`` of an answer: ``no-referrer`` where a code is in the address and no
    form is on the page (the card, a miss, a 429, the bounce), ``strict-origin`` for the typed-code
    form and for the sign-in page that echoes a ``next``, else the app's own."""
    if path == SCAN_AREA and method == "GET":
        return STRICT_ORIGIN
    if is_scan_path(path):
        return NO_REFERRER
    if path == WEB_SIGN_IN and b"next=" in query:
        return STRICT_ORIGIN
    return next(h for h in SECURITY_HEADERS if h[0] == NO_REFERRER[0])


def headers_for(
    path: str, query: bytes = b"", method: str = "GET", csp: str = CSP
) -> tuple[tuple[bytes, bytes], ...]:
    """The security headers of ``path``: the app's, with the policy of ``referrer_policy`` and the
    content security policy ``csp`` (the app's, built once at mount)."""
    policy = referrer_policy(path, query, method)
    base = ((SECURITY_HEADERS[0][0], csp.encode("ascii")), *SECURITY_HEADERS[1:])
    return tuple(policy if name == NO_REFERRER[0] else (name, v) for name, v in base)


def safe_next(value: str) -> str:
    """``value`` when all of it is one of ``NEXT_PATTERNS``, else ``""``: the only return addresses
    a sign-in may carry (no open redirect)."""
    return value if any(p.fullmatch(value) for p in NEXT_PATTERNS) else ""


def bounce_location(path: str, query: bytes = b"") -> bytes:
    """Where the sign-in bounce of ``path`` goes: the sign-in page, with ``next`` only when the
    address is a listed one (nothing else is echoed, and no record is read). A scan path is the
    segment typed, upper-cased, without its query; any other is the path and its ASCII query."""
    wanted = ""
    if is_scan_path(path):
        segment = path[len(SCAN_AREA) + 1 :]
        if segment.isascii():
            wanted = f"{SCAN_AREA}/{segment.upper()}"
    elif query.isascii():
        wanted = f"{path}?{query.decode('ascii')}" if query else path
    wanted = safe_next(wanted)
    if not wanted:
        return WEB_SIGN_IN.encode("ascii")
    return f"{WEB_SIGN_IN}?next={quote(wanted, safe='')}".encode("ascii")


class WebHeadersMiddleware:
    """Adds the security headers to every HTTP answer under ``/web``."""

    def __init__(self, app: ASGIApp, csp: str = CSP) -> None:
        self.app = app
        self.csp = csp

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not is_web_path(scope["path"]):
            await self.app(scope, receive, send)
            return

        path = scope["path"]
        query, method = scope.get("query_string", b""), scope["method"]

        async def with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                ours = headers_for(path, query, method, self.csp)
                names = {name for name, _ in ours}
                headers = [(n, v) for n, v in message["headers"] if n.lower() not in names]
                headers.extend(ours)
                if method == "GET" and message["status"] == 303:  # the middleware's sign-in bounce
                    headers = [
                        (
                            n,
                            bounce_location(path, query)
                            if n.lower() == b"location" and v == WEB_SIGN_IN.encode()
                            else v,
                        )
                        for n, v in headers
                    ]
                if not any(n.lower() == b"cache-control" for n, _ in headers):
                    headers.append((b"cache-control", b"no-store"))  # a handler's own is kept
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, with_headers)


@dataclass(frozen=True)
class ViewerMount:
    """What the app reads once about the viewer (setting effect ``restart``): the valid
    origin and the entry path, both ``""`` when the viewer is not configured or not valid."""

    origin: str = ""
    entry_path: str = ""


_PROJECT_PAGE = re.compile(r"/web/p/([A-Za-z0-9][A-Za-z0-9._-]{0,63})/")


def request_person(request: Request) -> str | None:
    """The signed-in person's actor (``user:<name>``) the middleware kept, else ``None``: no
    principal, or an agent, has no pane."""
    principal = request.scope.get(PRINCIPAL_KEY)
    if principal is None or principal.kind != "person":
        return None
    actor = principal.actor
    return actor if isinstance(actor, str) else None


def pane_for(app: FastAPI, project: str, person: str | None) -> bool:
    """Whether the pane exists for ``person`` in ``project``: an origin mounted and ``pane_visible``
    (the one core decision). With no origin mounted nothing is read."""
    if not viewer_of(app).origin:
        return False
    with app.state.ctx.backend(readonly=True) as uow:
        return pane_visible(uow.conn(), project, person)


def pane_project(request: Request) -> str | None:
    """The project of a page under ``/web/p/{project}/`` whose pane is on for the caller, else
    ``None``."""
    found = _PROJECT_PAGE.match(request.url.path)
    if found is None or not pane_for(request.app, found.group(1), request_person(request)):
        return None
    return found.group(1)


def render(request: Request, name: str, status: int = 200, **values: Any) -> HTMLResponse:
    """An HTML page; the CSRF token is offered only to a request that holds a session.

    The one context seam of ``base.html``: ``tl_pane_project`` is the project when the viewer pane
    is on for a page under ``/web/p/{project}/``, else ``None`` (the page then holds no rail,
    slot or bridge script)."""
    token = request.scope.get(TOKEN_KEY)
    token_value = (
        csrf.csrf_token(token, request.app.state.web_secret)
        if isinstance(token, str)
        and referrer_policy(request.url.path, request.url.query.encode(), request.method)
        != NO_REFERRER
        else None  # a no-referrer page hosts no form (its POST would carry ``Origin: null``)
    )
    html = _templates.get_template(name).render(
        csrf=token_value, tl_pane_project=pane_project(request), **values
    )
    return HTMLResponse(html, status_code=status)


router = APIRouter(prefix="/web", include_in_schema=False)
Ctx = Annotated[ApiContext, Depends(get_ctx)]


@router.get("/sign-in")
def sign_in_form(request: Request, next: str = "") -> Response:
    return render(request, "sign_in.html", username="", error=None, next=safe_next(next))


@router.post("/sign-in", dependencies=[Depends(csrf.verify_origin)])
def sign_in_submit(
    request: Request,
    ctx: Ctx,
    username: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    next: Annotated[str, Form()] = "",
) -> Response:
    """The JSON route's own handler does the work: lockout, audit, timing and error text are its.

    The origin is checked first (``csrf.verify_origin``, a login CSRF defence): a foreign or
    unstated origin is 403 ``csrf_refused`` and no cookie is set.
    """
    try:
        out = auth_routes.sign_in(auth_routes.SignInBody(username=username, password=password), ctx)
    except Exception as exc:
        mapped = body_for(exc)
        if mapped is None:
            raise
        status, error = mapped
        page = render(
            request,
            "sign_in.html",
            status,
            username=username,
            error=error.message,
            next=safe_next(next),
        )
        if isinstance(exc, AuthBusyError):
            page.headers["Retry-After"] = "2"
        return page
    host = request.url.hostname or ""
    response = RedirectResponse(safe_next(next) or "/web/", status_code=303)
    response.headers.append("set-cookie", session.session_cookie(out.token, host, current_env()))
    return response


@router.post("/sign-out", dependencies=[Depends(csrf.verify)])
def sign_out(
    request: Request, ctx: Ctx, actor: Annotated[str, Depends(guard("auth.sign_out"))]
) -> Response:
    """End the cookie's session (the service call of ``POST /auth/sign-out``) and the cookie."""
    token = request.scope.get(TOKEN_KEY)
    if isinstance(token, str):
        sessions.sign_out(ctx.backend, token=token)
    response = RedirectResponse("/web/sign-in", status_code=303)
    host = request.url.hostname or ""
    response.headers.append("set-cookie", session.expired_cookie(host, current_env()))
    return response


@router.get("/")
def home(request: Request) -> Response:
    """To the RFI log of ``TL_PROJECT``; the log page itself arrives with a later piece."""
    project = os.environ.get("TL_PROJECT", "")
    if not PROJECT_ID.fullmatch(project):
        return not_found(request)
    return RedirectResponse(f"/web/p/{project}/rfis", status_code=303)


@router.api_route(
    "/{rest:path}", methods=["POST", "PUT", "PATCH", "DELETE"], dependencies=[Depends(csrf.verify)]
)
@router.api_route("/{rest:path}", methods=["GET", "HEAD"])
def not_found(request: Request, rest: str = "") -> Response:
    """The one 404 page: the same text for a path that never existed and one that is hidden."""
    return render(request, "not_found.html", 404)


def _wrap_stack(app: FastAPI, csp: str | None = None) -> None:
    """Put ``WebHeadersMiddleware`` outside Starlette's ``ServerErrorMiddleware``.

    ``add_middleware`` would sit inside it, and a 500 is answered from there, so it would lack the
    headers. The stack is built on the first request, after every ``mount`` and ``add_middleware``.
    """
    build = app.build_middleware_stack

    def build_wrapped() -> ASGIApp:
        return WebHeadersMiddleware(
            build(), build_csp(viewer_of(app).origin) if csp is None else csp
        )

    setattr(app, "build_middleware_stack", build_wrapped)  # noqa: B010


def read_viewer(app: FastAPI) -> ViewerMount:
    """The viewer origin and entry path, read (a core read). A value that fails the origin rules
    is treated as unset and logged, with the fixed refusal text; fail closed."""
    ctx = getattr(app.state, "ctx", None)
    if ctx is None:
        return ViewerMount()
    with ctx.backend(readonly=True) as uow:
        origin, refusal = origin_status(uow.conn())
        path = configured_entry_path(uow.conn()) if origin else ""
    if refusal is not None:
        log.warning("viewer.origin is refused and treated as unset: %s", refusal)
    return ViewerMount(origin, path) if origin and path else ViewerMount()


_viewer_lock = threading.Lock()


def viewer_of(app: FastAPI) -> ViewerMount:
    """What the app reads about the viewer, once: at the first request, which is when the policy
    header is built too (the OpenAPI generator builds the app and never serves one, so it never
    opens a backend). The setting's effect is ``restart``: a later change applies to a new app."""
    found: ViewerMount | None = getattr(app.state, "viewer", None)
    if found is None:
        with _viewer_lock:
            found = getattr(app.state, "viewer", None)
            if found is None:
                found = read_viewer(app)
                app.state.viewer = found
    return found


def mount(app: FastAPI) -> None:
    """Add the web client to ``app``. Call it after every other router and middleware.

    Raises ``tl_web.csrf.WebConfigError`` when ``TL_WEB_SECRET`` is short, or missing outside dev,
    test and ci.
    """
    app.state.web_secret = csrf.load_secret(os.environ)
    app.state.viewer_bytes_key = derive_key(app.state.web_secret)  # once; ADR-0033 decision 4
    app.state.referrers_cursor_key = derive_cursor_key(app.state.web_secret)  # P2-MOD3 S4
    _wrap_stack(app)  # the policy is built at the first request, from the viewer origin read once
    app.mount("/web/static", StaticFiles(directory=STATIC), name="web-static")
    for page in page_routers():
        app.include_router(page)
    app.include_router(router)  # last: its catch-all answers every unknown /web path
