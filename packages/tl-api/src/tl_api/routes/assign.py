"""The read routes of the assign module (P2-RT1 T0a): the assignments of a project, one assignment,
and the caller's own open work of a day, through the S4 views of ``tl_mod_assign.views``.

Thin: one call into ``tl_mod_assign.views`` per route, through the request's viewer
(``current_viewer()``, which the API middleware sets; the views default to the lowest clearance).
Every route first passes a guard (authentication and the agent rules), then the access word
``assign.view`` the caller holds on the project, through ``require_word``, before any lookup. An
agent passes the guard of the list and the detail; ``my-work`` guards ``MY_WORK_ACTION``, which is
closed to agents (ADR-0070 d7). A hidden, missing or other-project assignment answers the one
404 text (the key is not echoed). ``my-work`` lists the caller's own open assignments; ``today``
defaults to the day on the project's site. No route writes.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Final, Literal

from fastapi import APIRouter, Depends, Query
from tl_core import sitetime
from tl_core.auth.module_roles import holder_for_principal, normalise_word, require_word
from tl_core.auth.types import Principal
from tl_core.confidentiality import current_viewer
from tl_core.services.errors import RecordNotFoundError
from tl_core.util import utcnow
from tl_mod_assign import views as assign_views
from tl_mod_assign.views import AssignmentDetail, AssignmentPage, AssignmentRow

from tl_api.auth import current_principal, guard
from tl_api.context import ApiContext, get_ctx

__all__ = [
    "MSG_NOT_FOUND",
    "VIEW_WORD",
    "AssignmentDetail",
    "AssignmentPage",
    "AssignmentRow",
    "router",
    "view_reader",
]

router = APIRouter(tags=["assign"])

Ctx = Annotated[ApiContext, Depends(get_ctx)]
#: The access word every assign read checks (``schema/settings/access-words.yaml``).
VIEW_WORD: Final = "assign.view"
#: The module the role resolver is asked about for the word.
ACCESS_MODULE: Final = "assign"
#: The guard action of ``my-work``; it asks the same word ``VIEW_WORD``.
MY_WORK_ACTION: Final = "assign.my_work.read"
#: One text for a missing and a hidden assignment: the key is not echoed.
MSG_NOT_FOUND: Final = "no assignment"

State = Literal[
    "Offered",
    "Countered",
    "Declined",
    "Accepted",
    "On the way",
    "On site",
    "Missed",
    "Done",
    "Confirmed",
    "Cancelled",
]
Limit = Annotated[
    int, Query(ge=1, le=assign_views.MAX_LIMIT, description="At most this many rows.")
]


def view_reader(
    project: str,
    ctx: Ctx,
    actor: Annotated[str, Depends(guard(VIEW_WORD))],
    principal: Annotated[Principal, Depends(current_principal)],
) -> str:
    """Authentication and the agent rules (``guard``), then the access word ``assign.view`` the
    caller holds on the project, before any read. A refusal is the API's 403 ``forbidden``."""
    _require_view(ctx, project, principal)
    return actor


def my_work_reader(
    project: str,
    ctx: Ctx,
    actor: Annotated[str, Depends(guard(MY_WORK_ACTION))],
    principal: Annotated[Principal, Depends(current_principal)],
) -> str:
    """``view_reader`` for ``my-work``: the same word, an action no agent has."""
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
MyWorkReader = Annotated[str, Depends(my_work_reader)]


def acts_of(
    ctx: ApiContext, project: str, rows: list[AssignmentRow], actor: str
) -> dict[str, tuple[str, ...]]:
    """Not a route (the web pages call it): by key, the acts ``actor`` may do now. ``rows`` came
    from a read above, so they are the caller's to see."""
    with ctx.backend(True) as uow:
        return assign_views.acts_of(uow.conn(), f"project:{project}", rows, actor)


def open_step_keys(ctx: ApiContext, project: str, traveler_id: str) -> frozenset[str]:
    """Not a route (the offer page calls it): the step keys of the traveler on open work. The
    traveler came from a read, so it is the caller's to see."""
    with ctx.backend(True) as uow:
        return assign_views.open_step_keys(uow.conn(), f"project:{project}", traveler_id)


def working_steps(ctx: ApiContext, project: str, traveler_id: str, actor: str) -> dict[str, str]:
    """Not a route (the traveler page calls it): by step key, the assignment ``actor`` may record
    the step under now."""
    with ctx.backend(True) as uow:
        return assign_views.working_steps(
            uow.conn(), f"project:{project}", traveler_id, actor, viewer=current_viewer()
        )


@router.get("/projects/{project}/assignments", operation_id="list_assignments")
def list_assignments(
    ctx: Ctx,
    actor: Reader,
    project: str,
    state: Annotated[State | None, Query(description="The workflow state.")] = None,
    assignee: Annotated[str | None, Query(max_length=120, description="The assignee.")] = None,
    on: Annotated[date | None, Query(description="A day inside the window (YYYY-MM-DD).")] = None,
    limit: Limit = 200,
) -> AssignmentPage:
    """A project's assignments by key, filtered by state, assignee and a day of the window.
    ``total`` counts the visible matches. Hidden assignments are left out."""
    with ctx.backend(True) as uow:
        return assign_views.assignment_list(
            uow.conn(),
            f"project:{project}",
            state=state,
            assignee_id=assignee,
            on=on.isoformat() if on is not None else None,
            limit=limit,
            viewer=current_viewer(),
        )


@router.get("/projects/{project}/assignments/{key}", operation_id="get_assignment")
def get_assignment(ctx: Ctx, actor: Reader, project: str, key: str) -> AssignmentDetail:
    """One assignment with its lines. 404 `record_not_found` when it is missing or hidden (one
    answer for both)."""
    with ctx.backend(True) as uow:
        detail = assign_views.assignment_detail(
            uow.conn(), f"project:{project}", key, viewer=current_viewer()
        )
        if detail is None:
            raise RecordNotFoundError(MSG_NOT_FOUND)
        return detail


@router.get("/projects/{project}/my-work", operation_id="my_work_today")
def my_work_today(
    ctx: Ctx,
    actor: MyWorkReader,
    project: str,
    today: Annotated[
        date | None, Query(description="The day (YYYY-MM-DD); the server date when absent.")
    ] = None,
) -> list[AssignmentDetail]:
    """The caller's open work (offered, countered, accepted or done) of the day ``today``."""
    with ctx.backend(True) as uow:
        day = (
            today
            if today is not None
            else sitetime.site_day(uow.conn(), f"project:{project}", utcnow())
        )
        return assign_views.my_work_today(
            uow.conn(),
            f"project:{project}",
            actor,
            day.isoformat(),
            viewer=current_viewer(),
        )
