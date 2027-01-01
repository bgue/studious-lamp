"""The page routers, in match order (their paths are all more specific than the 404 catch-all).

Each module named here exposes ``router``, an ``APIRouter(prefix="/web", include_in_schema=False)``.
A module that does not exist yet is skipped, so the pieces that add pages never edit ``app.py``;
the tests piece pins the full list.
"""

from __future__ import annotations

from importlib import import_module
from importlib.util import find_spec

from fastapi import APIRouter

PAGE_MODULES: tuple[str, ...] = (
    "tl_web.files",
    "tl_web.log",
    "tl_web.actions",
    "tl_web.create",
    "tl_web.attach_view",
    "tl_web.uploads",
    "tl_web.pages.rfis",
    "tl_web.pages.correspondence",
    "tl_web.pages.documents",
    "tl_web.pages.cwps",
    "tl_web.pages.cwas",
    "tl_web.pages.wbs",
    "tl_web.pages.packages",
    "tl_web.pages.path",
    "tl_web.pages.stock",
    "tl_web.pages.movements",
    "tl_web.pages.receipts",
    "tl_web.pages.mto",
    "tl_web.pages.items",
    "tl_web.pages.locations",
    "tl_web.pages.record",
    "tl_web.pages.viewer",
    "tl_web.pages.iwps",
    "tl_web.pages.constraints",
    "tl_web.pages.readiness",
    "tl_web.pages.scan",
    "tl_web.pages.forms",
    "tl_web.pages.forms_define",
    "tl_web.pages.forms_my",
    "tl_web.pages.requisitions",
    "tl_web.pages.work_orders",
    "tl_web.pages.travelers",
    "tl_web.pages.steps",
    "tl_web.pages.assignments",
    "tl_web.pages.assignment_acts",
    "tl_web.pages.assignment_confirm",
    "tl_web.pages.models",
    "tl_web.pane",
    "tl_web.viewer_open",
    "tl_web.preferences",
    "tl_web.pages.channels",
    "tl_web.pages.registers",
    "tl_web.pages.today",
    "tl_web.pages.inspections",
    "tl_web.pages.permits",
    "tl_web.pages.feed",
    "tl_web.pages.proposals",
    "tl_web.pages.weeks",
    "tl_web.pages.look_ahead",
    "tl_web.pages.commercial",
    "tl_web.pages.submissions",
    "tl_web.pages.tags",
)


def _exists(name: str) -> bool:
    try:
        return find_spec(name) is not None
    except ModuleNotFoundError:  # the parent package is not there yet
        return False


def page_routers() -> list[APIRouter]:
    routers: list[APIRouter] = []
    for name in PAGE_MODULES:
        if _exists(name):
            routers.append(import_module(name).router)  # a module without ``router`` is an error
    return routers
