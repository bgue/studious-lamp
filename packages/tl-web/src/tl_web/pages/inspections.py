"""The inspection list (P2-WEB A-T03). A stub: the one 404 page."""

from __future__ import annotations

from fastapi import Request, Response

from tl_web.webroute import not_found_page, web_router

router = web_router()


@router.get("/p/{project}/inspections")
def inspections_page(request: Request, project: str) -> Response:
    return not_found_page(request)  # stub: the page unit replaces it
