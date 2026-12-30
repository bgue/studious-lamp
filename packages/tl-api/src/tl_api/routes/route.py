"""The read routes of the route module (P2-RT1 T0a): the travelers of a project and one traveler,
through the S4 views of ``tl_mod_route.views``.

Thin: one call into ``tl_mod_route.views`` per route, through the request's viewer
(``current_viewer()``, which the API middleware sets; the views default to the lowest clearance).
Every route first passes ``guard(VIEW_WORD)`` (authentication and the agent rules; agents hold no
``route.view``), then the access word ``route.view`` the caller holds on the project, through
``require_word``, before any lookup. A hidden, missing or other-project traveler answers the one
404 text (the key is not echoed). No route writes.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Annotated, Final, Literal

from fastapi import APIRouter, Depends, Query
from tl_core import sitetime
from tl_core.auth.module_roles import holder_for_principal, normalise_word, require_word
from tl_core.auth.types import Principal
from tl_core.confidentiality import current_viewer
from tl_core.services.errors import RecordNotFoundError
from tl_mod_route import views as route_views
from tl_mod_route.views import TravelerDetail, TravelerPage, TravelerRow

from tl_api.auth import current_principal, guard
from tl_api.context import ApiContext, get_ctx

__all__ = [
    "MSG_NOT_FOUND",
    "VIEW_WORD",
    "TravelerDetail",
    "TravelerPage",
    "TravelerRow",
    "router",
    "site_instant",
    "view_reader",
]

router = APIRouter(tags=["route"])

Ctx = Annotated[ApiContext, Depends(get_ctx)]
#: The access word every route read checks (``schema/settings/access-words.yaml``).
VIEW_WORD: Final = "route.view"
#: The module the role resolver is asked about for the word.
ACCESS_MODULE: Final = "route"
#: One text for a missing and a hidden traveler: the key is not echoed.
MSG_NOT_FOUND: Final = "no traveler"

State = Literal["Open", "In progress", "Complete", "Closed", "Void"]
Limit = Annotated[int, Query(ge=1, le=route_views.MAX_LIMIT, description="At most this many rows.")]


def view_reader(
    project: str,
    ctx: Ctx,
    actor: Annotated[str, Depends(guard(VIEW_WORD))],
    principal: Annotated[Principal, Depends(current_principal)],
) -> str:
    """Authentication and the agent rules (``guard``), then the access word ``route.view`` the
    caller holds on the project, before any read. A refusal is the API's 403 ``forbidden``."""
    with ctx.backend(True) as uow:
        require_word(
            uow.conn(),
            holder_for_principal(principal),
            scope=f"project:{project}",
            module=ACCESS_MODULE,
            word=normalise_word(VIEW_WORD),
            what=VIEW_WORD,
        )
    return actor


Reader = Annotated[str, Depends(view_reader)]

#: What a ``datetime-local`` field posts: a date and a time with no offset.
_WALL = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d+)?)?")


def site_instant(ctx: ApiContext, project: str, wall: str) -> datetime | None:
    """The instant (UTC) the wall clock time ``wall`` names on the site of ``project``; ``None``
    when it is not a date and time. Not a route: the web record form calls it."""
    if not _WALL.fullmatch(wall):
        return None
    with ctx.backend(True) as uow:
        zone = sitetime.zone_of(uow.conn(), f"project:{project}")
    try:
        return datetime.fromisoformat(wall).replace(tzinfo=zone).astimezone(UTC)
    except (ValueError, OverflowError):  # no such day, or before year 1 in UTC
        return None


@router.get("/projects/{project}/travelers", operation_id="list_travelers")
def list_travelers(
    ctx: Ctx,
    actor: Reader,
    project: str,
    state: Annotated[State | None, Query(description="The workflow state.")] = None,
    subject_key: Annotated[
        str | None, Query(max_length=200, description="The key of the subject.")
    ] = None,
    limit: Limit = 200,
) -> TravelerPage:
    """A project's travelers by key, filtered by state and subject. ``total`` counts the visible
    matches. Hidden travelers are left out."""
    with ctx.backend(True) as uow:
        return route_views.traveler_list(
            uow.conn(),
            f"project:{project}",
            state=state,
            subject_key=subject_key,
            limit=limit,
            viewer=current_viewer(),
        )


@router.get("/projects/{project}/travelers/{key}", operation_id="get_traveler")
def get_traveler(ctx: Ctx, actor: Reader, project: str, key: str) -> TravelerDetail:
    """One traveler with its steps. 404 `record_not_found` when it is missing or hidden (one
    answer for both)."""
    with ctx.backend(True) as uow:
        detail = route_views.traveler_detail(
            uow.conn(), f"project:{project}", key, viewer=current_viewer()
        )
        if detail is None:
            raise RecordNotFoundError(MSG_NOT_FOUND)
        return detail
