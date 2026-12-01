"""``GET /events`` (pull, paged by ``seq``) and ``GET /stream`` (push, SSE) (brief 11.1, 18.1)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import StreamingResponse
from starlette.types import Receive, Send
from starlette.types import Scope as AsgiScope
from tl_core import confidentiality
from tl_core.auth.types import Principal
from tl_core.changefeed import SubscriptionFilter, fetch_changes
from tl_core.intent import redact_for_viewer
from tl_core.ledger import Event
from tl_core.threads.contract import THREAD_STREAM_TYPE
from tl_core.threads.visibility import can_read_record

from tl_api.auth import bearer_token, current_principal, guard
from tl_api.context import ApiContext, get_ctx
from tl_api.errors import ApiError
from tl_api.models import EventPage

router = APIRouter(tags=["events"])


class SlotResponse(StreamingResponse):
    """A streaming response that gives its stream slot back when the response is over.

    The slot is released here, not in the generator: a client that disconnects before the first
    chunk may leave the generator unstarted, and an unstarted generator never runs its ``finally``.
    """

    def __init__(self, content: AsyncIterator[str], release: Callable[[], None], **kw: Any) -> None:
        super().__init__(content, **kw)
        self._release = release

    async def __call__(self, scope: AsgiScope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._release()


Ctx = Annotated[ApiContext, Depends(get_ctx)]
Scope = Annotated[str | None, Query(description="Only this scope: `company` or `project:<id>`.")]
Types = Annotated[
    list[str] | None,
    Query(alias="type", description="Event type or glob (`Record.*`, `*.Created`); repeatable."),
]
RecordIds = Annotated[
    list[str] | None, Query(description="Only events of these records (and links to them).")
]


def thread_events_visible(ctx: ApiContext, actor: str) -> Callable[[Event], bool]:
    """A thread's events are as visible as its record (brief 21.5): the test of the caller's filter.

    Any other event passes. A thread event is shown when ``actor`` may read the record named in its
    payload (``tl_core.threads.visibility.can_read_record``, where P1-I5's filters plug in).
    """

    def visible(event: Event) -> bool:
        if event.stream_type != THREAD_STREAM_TYPE:
            return True
        record_id = event.payload.get("record_id")
        if not isinstance(record_id, str):
            return False
        with ctx.backend(True) as uow:
            return can_read_record(uow, record_id, actor)

    return visible


def build_filter(
    ctx: ApiContext,
    scope: str | None,
    types: list[str] | None,
    record_ids: list[str] | None,
    principal: Principal,
) -> SubscriptionFilter:
    """The caller's filter. Account events (usernames, roles; ADR-0009) and the proposals of shadow
    enrichment values (ADR-0017) are for admins only, and thread events only for those who may
    read their record."""
    admin = principal.is_admin and principal.kind != "agent"
    return SubscriptionFilter.of(
        scope=scope or None,
        event_types=types or None,
        record_ids=record_ids or None,
        hide_stream_types=() if admin else None,
        show_shadow=admin,  # the value of an enricher on trial is the admin's
        visible=thread_events_visible(ctx, principal.actor),
    )


@router.get("/events", operation_id="list_events")
def list_events(
    ctx: Ctx,
    actor: Annotated[str, Depends(guard("events.read"))],
    me: Annotated[Principal, Depends(current_principal)],
    after: Annotated[int, Query(ge=0, description="Return events with a greater `seq`.")] = 0,
    scope: Scope = None,
    types: Types = None,
    record_id: RecordIds = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 500,
) -> EventPage:
    """The next events after `after`, oldest first, with the cursor to continue from."""
    page = fetch_changes(
        ctx.backend.ledger,
        after_seq=after,
        flt=build_filter(ctx, scope, types, record_id, me),
        limit=limit,
    )
    with ctx.backend(True) as uow:  # events of records the viewer may not read are left out
        shown = redact_for_viewer(
            uow.conn(), confidentiality.filter_events(uow.conn(), page.events)
        )
    return EventPage(events=shown, next_seq=page.next_seq, has_more=page.has_more)


@router.get(
    "/stream",
    operation_id="stream_events",
    response_class=StreamingResponse,
    responses={
        200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}},
        503: {"description": "Too many open streams."},
    },
)
async def stream_events(
    request: Request,
    ctx: Ctx,
    actor: Annotated[str, Depends(guard("events.stream"))],
    me: Annotated[Principal, Depends(current_principal)],
    last_event_id: Annotated[
        str | None,
        Header(alias="Last-Event-ID", description="Resume after this `seq` (set by reconnects)."),
    ] = None,
    after: Annotated[int | None, Query(ge=0, description="Resume after this `seq`.")] = None,
    scope: Scope = None,
    types: Types = None,
    record_id: RecordIds = None,
) -> StreamingResponse:
    """Server-sent events: `id` is the ledger `seq`, `event` the event type, `data` the Event.

    Without `Last-Event-ID` or `after` the stream is live only. With one it first replays the
    ledger after that `seq`, then continues live without a gap.
    """
    cursor = after
    if last_event_id is not None and last_event_id.strip():
        try:
            cursor = int(last_event_id)
        except ValueError as exc:
            raise ApiError(
                422, "invalid_argument", "Last-Event-ID must be a ledger seq (an integer)"
            ) from exc
        if cursor < 0:
            raise ApiError(422, "invalid_argument", "Last-Event-ID must not be negative")
    flt = build_filter(ctx, scope, types, record_id, me)
    token = bearer_token(request.scope["headers"])

    def still_valid() -> bool:
        return token is not None and ctx.resolver.resolve(token) is not None

    if not ctx.feed.try_open_stream():
        raise ApiError(503, "unavailable", "too many open event streams; try again later")
    # live only: subscribe now, before the headers go out, so a write made as soon as the client has
    # them is not lost (P2-TOOLS-R3); with a cursor the stream replays from it, so there is no gap
    live = ctx.feed.open_live(flt) if cursor is None else None

    def release() -> None:
        ctx.feed.release_stream()
        if live is not None:
            live.close()  # a response that never ran its generator

    return SlotResponse(
        ctx.feed.stream(flt, cursor, still_valid=still_valid, live=live),
        release,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
