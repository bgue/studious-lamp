"""A request whose path or query holds a null character is answered 422 before routing (T3, T5).

A plain ASGI middleware. It runs inside the authentication middleware (``create_app`` adds it just
before ``AuthenticationMiddleware``), so an unsigned request still gets its 401. Nothing of the
request is echoed back. Postgres takes no null character in a text, SQLite does: refused here,
every read answers the same on both. The web pages read their own query (a filter or a cursor
nobody has made matches nothing, and the page still opens), so only their path is looked at.
"""

from __future__ import annotations

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from tl_api.auth import WEB_PREFIX

NUL_BODY = {
    "error": "invalid_argument",
    "message": "the request must not hold a null character",
}


def _holds_nul(scope: Scope) -> bool:
    path: str = scope["path"]
    if "\x00" in path:
        return True
    # the query is still quoted here; ``%2500`` is the text ``%00`` and does not hold ``%00``
    query: bytes = scope.get("query_string", b"")
    return not path.startswith(WEB_PREFIX) and (b"%00" in query or b"\x00" in query)


class NulGuard:
    """Answers 422 for an HTTP request whose path, or whose query outside the web pages, holds
    ``\\x00``."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and _holds_nul(scope):
            response = JSONResponse(NUL_BODY, status_code=422)
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)
