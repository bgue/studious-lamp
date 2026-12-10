"""Read routes of the certified schedule (P2-SCH2-T03): the list of certified schedules and the
header of one certification.

Thin: one call into ``tl_mod_schedule.certified`` per route, through the ``Reader`` of
``routes_certified_tables`` (authentication and the agent rules, then the module word
``schedule.view`` on the project, before any read). ``certified`` raises the module's
``ScheduleNotFoundError`` (one 404 text for a missing, other-project or unknown certification, and
for a list ``schedule`` filter that names no schedule of the project). A pattern-valid day that does
not exist (``2026-02-30``) is the framework's 422 for ``as_of``, never a 500. Nothing here writes.
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Path, Query
from fastapi.exceptions import RequestValidationError

from tl_mod_schedule import certified
from tl_mod_schedule.routes_certified_tables import Ctx, Limit, Offset, Reader

router = APIRouter(tags=["schedule"])

Schedule = Annotated[
    str | None,
    Query(max_length=120, description="Only the certifications of this schedule code."),
]
Kind = Annotated[str | None, Query(max_length=32, description="Only this certification kind.")]
Status = Annotated[
    Literal["current", "past", "all"],
    Query(description="current (default), past or all of them. Ignored when as_of is given."),
]
AsOf = Annotated[
    str | None,
    Query(
        pattern=r"^\d{4}-\d{2}-\d{2}$",
        description="A day (YYYY-MM-DD): what was in force on that day.",
    ),
]
Number = Annotated[
    int, Path(ge=1, le=10**9, description="The certification number within the schedule.")
]


def _bad_day(as_of: str, exc: ValueError) -> RequestValidationError:
    return RequestValidationError(
        [{"type": "value_error", "loc": ("query", "as_of"), "msg": str(exc), "input": as_of}]
    )


@router.get(
    "/projects/{project}/certified-schedules",
    operation_id="list_certified_schedules",
    response_model=certified.CertifiedList,
)
def list_certified_schedules(
    project: str,
    ctx: Ctx,
    actor: Reader,
    schedule: Schedule = None,
    kind: Kind = None,
    status: Status = "current",
    as_of: AsOf = None,
    limit: Limit = certified.DEFAULT_ROWS,
    offset: Offset = 0,
) -> certified.CertifiedList:
    """The certified schedules of the project, by schedule code, kind, then number descending.

    404 ``schedule_not_found`` for a ``schedule`` filter that names no schedule of the project.
    422 for an ``as_of`` day that does not exist.
    """
    try:
        with ctx.backend(True) as uow:
            return certified.certified_list(
                uow.conn(),
                f"project:{project}",
                schedule=schedule,
                kind=kind,
                status=status,
                as_of=as_of,
                limit=limit,
                offset=offset,
            )
    except ValueError as exc:
        if as_of is None:
            raise
        raise _bad_day(as_of, exc) from exc


@router.get(
    "/projects/{project}/certified-schedules/{schedule}/{number}",
    operation_id="get_certified_schedule",
    response_model=certified.CertifiedScheduleView,
)
def get_certified_schedule(
    project: str,
    schedule: str,
    number: Number,
    ctx: Ctx,
    actor: Reader,
) -> certified.CertifiedScheduleView:
    """The header of one certified schedule: its status, its certification and its snapshot.

    404 ``schedule_not_found`` for a missing, other-project or unknown certification.
    """
    with ctx.backend(True) as uow:
        return certified.certified_header(uow.conn(), f"project:{project}", schedule, number)
