"""The weekly plans and one week's commitments, with the week acts. Stub until its ticket."""

from fastapi import Depends, Request, Response

from tl_web import csrf
from tl_web.webroute import not_found_page, web_router

router = web_router()


@router.get("/p/{project}/weeks")
def weeks_page(request: Request, project: str) -> Response:
    return not_found_page(request)  # stub: the page unit replaces it


@router.get("/p/{project}/weeks/{week}/do/{command}/form")
def week_form(request: Request, project: str, week: str, command: str) -> Response:
    return not_found_page(request)  # stub: B-S2 replaces it


@router.post("/p/{project}/weeks/{week}/do/{command}", dependencies=[Depends(csrf.verify)])
def week_act(request: Request, project: str, week: str, command: str) -> Response:
    return not_found_page(request)  # stub: B-S2 replaces it
