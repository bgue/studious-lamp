"""``GET /web/p/{project}/pane``: the viewer frame, or nothing (ADR-0033 decisions 2, 5, 10).

The page asks for it only when the person presses the rail. It answers one element, the frame, when
the pane exists for the project and the caller (``pane_visible``: a valid origin, the company allows
it, the project enables it and the person's own switch is on) and an EMPTY body otherwise: the same
bytes and headers for every reason (the company, the project or the person is off, no origin or an
invalid one, a project that does not exist). The answer depends on settings only, never on what
exists, so it tells nothing about a project.

The frame is the owner's viewer on its own origin, in a sandbox that keeps that origin; the page
talks to it only through ``static/viewerbridge.js``. The origin and the entry path are the values
the app read once at mount (the setting's effect is ``restart``), the same value the content
security policy was built from.
"""

from __future__ import annotations

from html import escape

from fastapi import Request, Response
from fastapi.responses import HTMLResponse
from tl_core.viewer.pane import navigation_visible

from tl_web.app import pane_for, request_person, viewer_of
from tl_web.webroute import web_router

router = web_router()

#: The one thing this route answers when the pane is off, whatever the reason.
OFF_HEADERS = {"Cache-Control": "no-store"}
FRAME = (
    '<iframe id="tl-viewer-frame" src="{src}" sandbox="allow-scripts allow-same-origin '
    'allow-downloads" allow="" referrerpolicy="no-referrer" title="Model viewer" '
    'data-origin="{origin}" data-navigation="{navigation}"></iframe>'
)


def frame_html(origin: str, entry_path: str, *, navigation: bool) -> str:
    """The frame element: no ``allowfullscreen`` and no other attribute."""
    return FRAME.format(
        src=escape(origin + entry_path, quote=True),
        origin=escape(origin, quote=True),
        navigation="on" if navigation else "off",
    )


@router.get("/p/{project}/pane")
def pane(request: Request, project: str) -> Response:
    mount = viewer_of(request.app)
    html = ""
    person = request_person(request)
    if pane_for(request.app, project, person):
        with request.app.state.ctx.backend(readonly=True) as uow:
            navigation = navigation_visible(uow.conn(), project, person)
        html = frame_html(mount.origin, mount.entry_path, navigation=navigation)
    return HTMLResponse(html, headers=OFF_HEADERS)
