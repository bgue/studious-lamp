"""The application factory (O5): ``create_app(backend, ...)`` builds the FastAPI app.

The app holds no state of its own beyond ``app.state.ctx`` (an :class:`ApiContext`): the storage
backend, the token store, the authorisation hook, the change-feed hub and the file service. Tests
and ``tl_api.main`` build it; ``tl_api.openapi`` builds one over a backend that is never used.
"""

from __future__ import annotations

import importlib.util
import logging
import os
import re
from collections.abc import AsyncIterator, Awaitable, Callable, Collection, Iterable
from contextlib import asynccontextmanager
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, FastAPI, Request, Response
from fastapi.dependencies.models import Dependant
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from tl_core.auth.env import dev_tokens_allowed
from tl_core.auth.errors import AuthBusyError
from tl_core.auth.module_roles import granted_holds, holder_for_principal
from tl_core.auth.provider import PasswordIdentityProvider, RoleAuthorizer
from tl_core.auth.types import Authorizer as CoreAuthorizer
from tl_core.auth.types import IdentityProvider, Principal
from tl_core.extypes.provider import attach as attach_extension_types
from tl_core.files.service import FileService
from tl_core.files.types import ObjectStore
from tl_core.integration.inbound import store as inbound_store
from tl_core.modules import ModuleHookError, load_modules, refused_hook, resolve_hook
from tl_mod_documents.derivation import store as derivation_store
from tl_mod_models import snapshot_attach

from tl_api import commands
from tl_api.auth import (
    BODY_LIMITS,
    AuthenticationMiddleware,
    Authorizer,
    BodyLimitMiddleware,
    Forbidden,
    Resolver,
    Unauthorized,
    authorize,
    guard,
)
from tl_api.backend import Backend
from tl_api.context import ApiContext
from tl_api.errors import ERROR_TABLE, ApiError, ErrorBody, body_for, headers_for
from tl_api.feed import FeedHub
from tl_api.inbound import InboundMiddleware
from tl_api.nul_guard import NulGuard
from tl_api.ratelimit import RateLimitMiddleware, SourceLimiter
from tl_api.routes import (
    actions,
    activity,
    admin,
    agent_stop,
    auth,
    constraints,
    events,
    extypes,
    files,
    health,
    insights,
    integration,
    links,
    locations,
    proposals,
    records,
    reference,
    registers,
    threads,
    viewer_bytes,
)
from tl_api.routes import feed as feed_routes
from tl_api.routes import settings as settings_routes
from tl_api.settings import ApiSettings, web_enabled
from tl_api.tokens import TokenStore

log = logging.getLogger("tl_api")

API_TITLE = "Throughline API"
API_VERSION = "0.1.0"
API_DESCRIPTION = (
    "Records, links, workflow, files and the change feed over HTTP. Callers sign in with a "
    "username and password and send the session token as a bearer token; agents send an "
    "admin-issued token (ADR-0009). The `admin` role may do everything, `user` everything but "
    "`admin.*`. Errors are `{error, message, ...}` bodies; the `error` codes are stable."
)

_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorBody, "description": text}
    for code, text in {
        401: "Missing or unknown bearer token.",
        403: "Refused by the authorizer, the agent propose-only rule or a quarantine rule.",
        404: "No such resource.",
        409: "Version conflict, state conflict or failed workflow guard.",
        422: "The request is well formed but cannot be applied.",
    }.items()
}


def _grants_controller(backend: Backend, principal: Principal, module: str) -> bool:
    """Whether an explicit module grant of ``principal`` gives it ``controller`` for ``module``."""
    with backend(False) as uow:
        return granted_holds(
            uow.conn(), holder_for_principal(principal), module=module, word="controller"
        )


