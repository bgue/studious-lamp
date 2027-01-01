"""A request whose decoded path holds a null character is answered 422 before routing (T3).

A plain ASGI middleware. It runs inside the authentication middleware (``create_app`` adds it just
before ``AuthenticationMiddleware``), so an unsigned request still gets its 401. Nothing of the
path is echoed back. Query values are not looked at: an unknown filter or cursor matches nothing.
"""

from __future__ import annotations

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

NUL_BODY = {
    "error": "invalid_argument",
    "message": "the request must not hold a null character",
}


class NulGuard:
    """Answers 422 for an HTTP request whose ``scope["path"]`` holds ``\\x00``."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and "\x00" in scope["path"]:
            response = JSONResponse(NUL_BODY, status_code=422)
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)
