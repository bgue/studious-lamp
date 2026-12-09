"""``/web/me/preferences``: the caller's two viewer switches (ADR-0033 decision 10, P2-VP2-S3/T07).

``GET`` draws "My preferences": the two switches, a company-fixed one as plain text.
``POST`` takes a
form with the fields ``viewer_pane`` and ``viewer_navigation``, each ``on`` or ``off``, either may
be absent. The route writes the CALLER's own user layer and nothing else: no field names a person, a
project or an id, and the person is the signed-in account the request already carries. A key the
company locked is the one refusal (403, fixed text) with nothing written. CSRF is ``csrf.verify``.
An agent behind the cookie is the middleware's 401; a good write answers ``303`` to the preferences
page. The rail menu item is not here. The answers name no project, record or model.
"""

from __future__ import annotations

from fastapi import Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse
from tl_core.services.errors import SettingLockedError
from tl_core.viewer.pane import PreferenceLockedError, preference_view, set_preferences

from tl_web import csrf
from tl_web.app import render, request_person
from tl_web.webroute import status_fragment, web_router

router = web_router()

PAGE = "/web/me/preferences"
LOCKED = "That setting is fixed by your company."
BAD_VALUE = "Choose on or off."
_CHOICES = {"on": True, "off": False}


@router.get("/me/preferences")
def preferences_page(request: Request) -> Response:
    person = request_person(request)
    if person is None:  # unreachable: the middleware answers a person who is not signed in first
        return status_fragment(request, "Sign in first.", 401)
    with request.app.state.ctx.backend(readonly=True) as uow:
        view = preference_view(uow.conn(), person)
    if view is None:
        return status_fragment(request, "Sign in first.", 401)
    return render(request, "preferences.html", view=view)


def _save(request: Request, pane: bool | None, navigation: bool | None) -> Response:
    person = request_person(request)
    if person is None:  # unreachable: the middleware refuses first
        return status_fragment(request, "Sign in first.", 401)
    try:
        with request.app.state.ctx.backend(False) as uow:
            set_preferences(uow, person, pane=pane, navigation=navigation)
    except (PreferenceLockedError, SettingLockedError):  # the second: the race after the check
        return status_fragment(request, LOCKED, 403)
    return RedirectResponse(PAGE, status_code=303)


@router.post("/me/preferences", dependencies=[Depends(csrf.verify)])
async def save_preferences(request: Request) -> Response:
    form = await request.form()
    wanted: dict[str, bool | None] = {}
    for field in ("viewer_pane", "viewer_navigation"):
        raw = form.get(field)
        if raw is None:
            wanted[field] = None
        elif isinstance(raw, str) and raw in _CHOICES:
            wanted[field] = _CHOICES[raw]
        else:
            return status_fragment(request, BAD_VALUE, 422)
    return await run_in_threadpool(
        _save, request, wanted["viewer_pane"], wanted["viewer_navigation"]
    )