def _json(status: int, body: ErrorBody, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse(
        body.model_dump(mode="json", exclude_none=True), status_code=status, headers=headers
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(Unauthorized)
    async def _unauthorized(_: Request, exc: Unauthorized) -> JSONResponse:
        return _json(
            401,
            ErrorBody(error="unauthorized", message=str(exc)),
            {"WWW-Authenticate": "Bearer"},
        )

    @app.exception_handler(Forbidden)
    async def _forbidden(_: Request, exc: Forbidden) -> JSONResponse:
        return _json(403, ErrorBody(error="forbidden", message=str(exc) or "not allowed"))

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return _json(exc.status, ErrorBody(error=exc.error, message=exc.message))

    @app.exception_handler(RequestValidationError)
    async def _invalid_request(_: Request, exc: RequestValidationError) -> JSONResponse:
        issues = [{"loc": [str(p) for p in e["loc"]], "msg": e["msg"]} for e in exc.errors()]
        message = "; ".join(f"{'.'.join(i['loc'])}: {i['msg']}" for i in issues)
        return _json(422, ErrorBody(error="validation_error", message=message, issues=issues))

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        names = {404: "not_found", 405: "method_not_allowed", 413: "payload_too_large"}
        code = names.get(exc.status_code, "http_error")
        return _json(exc.status_code, ErrorBody(error=code, message=str(exc.detail)))

    async def _mapped(_: Request, exc: Exception) -> JSONResponse:
        mapped = body_for(exc)
        assert mapped is not None  # registered only for classes the table knows
        status, body = mapped
        retry = {"Retry-After": "2"} if isinstance(exc, AuthBusyError) else headers_for(exc)
        return _json(status, body, retry)

    # One handler per mapped class, so expected errors are answered by ExceptionMiddleware. A
    # catch-all ``Exception`` handler would send the same response from ServerErrorMiddleware, which
    # then re-raises: uvicorn logs a traceback and closes the keep-alive connection.
    for spec in ERROR_TABLE:
        app.add_exception_handler(spec.exc, _mapped)
    app.add_exception_handler(ValidationError, _mapped)

    @app.exception_handler(Exception)
    async def _internal(_: Request, exc: Exception) -> JSONResponse:
        log.error("unhandled error", exc_info=exc)
        return _json(500, ErrorBody(error="internal_error", message="internal server error"))


_PARAM = re.compile(r"\{[^}]*\}")


def _shape(path: str) -> str:
    """A route path with its parameter names erased: ``/a/{x}`` and ``/a/{y}`` match one URL."""
    return _PARAM.sub("{}", path)


def _flat(routes: Iterable[Any]) -> list[Any]:
    """The routes of an app or router with every included router replaced by its own routes."""
    found: list[Any] = []
    for route in routes:
        inner = getattr(route, "original_router", None)
        if inner is not None:
            found.extend(_flat(inner.routes))
        else:
            found.append(route)
    return found


def _has_guard(dependant: Dependant) -> bool:
    """True when the route's dependency tree holds a ``guard(...)`` dependency."""
    if hasattr(dependant.call, "action"):
        return True
    return any(_has_guard(sub) for sub in dependant.dependencies)


def _closed_routes(router: APIRouter) -> bool:
    """Every route of ``router`` is an API route with a ``guard(...)`` dependency (SR-X4 F2).

    A mounted sub-app, a websocket or a route without the guard is open to any caller.
    """
    return all(isinstance(r, APIRoute) and _has_guard(r.dependant) for r in _flat(router.routes))


def _core_route_paths(app: FastAPI) -> list[str]:
    """The path of every route on ``app`` (called when every core router is mounted)."""
    return [getattr(r, "path", "") for r in _flat(app.routes)]


def _include_module_routers(app: FastAPI, core_paths: Collection[str] = ()) -> None:
    """Register each installed module's read routers, in module-name order, declared order inside.

    A module whose ``read_routers`` hook does not resolve registers none of its routes: the fixed
    text is logged once and the other modules still register. So does a module with a route whose
    path is a core path (or an earlier module's), or with a route that has no ``guard(...)``
    dependency: the platform never mounts a route nothing checks (SR-X4 F1, F2).
    """
    taken = {_shape(p) for p in core_paths}
    for spec in load_modules():
        try:
            routers = cast(tuple[APIRouter, ...], resolve_hook(spec, "read_routers"))
        except ModuleHookError as exc:
            log.warning("%s", exc)
            continue
        paths = [
            _shape(cast(str, getattr(r, "path", ""))) for rt in routers for r in _flat(rt.routes)
        ]
        if (
            len(set(paths)) != len(paths)
            or taken.intersection(paths)
            or not all(_closed_routes(rt) for rt in routers)
        ):
            log.warning("%s", refused_hook(spec, "read_routers"))
            continue
        taken.update(paths)
        for router in routers:
            app.include_router(router)


def _web_mount() -> Callable[[FastAPI], None] | None:
    """``tl_web.app.mount`` when the web client is switched on, else ``None``.

    ``TL_WEB=on`` with ``tl_web`` missing is a start-up error; the unset default (on in dev, test
    and ci) with it missing is silent, so a deployment without the package still starts.
    """
    env = os.environ
    if not web_enabled(env):
        return None
    if importlib.util.find_spec("tl_web") is None:
        if env.get("TL_WEB", "").strip().lower() == "on":
            raise RuntimeError("TL_WEB=on but the tl_web package is not importable")
        return None
    from tl_web.app import mount

    return mount


def create_app(
    backend: Backend,
    *,
    settings: ApiSettings | None = None,
    tokens: TokenStore | None = None,
    files_service: FileService | None = None,
    authorize_hook: Authorizer = authorize,
    object_store: ObjectStore | None = None,
    identity: IdentityProvider | None = None,
    authorizer: CoreAuthorizer | None = None,
    dev_tokens: bool | None = None,
    source_limiter: SourceLimiter | None = None,
) -> FastAPI:
    """Build the application over ``backend``.

    ``tokens`` defaults to the file named in ``settings``. ``files_service`` may be ``None``: the
    file routes then answer 503. The change-feed poller starts and stops with the app's lifespan
    (it does not run under a ``TestClient`` that is not used as a context manager; in-process
    writes still reach the stream through the bus). ``object_store`` holds the bodies of
    object-backed extension records; ``None`` makes the body routes answer 503. The registered
    extension types of ``backend``'s ledger join the effective schema (``extypes.provider.attach``).

    ``identity`` and ``authorizer`` default to the password provider and the role authorizer over
    ``backend``. The dev token file is honoured only when ``dev_tokens`` is true; by default that is
    when ``TL_ENV`` is ``dev``, ``test`` or ``ci`` (ADR-0009 section 9). ``authorize_hook`` is the
    legacy 3-argument hook and runs after the authorizer. ``source_limiter`` counts failed sign-ins
    per client address (``tl_api.ratelimit``); the default is 20 in 10 minutes.
    """
    cfg = settings if settings is not None else ApiSettings()
    attach_extension_types(backend, prime=True)
    feed = FeedHub(
        backend,
        poll_interval_s=cfg.poll_interval_s,
        keepalive_s=cfg.sse_keepalive_s,
        wait_s=cfg.sse_wait_s,
        recheck_s=cfg.sse_recheck_s,
        max_age_s=cfg.sse_max_age_s,
        max_streams=cfg.max_streams,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        feed.start()
        try:
            yield
        finally:
            feed.stop()

    app = FastAPI(
        title=API_TITLE,
        version=API_VERSION,
        description=API_DESCRIPTION,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,  # served below, behind the token; docs/reference/openapi.json is public
        responses=_ERROR_RESPONSES,
        generate_unique_id_function=lambda route: route.name,
    )
    token_store = tokens if tokens is not None else TokenStore(cfg.tokens_path)
    provider = identity if identity is not None else PasswordIdentityProvider(backend)
    use_dev_tokens = dev_tokens_allowed() if dev_tokens is None else dev_tokens
    resolver = Resolver(provider, token_store, dev_tokens=use_dev_tokens)
    app.state.ctx = ApiContext(
        backend=backend,
        tokens=token_store,
        authorize=authorize_hook,
        feed=feed,
        settings=cfg,
        identity=provider,
        authorizer=authorizer
        if authorizer is not None
        else RoleAuthorizer(
            controller_actions=commands.controller_actions(),
            granted=lambda principal, module: _grants_controller(backend, principal, module),
        ),
        resolver=resolver,
        files=files_service,
        objects=object_store,
    )
    inbound_store.configure(object_store)  # inbound payloads (a retry with a corrected body)
    if files_service is not None:  # derivation commands and reads store/read rows as files
        derivation_store.configure(files_service)
        if object_store is not None:  # a viewer snapshot joins its viewpoint in the command's unit
            snapshot_attach.configure(files_service, object_store)
    install_error_handlers(app)
    web_mount = _web_mount()
    app.add_middleware(NulGuard)  # inside the authentication below: an unsigned request is a 401
    app.add_middleware(AuthenticationMiddleware, resolver=resolver, web_paths=web_mount is not None)
    app.add_middleware(  # the limit applies before anything reads
        BodyLimitMiddleware,
        limits=(*BODY_LIMITS, ("/commands/", cfg.max_command_bytes)),
    )
    sign_in_limiter = (
        source_limiter
        if source_limiter is not None
        else SourceLimiter(cfg.rate_limit_failures, cfg.rate_limit_window_s)
    )
    if web_mount is not None:  # the web form counts failures in the same window as the JSON route
        app.add_middleware(
            RateLimitMiddleware,
            limiter=sign_in_limiter,
            trusted_header=cfg.trusted_proxy_header,
            path="/web/sign-in",
        )
    app.add_middleware(  # outermost: a limited source costs no hash, no body read, no query
        RateLimitMiddleware,
        limiter=sign_in_limiter,
        trusted_header=cfg.trusted_proxy_header,
    )
    app.add_middleware(  # outermost of all: nothing reads an inbound request before it
        InboundMiddleware,
        sources=SourceLimiter(cfg.rate_limit_failures, cfg.rate_limit_window_s),
        trusted_header=cfg.trusted_proxy_header,
    )

    @app.get("/openapi.json", include_in_schema=False)
    def openapi_document(
        actor: Annotated[str, Depends(guard("openapi.read"))],
    ) -> JSONResponse:
        return JSONResponse(app.openapi())

    if cfg.insecure_dev:

        @app.middleware("http")
        async def _warn(
            request: Request, call_next: Callable[[Request], Awaitable[Response]]
        ) -> Response:
            from tl_api.main import redact_code_paths  # a scan code never reaches a log

            log.warning(
                "INSECURE DEV SERVER: %s %s (bound beyond loopback; --insecure-dev)",
                request.method,
                redact_code_paths(request.url.path),
            )
            return await call_next(request)

    for module in (
        health,
        auth,
        admin,
        agent_stop,  # P2-X2 T01: stop, resume and list stopped agents (admin only)
        records,
        activity,  # P2-INS-S1: the activity read of a record
        locations,  # P2-MOD2 S7: where a record sits
        actions,  # P1-UX2: what the caller may do on a record
        links,
        reference,
        events,
        files,
        feed_routes,
        proposals,
        extypes,
        settings_routes,
    ):
        app.include_router(module.router)
    for module in (
        integration,
        threads,  # P1-I7 WS-B
        constraints,  # P2-I2 T04c1: the constraint read routes
        insights,  # P2-INS S2: the Checks read and the one telemetry write
        registers,  # P2-KIT S5: one set of reads for every kit module's register
    ):
        app.include_router(module.router)
    app.include_router(commands.router)
    # last of the routers: the modules' read routes, from their ``read_routers`` hooks, so a core
    # literal path (``/threads/mine``) always beats a module's parameter path (SR-X4 F7)
    _include_module_routers(app, _core_route_paths(app))
    if web_mount is not None:
        app.include_router(viewer_bytes.router)  # the bytes of a stored model, with the web only
        web_mount(app)  # last: its catch-all 404 page and its outermost headers middleware
    return app
