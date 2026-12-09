"""The Models list page: ``GET /web/p/{project}/models`` (P2-VP2-T11).

The page reads only ``WebReadClient.list_models``, so it shows nothing the JSON route would not. A
model has no record page and no panel, so this is a plain page, not a log. ``status`` and
``storage`` narrow the list; any other value means absent. An unknown project answers an empty list
(the read's rule), so the page cannot tell an unknown project from one the reader may not see.
"""

from __future__ import annotations

from typing import Literal

from fastapi import Request, Response
from tl_api.auth import PRINCIPAL_KEY
from tl_core.auth.types import Principal

from tl_web.app import PROJECT_ID, render
from tl_web.reads import WebReadClient
from tl_web.webroute import not_found_page, web_router

router = web_router()

LIMIT = 200
STATUS: dict[str, Literal["active", "retired"]] = {"active": "active", "retired": "retired"}
STORAGE: dict[str, Literal["stored", "external"]] = {"stored": "stored", "external": "external"}
WORDS = {"active": "Active", "retired": "Retired", "stored": "Stored", "external": "External"}


@router.get("/p/{project}/models")
def models_page(request: Request, project: str, status: str = "", storage: str = "") -> Response:
    """The models the reader may see, one row each, narrowed by ``status`` and ``storage``."""
    if not PROJECT_ID.fullmatch(project):
        return not_found_page(request)
    principal: Principal = request.scope[PRINCIPAL_KEY]
    client = WebReadClient(request.app.state.ctx, principal, path=request.url.path)
    listed = client.list_models(
        project,
        status=STATUS.get(status),
        storage=STORAGE.get(storage),
        limit=LIMIT,
    )
    rows = [
        {
            "title": model.title,
            "storage": WORDS.get(model.storage, model.storage),
            "notice": model.notice,
            "state": WORDS.get(model.lifecycle, model.lifecycle),
            "revisions": model.revisions,
            "scopes": model.scopes,
            "registered": model.registered_at[:10],
        }
        for model in listed
    ]
    return render(
        request,
        "models.html",
        rows=rows,
        capped=len(listed) >= LIMIT,
    )
