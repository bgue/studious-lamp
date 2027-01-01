"""The Commercial register with values and time bars. Stub until its ticket."""

from fastapi import Request, Response

from tl_web.webroute import not_found_page, web_router

router = web_router()


@router.get("/p/{project}/commercial")
def commercial_page(request: Request, project: str) -> Response:
    return not_found_page(request)  # stub: the page unit replaces it
