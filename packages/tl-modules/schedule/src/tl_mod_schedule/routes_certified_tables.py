"""Read routes of the certified schedule's tables (P2-SCH2-T04): the activities and the
relationships of one certification, as JSON or CSV, paged so that no page cuts rows silently.

Thin: one call into ``tl_mod_schedule.certified`` per route, through ``guard`` (authentication and
the agent rules; ``schedule.certified.read`` is in ``AGENT_ACTIONS``, owner decision Q9) and then
the module word ``schedule.view`` the caller holds on the project, before any read.
``certified`` raises the module's ``ScheduleNotFoundError`` (one 404 text for a missing,
other-project or unknown certification) and ``TypedRowsMissingError`` (rows not yet restored:
never an empty page); the routes catch neither. The CSV answer is ``certified_csv.csv_text`` of
the same page the JSON answer gives, with the paging facts in headers. Nothing here writes.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from tl_api.auth import current_principal, guard
from tl_api.context import ApiContext, get_ctx
from tl_core.auth.module_roles import holder_for_principal, normalise_word, require_word
from tl_core.auth.types import Principal

from tl_mod_schedule import MODULE, certified, certified_csv
from tl_mod_schedule.certified_csv import (
    ACTIVITY_COLUMNS,
    ACTIVITY_TEXT_COLUMNS,
    RELATIONSHIP_COLUMNS,
    RELATIONSHIP_TEXT_COLUMNS,
)

router = APIRouter(tags=["schedule"])

Ctx = Annotated[ApiContext, Depends(get_ctx)]
READ_ACTION = "schedule.certified.read"
VIEW_WORD = "schedule.view"
_FILE_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")


def _view_reader(
    project: str,
    ctx: Ctx,
    actor: Annotated[str, Depends(guard(READ_ACTION))],
    principal: Annotated[Principal, Depends(current_principal)],
) -> str:
    """Authentication and the agent rules (``guard``), then the module word ``schedule.view`` the
    caller holds on the project, before any read. A refusal is the API's 403 ``forbidden``."""
    with ctx.backend(True) as uow:
        require_word(
            uow.conn(),
            holder_for_principal(principal),
            scope=f"project:{project}",
            module=MODULE,
            word=normalise_word(VIEW_WORD),
            what=VIEW_WORD,
        )
    return actor


Reader = Annotated[str, Depends(_view_reader)]
Format = Annotated[
    Literal["json", "csv"], Query(alias="format", description="json (default) or csv.")
]
Limit = Annotated[
    int, Query(ge=1, le=certified.MAX_ROWS, description="At most this many rows (1 to 5000).")
]
Offset = Annotated[
    int, Query(ge=0, le=certified.MAX_OFFSET, description="The first row of the page.")
]


def _csv_answer(
    schedule: str,
    number: int,
    leaf: str,
    offset: int,
    body: str,
    rows: Sequence[object],
    total: int,
    next_offset: int | None,
) -> Response:
    """The CSV page with its paging facts as headers (``X-Next-Offset`` empty on the last page)."""
    safe = _FILE_UNSAFE.sub("_", schedule)
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (f'attachment; filename="{safe}-C{number}-{leaf}-{offset}.csv"'),
            "Cache-Control": "private",
            "X-Total-Count": str(total),
            "X-Offset": str(offset),
            "X-Row-Count": str(len(rows)),
            "X-Next-Offset": "" if next_offset is None else str(next_offset),
        },
    )


@router.get(
    "/projects/{project}/certified-schedules/{schedule}/{number}/activities",
    operation_id="list_certified_activities",
    response_model=certified.ActivityTable,
)
def list_certified_activities(
    project: str,
    schedule: str,
    number: int,
    ctx: Ctx,
    actor: Reader,
    fmt: Format = "json",
    limit: Limit = certified.DEFAULT_ROWS,
    offset: Offset = 0,
) -> certified.ActivityTable | Response:
    """The activities of one certification, a page at a time (JSON, or CSV with paging headers).

    404 ``schedule_not_found`` for a missing, other-project or unknown certification.
    """
    with ctx.backend(True) as uow:
        table = certified.certified_activities(
            uow.conn(), f"project:{project}", schedule, number, limit=limit, offset=offset
        )
    if fmt == "json":
        return table
    body = certified_csv.csv_text(
        ACTIVITY_COLUMNS, [r.model_dump() for r in table.rows], ACTIVITY_TEXT_COLUMNS
    )
    return _csv_answer(
        schedule, number, "activities", offset, body, table.rows, table.total, table.next_offset
    )


@router.get(
    "/projects/{project}/certified-schedules/{schedule}/{number}/relationships",
    operation_id="list_certified_relationships",
    response_model=certified.RelationshipTable,
)
def list_certified_relationships(
    project: str,
    schedule: str,
    number: int,
    ctx: Ctx,
    actor: Reader,
    fmt: Format = "json",
    limit: Limit = certified.DEFAULT_ROWS,
    offset: Offset = 0,
) -> certified.RelationshipTable | Response:
    """The relationships of one certification, in file order, a page at a time (JSON, or CSV with
    paging headers).

    404 ``schedule_not_found`` for a missing, other-project or unknown certification.
    """
    with ctx.backend(True) as uow:
        table = certified.certified_relationships(
            uow.conn(), f"project:{project}", schedule, number, limit=limit, offset=offset
        )
    if fmt == "json":
        return table
    body = certified_csv.csv_text(
        RELATIONSHIP_COLUMNS, [r.model_dump() for r in table.rows], RELATIONSHIP_TEXT_COLUMNS
    )
    return _csv_answer(
        schedule, number, "relationships", offset, body, table.rows, table.total, table.next_offset
    )
