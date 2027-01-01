"""The read routes of the route module (P2-RT1 T0a): the travelers of a project and one traveler,
through the S4 views of ``tl_mod_route.views``.

Thin: one call into ``tl_mod_route.views`` per route, through the request's viewer
(``current_viewer()``, which the API middleware sets; the views default to the lowest clearance).
Every route first passes a guard (authentication and the agent rules), then the access word
``route.view`` the caller holds on the project, through ``require_word``, before any lookup. An
agent passes the guard of the list and the detail; the preview and the due list guard
``RECONFIGURATION_ACTION``, which is closed to agents (ADR-0070 d7). A hidden, missing or
other-project traveler answers the one 404 text (the key is not echoed). No route writes. The two
reconfiguration reads are ``tl_mod_route.reconfigure_reads`` (ADR-0070 d5).
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from typing import Annotated, Final, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from tl_core import sitetime
from tl_core.auth.module_roles import holder_for_principal, normalise_word, require_word
from tl_core.auth.types import Principal
from tl_core.confidentiality import current_viewer
from tl_core.services.errors import RecordNotFoundError
from tl_core.util import utcnow
from tl_mod_route import reconfigure_reads
from tl_mod_route import views as route_views
from tl_mod_route.reconfigure_reads import DuePage, ReconfigurationPreview
from tl_mod_route.views import TravelerDetail, TravelerPage, TravelerRow

from tl_api.auth import current_principal, guard
from tl_api.context import ApiContext, get_ctx

__all__ = [
    "MSG_NOT_FOUND",
    "VIEW_WORD",
    "DuePage",
    "ReconfigurationPreview",
    "TravelerDetail",
    "TravelerPage",
    "TravelerRow",
    "router",
    "site_instant",
    "site_today",
    "site_wall",
    "site_zone",
    "view_reader",
]

router = APIRouter(tags=["route"])

Ctx = Annotated[ApiContext, Depends(get_ctx)]
#: The access word every route read checks (``schema/settings/access-words.yaml``).
VIEW_WORD: Final = "route.view"
#: The module the role resolver is asked about for the word.
ACCESS_MODULE: Final = "route"
#: The guard action of the preview and the due list; they ask the same word ``VIEW_WORD``.
RECONFIGURATION_ACTION: Final = "route.reconfiguration.read"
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
    _require_view(ctx, project, principal)
    return actor


def reconfiguration_reader(
    project: str,
    ctx: Ctx,
    actor: Annotated[str, Depends(guard(RECONFIGURATION_ACTION))],
    principal: Annotated[Principal, Depends(current_principal)],
) -> str:
    """``view_reader`` for the preview and the due list: the same word, an action no agent has."""
    _require_view(ctx, project, principal)
    return actor


def _require_view(ctx: ApiContext, project: str, principal: Principal) -> None:
    with ctx.backend(True) as uow:
        require_word(
            uow.conn(),
            holder_for_principal(principal),
            scope=f"project:{project}",
            module=ACCESS_MODULE,
            word=normalise_word(VIEW_WORD),
            what=VIEW_WORD,
        )


Reader = Annotated[str, Depends(view_reader)]
ReconfigurationReader = Annotated[str, Depends(reconfiguration_reader)]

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


def site_today(ctx: ApiContext, project: str) -> date:
    """The day on the site of ``project`` now (its zone, not UTC). Not a route."""
    with ctx.backend(True) as uow:
        return sitetime.site_day(uow.conn(), f"project:{project}", utcnow())


def site_zone(ctx: ApiContext, project: str) -> ZoneInfo:
    """The zone of the site of ``project``. Not a route: a page reads it once per request."""
    with ctx.backend(True) as uow:
        return sitetime.zone_of(uow.conn(), f"project:{project}")


def site_wall(zone: ZoneInfo, stamp: str | datetime | None) -> str:
    """A stamp as ``YYYY-MM-DD HH:MM`` on the site's clock. Text is read as ISO; a naive value is
    UTC. ``None`` and empty give ``""``; text that is not a date and time comes back unchanged."""
    if stamp is None or stamp == "":
        return ""
    if isinstance(stamp, datetime):
        value = stamp
    else:
        try:
            value = datetime.fromisoformat(stamp)
        except ValueError:
            return stamp
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    try:
        return value.astimezone(zone).strftime("%Y-%m-%d %H:%M")
    except OverflowError:  # the instant is outside the range the zone can show
        return str(stamp)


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
        detail = route_views.traveler_detail_for(
            uow.conn(), f"project:{project}", key, actor, viewer=current_viewer()
        )
        if detail is None:
            raise RecordNotFoundError(MSG_NOT_FOUND)
        return detail


@router.get(
    "/projects/{project}/travelers/{key}/reconfiguration", operation_id="preview_reconfiguration"
)
def preview_reconfiguration(
    ctx: Ctx,
    actor: ReconfigurationReader,
    project: str,
    key: str,
    target_version: Annotated[
        int | None, Query(ge=1, description="The route version; the highest when absent.")
    ] = None,
) -> ReconfigurationPreview:
    """What `ReconfigureTraveler` would do, with the `delta_hash` it takes. Writes nothing. 404
    `record_not_found` when the traveler is missing or hidden (one answer for both); the other
    errors are the command's."""
    with ctx.backend(True) as uow:
        found = reconfigure_reads.preview(uow.conn(), f"project:{project}", key, target_version)
        if found is None:
            raise RecordNotFoundError(MSG_NOT_FOUND)
        return found


@router.get("/projects/{project}/reconfiguration-due", operation_id="list_reconfiguration_due")
def list_reconfiguration_due(
    ctx: Ctx,
    actor: ReconfigurationReader,
    project: str,
    after: Annotated[
        str | None, Query(max_length=200, description="The `next` of the page before.")
    ] = None,
    limit: Annotated[
        int, Query(ge=1, le=reconfigure_reads.MAX_DUE, description="Travelers examined.")
    ] = 50,
) -> DuePage:
    """The Open or In progress travelers that are behind, by key. A page examines the next `limit`
    travelers the caller may read, so it may hold fewer rows; `next` is null at the end."""
    with ctx.backend(True) as uow:
        return reconfigure_reads.due(uow.conn(), f"project:{project}", after=after, limit=limit)
