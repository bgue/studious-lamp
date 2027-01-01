"""The project feed, read only: ``GET /web/p/{project}/feed`` (P2-WEB A-S3).

Posts and event cards, newest first, one ``get_feed`` read. The route hides every item about a
record the reader may not read; this page adds no filter of its own and no count of what is hidden.
Names follow the terminal's plain wording (``tl_tui.widgets.feed_pane``, not imported: a Textual
module). ``?type=post|card`` filters, ``?before=<seq>`` is an older page; any other value of either
is as if absent, and no query value is echoed. Times are UTC.
"""

from __future__ import annotations

import re
from datetime import UTC
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, urlencode

from fastapi import Request, Response
from tl_api.auth import PRINCIPAL_KEY
from tl_core.auth.errors import ForbiddenError

from tl_web import present
from tl_web.app import PROJECT_ID, render
from tl_web.reads import WebReadClient
from tl_web.webroute import not_found_page, web_router

if TYPE_CHECKING:
    from tl_core.auth.types import Principal
    from tl_core.feed.types import FeedItem

router = web_router()

ITEM_TYPES = ("post", "card")
SEQ = re.compile(r"[0-9]{1,18}")  # fits the database's integer


def _author(labels: present.Labels, actor: str) -> str:
    """The terminal's plain ``author_text``: an agent by its name and a gear, else the label."""
    if actor.startswith("agent:"):
        return f"{actor.removeprefix('agent:')} ⚙"
    return present.display.actor_label(labels, actor)


def _text(item: FeedItem) -> str:
    """The post's body, or the card's line without the actor id it starts with.

    A card reads ``svc:scanner processed a file``; the author line already names who, by label."""
    if item.item_type == "post":
        return item.summary
    return item.summary.removeprefix(item.actor.removeprefix("user:") + " ")


def _entry(
    item: FeedItem, labels: present.Labels, keys: dict[str, str], project: str
) -> dict[str, Any]:
    reactions = sorted(item.reactions.items()) if item.item_type == "post" else []
    return {
        "author": _author(labels, item.actor),
        "time": item.at.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "text": _text(item),
        "high": item.importance == "high" and not item.retracted,
        "retracted": item.retracted,
        "reactions": " · ".join(f"{name} {count}" for name, count in reactions),
        "links": [
            (f"/web/p/{project}/records/{quote(rid, safe='')}", keys[rid])
            for rid in item.record_ids
            if rid in keys
        ],
    }


@router.get("/p/{project}/feed")
def feed_page(request: Request, project: str) -> Response:
    """One page of the project's feed as the reader may see it."""
    if not PROJECT_ID.fullmatch(project):
        return not_found_page(request)
    asked = request.query_params.get("type", "")
    item_type = asked if asked in ITEM_TYPES else None
    seq = request.query_params.get("before", "")
    before = int(seq) if SEQ.fullmatch(seq) else None
    principal: Principal = request.scope[PRINCIPAL_KEY]
    client = WebReadClient(request.app.state.ctx, principal, path=request.url.path)
    scope = f"project:{project}"
    try:
        page = client.feed_page(scope, item_type=item_type, before_seq=before)
        labels = present.load_labels(present.as_client(client), scope, ("core.Record",))
    except ForbiddenError:
        return not_found_page(request)
    older = None
    if page.next_before is not None:
        query: dict[str, Any] = {} if item_type is None else {"type": item_type}
        query["before"] = page.next_before
        older = f"/web/p/{project}/feed?{urlencode(query)}"
    return render(
        request,
        "feed.html",
        project=project,
        items=[_entry(item, labels, page.labels, project) for item in page.items],
        older=older,
        paged=before is not None,
    )
