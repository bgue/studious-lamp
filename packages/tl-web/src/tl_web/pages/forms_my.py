"""My forms, the phone landing page: ``/web/forms/my`` (P2-SITEFORMS T2a).

A signed-in person sees what is due from them in a project: the forms distributed to them and not
yet sent (``Due``), the record forms they owe (``On your records``) and their own drafts (``Your
drafts``), or ``Nothing is due.``. The rows are the route ``GET /forms/my`` read as the viewer
(``WebReadClient.list_my_forms``); this page only groups them by ``kind`` and shows each row's
``links.web`` as an anchor when it is a ``/web/`` path. Every row text is autoescaped; the only
attribute a row value reaches is ``href``.

``guard("forms.read")`` closes the page to agents, as the forms pages are.
"""

from __future__ import annotations

import os
from typing import Annotated, Any

from fastapi import Depends, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from tl_api.auth import PRINCIPAL_KEY, guard
from tl_core.auth.types import Principal

from tl_web.app import PROJECT_ID, render
from tl_web.reads import WebReadClient
from tl_web.webroute import not_found_page, web_router

router = web_router()
Reader = Annotated[str, Depends(guard("forms.read"))]
Project = Annotated[str | None, Query(max_length=64)]

#: The rows the page asks for (one page).
LIMIT = 100


def _project(project: str | None) -> str | None:
    """The project of the request, or ``None`` (an unusable name is a miss)."""
    chosen = project if project else os.environ.get("TL_PROJECT", "")
    return chosen if PROJECT_ID.fullmatch(chosen) else None


def _client(request: Request) -> tuple[WebReadClient, Principal]:
    principal: Principal = request.scope[PRINCIPAL_KEY]
    return WebReadClient(request.app.state.ctx, principal, path=request.url.path), principal


def _item(row: Any) -> dict[str, Any]:
    """One row as the template shows it. ``href`` is set only for a ``/web/`` path."""
    web: str = row.links.web
    return {
        "label": row.label,
        "form_code": row.form_code,
        "due_time": row.due_time,
        "message": bool(row.links.message),
        "href": web if web.startswith("/web/") else None,
    }


def _page(request: Request, project: str | None) -> Response:
    chosen = _project(project)
    if chosen is None:
        return not_found_page(request)
    client, _principal = _client(request)
    rows = client.list_my_forms(chosen, limit=LIMIT).rows
    due = [_item(r) for r in rows if r.kind == "distribution"]
    records = [_item(r) for r in rows if r.kind == "step"]
    drafts = [_item(r) for r in rows if r.kind == "draft"]
    return render(
        request,
        "forms/my.html",
        project=chosen,
        due=due,
        records=records,
        drafts=drafts,
    )


@router.get("/forms/my")
async def forms_my(request: Request, _actor: Reader, project: Project = None) -> Response:
    return await run_in_threadpool(_page, request, project)
